#!/usr/bin/python3
"""Owner-approved bounded Q2 snapshot batches SSH forced command.

Fixed command, fixed DB and selector, no general shell/SQL/file access.
Root-only cache allows retrying exactly the same snapshot without widening scope.
No production app or database writes. Install only by owner on explicit request.
"""
from __future__ import annotations
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT=Path("/usr/local/libexec/arzpulse-q2")
CACHE=Path("/var/lib/arzpulse-q2")
DB="/opt/arzpulse/data/pulse.db"
COMMAND="q2-sample-v1"
COMMANDS={COMMAND:0,**{f"{COMMAND}-{n}":60*(n-1) for n in range(2,6)}}
LIMIT=2*1024*1024
MAX_AGE=86400
DIAG_COMMAND="q2-diagnostics-v1"
DIAG_MIN_INTERVAL=300
SHA="3b78e4573d2a3a4d021eb6f99d1acf72aa37f159bb069c516301a4bd5fb46abe"

def _private_dir(path,uid,mode):
    s=path.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=uid or stat.S_IMODE(s.st_mode)!=mode:
        raise ValueError("unsafe_directory")

def _regular(path,uid,mode,limit):
    s=path.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_uid!=uid or stat.S_IMODE(s.st_mode)!=mode or s.st_size>limit or s.st_nlink!=1:
        raise ValueError("unsafe_file")
    return path.read_bytes()

def _valid_snapshot(data):
    if not 0<len(data)<=LIMIT:raise ValueError("invalid_response_size")
    obj=json.loads(data)
    if not isinstance(obj,dict) or obj.get("method")!="q2_bounded_read_only_sample_v1" or obj.get("publication_ready") is not False or type(obj.get("selected")) is not int or not 0<=obj["selected"]<=60 or not isinstance(obj.get("items"),list) or len(obj["items"])!=obj["selected"]:
        raise ValueError("invalid_response_contract")
    return data

def _limits():
    resource.setrlimit(resource.RLIMIT_FSIZE,(LIMIT,LIMIT))
    resource.setrlimit(resource.RLIMIT_CPU,(25,25))
    resource.setrlimit(resource.RLIMIT_AS,(384*1024*1024,384*1024*1024))

def run_sampler(sampler,out,offset):
    # Drop privileges before invoking trusted sampler. No shell, input or
    # caller-controlled path/args. -I isolates Python environment and user site.
    subprocess.run(("/usr/sbin/runuser","-u","arzpulse","--","/usr/bin/python3","-I",str(sampler),
                    "--db",DB,"--limit","60","--seed","q2-20261224","--offset",str(offset)),
                   stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.DEVNULL,
                   check=True,timeout=30,env={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LANG":"C.UTF-8"},
                   preexec_fn=_limits,cwd="/")

def _counts(value,allowed):
    if not isinstance(value,dict):return {}
    return {k:v for k,v in value.items() if k in allowed and type(v) is int and 0<=v<=10**9}

def _diagnostic_projection(doc,now):
    if not isinstance(doc,dict):raise ValueError("invalid_diagnostics")
    o=doc.get("forum_shadow_v7")
    if not isinstance(o,dict):raise ValueError("shadow_diagnostics_missing")
    safe={k:o[k] for k in ("enabled","available","truncated","authority_verified","publication_ready") if type(o.get(k)) is bool}
    safe.update(_counts(o,{"current_observations","pilot_limit","retained_shadow_rows"}))
    safe["roles"]=_counts(o.get("roles"),{"original_statement","reply_statement"})
    safe["dates"]=_counts(o.get("dates"),{"recent","historical","unknown_or_future"})
    safe["totals"]=_counts(o.get("totals"),{"legacy_fact_count","shadow_fact_count","additional_fact_count","raw_only","visible_only","conflict_observations","with_additional","recent_with_additional"})
    if o.get("version")=="forum_k1_shadow_v7":safe["version"]=o["version"]
    source=doc.get("forum_case_reply")
    source=source if isinstance(source,dict) else {}
    families=_counts(source.get("families"),{"known_statement_family","decision_vocabulary_unresolved","other_text","very_short","acknowledgement_like","no_visible_text","oversize"})
    comparisons=_counts(source.get("comparisons"),{"same_label","conflicting_labels","quoted_or_hidden","html_only_signal","text_only_signal","no_recognized_signal","html_unavailable","unknown"})
    return dict(method="q2_diagnostics_v1",checked_at=now,forum_shadow_v7=safe,reply_families=families,
                reply_comparisons=comparisons,publication_ready=False)

def read_diagnostics():
    class DenyRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),DenyRedirect())
    with opener.open("http://127.0.0.1:8788/healthz/editorial-diagnostics",timeout=8) as r:
        raw=r.read(256*1024+1)
        if r.status!=200 or len(raw)>256*1024:raise ValueError("diagnostics_size_or_status")
    return json.loads(raw)

