"""Owner-run atomic upgrade of ONLY the prior Q2 forced command interpreter."""
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile
import time

ROOT=Path("/usr/local/libexec/arzpulse-q2")
OLD_SHA="bbea4a310bf75ea660e04ea1b9f7945c17d5c6b90eb52d9ebc8ec2b3ee4caf75"
def upgrade(new,expected):
    if os.geteuid()!=0:raise ValueError("root_operator_required")
    s=ROOT.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid!=0 or stat.S_IMODE(s.st_mode)!=0o755:raise ValueError("unsafe_root")
    p=ROOT/"q2_gateway.py";st=p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or stat.S_IMODE(st.st_mode)!=0o644 or st.st_nlink!=1:raise ValueError("unsafe_gateway")
    old=p.read_bytes()
    if not re.fullmatch(r"[a-f0-9]{64}",expected) or hashlib.sha256(new).hexdigest()!=expected:raise ValueError("new_hash_mismatch")
    if hashlib.sha256(old).hexdigest()==expected:
        print("ARZPULSE_Q2_DIAGNOSTICS_ALREADY_READY");return
    if hashlib.sha256(old).hexdigest()!=OLD_SHA:raise ValueError("unexpected_existing_gateway")
    expires=ROOT/"expires";st=expires.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or stat.S_IMODE(st.st_mode)!=0o644 or not int(time.time())<int(expires.read_text().strip())<=int(time.time())+86400:raise ValueError("expired_or_unsafe")
    compile(new,"q2_gateway.py","exec")
    fd,tmp=tempfile.mkstemp(prefix=".q2-upgrade-",dir=ROOT)
    try:
        with os.fdopen(fd,"wb") as f:f.write(new);f.flush();os.fchmod(f.fileno(),0o644);os.fsync(f.fileno())
        # Preserve the same expiry, existing fixed command and page cache.
        os.replace(tmp,p)
        dfd=os.open(ROOT,os.O_DIRECTORY)
        try:os.fsync(dfd)
        finally:os.close(dfd)
    finally:
        try:os.unlink(tmp)
        except FileNotFoundError:pass
    print("ARZPULSE_Q2_DIAGNOSTICS_READY")
