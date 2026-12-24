#!/usr/bin/python3
"""Owner-run install of one new restricted SSH key; no sshd/service restart."""
from __future__ import annotations
import argparse
import base64
import fcntl
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import time

ROOT=Path("/usr/local/libexec/arzpulse-q2")
CACHE=Path("/var/lib/arzpulse-q2")
AUTH=Path("/root/.ssh/authorized_keys")
DB="/opt/arzpulse/data/pulse.db"
SAMPLER_SHA="3b78e4573d2a3a4d021eb6f99d1acf72aa37f159bb069c516301a4bd5fb46abe"
KEY_TAG="arzpulse-q2-readonly-v1"

def _safe_dir(p):
    s=p.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=0 or s.st_mode&0o022:
        raise ValueError("unsafe_directory")

def _pubkey(s):
    m=re.fullmatch(r"ssh-ed25519 ([A-Za-z0-9+/]{68}) "+KEY_TAG,s)
    if not m:raise ValueError("invalid_key_format")
    blob=base64.b64decode(m[1],validate=True)
    if len(blob)!=51 or blob[:19]!=b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20":
        raise ValueError("invalid_key_blob")
    return m[1]

def install(pub,gateway,sampler,gateway_sha):
    if os.geteuid()!=0:raise ValueError("root_operator_required")
    blob=_pubkey(pub)
    if hashlib.sha256(sampler).hexdigest()!=SAMPLER_SHA or not re.fullmatch(r"[a-f0-9]{64}",gateway_sha) or hashlib.sha256(gateway).hexdigest()!=gateway_sha:
        raise ValueError("hash_mismatch")
    compile(gateway,"q2_gateway.py","exec");compile(sampler,"sample_plan.py","exec")
    for p in (Path("/usr/local"),Path("/var/lib"),AUTH.parent):
        _safe_dir(p)
    parent=ROOT.parent
    if not parent.exists():parent.mkdir(mode=0o755)
    _safe_dir(parent)
    if ROOT.exists() or ROOT.is_symlink() or CACHE.exists() or CACHE.is_symlink():
        raise ValueError("q2_paths_exist_no_overwrite")
    subprocess.run(("/usr/sbin/runuser","-u","arzpulse","--","/usr/bin/test","-r",DB),check=True,timeout=5)
    fd=os.open(AUTH,os.O_RDWR|os.O_APPEND|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX)
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022 or st.st_nlink!=1 or st.st_size>1024*1024:
            raise ValueError("unsafe_authorized_keys")
        os.lseek(fd,0,os.SEEK_SET)
        old=os.read(fd,1024*1024+1)
        if len(old)!=st.st_size:raise ValueError("unstable_authorized_keys")
        if blob.encode() in old or KEY_TAG.encode() in old:raise ValueError("existing_q2_key")
        deadline=int(time.time())+86400
        ROOT.mkdir(mode=0o755);ROOT.chmod(0o755)
        CACHE.mkdir(mode=0o700);CACHE.chmod(0o700)
        # No overwrite; new paths controlled by root, contents verified.
        for name,data in (("q2_gateway.py",gateway),("sample_plan.py",sampler),("expires",(str(deadline)+"\n").encode())):
            f=os.open(ROOT/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o644)
            try:
                with os.fdopen(f,"wb") as out:
                    out.write(data);out.flush();os.fchmod(out.fileno(),0o644);os.fsync(out.fileno())
            except:raise
        dfd=os.open(ROOT,os.O_DIRECTORY)
        try:os.fsync(dfd)
        finally:os.close(dfd)
        forced='restrict,command="/usr/bin/python3 -I /usr/local/libexec/arzpulse-q2/q2_gateway.py" '+pub+"\n"
        line=(b"" if not old or old.endswith(b"\n") else b"\n")+forced.encode("ascii")
        if os.write(fd,line)!=len(line):raise RuntimeError("short_key_append")
        os.fsync(fd)
        print("ARZPULSE_Q2_KEY_READY expires_epoch="+str(deadline))
    finally:os.close(fd)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--public-key",required=True);p.add_argument("--gateway",required=True,type=Path)
    p.add_argument("--sampler",required=True,type=Path);p.add_argument("--gateway-sha256",required=True)
    a=p.parse_args();install(a.public_key,a.gateway.read_bytes(),a.sampler.read_bytes(),a.gateway_sha256)
if __name__=="__main__":main()