def _diag_cache(cache,now,uid,reader):
    output=cache/"diagnostics.json"
    if output.exists() or output.is_symlink():
        old=json.loads(_regular(output,uid,0o600,64*1024))
        if not isinstance(old,dict) or old.get("method")!="q2_diagnostics_v1" or type(old.get("checked_at")) is not int:raise ValueError("invalid_cached_diagnostics")
        if 0<=now-old["checked_at"]<DIAG_MIN_INTERVAL:
            # Reproject cached values rather than exposing arbitrary stored keys.
            return json.dumps(_diagnostic_projection({"forum_shadow_v7":old["forum_shadow_v7"],"forum_case_reply":{"families":old.get("reply_families"),"comparisons":old.get("reply_comparisons")}},old["checked_at"]),separators=(",",":")).encode()
    data=json.dumps(_diagnostic_projection(reader(),now),separators=(",",":")).encode()
    fd,tmp=tempfile.mkstemp(prefix=".diag-",dir=cache)
    try:
        with os.fdopen(fd,"wb") as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,output)
        dfd=os.open(cache,os.O_DIRECTORY)
        try:os.fsync(dfd)
        finally:os.close(dfd)
    finally:
        try:os.unlink(tmp)
        except FileNotFoundError:pass
    return data

def serve(root,cache,*,command,now,uid,sampler_sha=SHA,runner=run_sampler,diagnostics_reader=read_diagnostics):
    if command not in COMMANDS and command!=DIAG_COMMAND:raise ValueError("command_denied")
    offset=COMMANDS.get(command)
    _private_dir(root,uid,0o755);_private_dir(cache,uid,0o700)
    deadline=_regular(root/"expires",uid,0o644,32).decode("ascii").strip()
    if not re.fullmatch(r"[0-9]{10}",deadline) or not now<int(deadline)<=now+MAX_AGE:
        raise ValueError("key_expired_or_invalid")
    sampler=root/"sample_plan.py"
    if hashlib.sha256(_regular(sampler,uid,0o644,64*1024)).hexdigest()!=sampler_sha:
        raise ValueError("sampler_hash_mismatch")
    lock=os.open(cache/"lock",os.O_WRONLY|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        st=os.fstat(lock)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=uid or stat.S_IMODE(st.st_mode)!=0o600 or st.st_nlink!=1:
            raise ValueError("unsafe_lock")
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if command==DIAG_COMMAND:return _diag_cache(cache,now,uid,diagnostics_reader)
        output=cache/("snapshot.json" if offset==0 else f"snapshot-{offset}.json")
        if output.exists() or output.is_symlink():
            return _valid_snapshot(_regular(output,uid,0o600,LIMIT))
        fd,temp=tempfile.mkstemp(prefix=".q2-",dir=cache)
        try:
            with os.fdopen(fd,"w+b") as f:
                runner(sampler,f,offset)
                f.flush()
                if f.tell()>LIMIT:raise ValueError("invalid_response_size")
                f.seek(0);data=_valid_snapshot(f.read(LIMIT+1));os.fsync(f.fileno())
            os.replace(temp,output)
            dfd=os.open(cache,os.O_DIRECTORY)
            try:os.fsync(dfd)
            finally:os.close(dfd)
            return data
        finally:
            try:os.unlink(temp)
            except FileNotFoundError:pass
    finally:os.close(lock)

def main():
    if os.geteuid()!=0 or len(sys.argv)!=1:
        raise SystemExit("Q2_ACCESS_DENIED")
    try:
        data=serve(ROOT,CACHE,command=os.environ.get("SSH_ORIGINAL_COMMAND",""),now=int(time.time()),uid=0)
    except Exception:
        raise SystemExit("Q2_REQUEST_DENIED_OR_FAILED")
    sys.stdout.buffer.write(data)
    if not data.endswith(b"\n"):sys.stdout.buffer.write(b"\n")

if __name__=="__main__":main()
