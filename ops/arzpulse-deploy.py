#!/usr/bin/python3 -I
"""Narrow ARZ Pulse deployment gateway. Root-owned, invoked via exact sudo rule.
Input: bounded JSON; action=status or deploy. No shell, no arbitrary paths."""
import base64, fcntl, hashlib, json, os, pathlib, shutil, sqlite3, stat, subprocess, sys, tempfile, time, urllib.request, urllib.error
ROOT=pathlib.Path('/opt/arzpulse')
BACKUPS=pathlib.Path('/var/backups/arzpulse-deploy')
SERVICE='arzpulse.service'
ALLOWED=('app.py','panel_ui.py','radar.py','semantic.py','ocr.py','newsflow.py','player_portrait.py')
LIMIT=1024*1024
def run(*args,check=True):
    return subprocess.run(['/usr/bin/systemctl',*args],check=check,text=True,capture_output=True,timeout=45)
def prop(name):
    return run('show',SERVICE,'-p',name,'--value').stdout.strip()
def service_ok():
    if prop('User')!='arzpulse' or prop('WorkingDirectory')!=str(ROOT):
        raise RuntimeError('Unexpected service identity or directory')
    if not ROOT.is_dir() or ROOT.is_symlink(): raise RuntimeError('Unsafe application directory')
def panel():
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:8788/',timeout=3) as r: return r.status
    except urllib.error.HTTPError as e:
        return (401 if 'ARZ Pulse' in e.headers.get('WWW-Authenticate','') else 0) if e.code==401 else e.code
    except (OSError,urllib.error.URLError): return 0
def healthy():
    for _ in range(25):
        if run('is-active',SERVICE,check=False).returncode==0 and panel()==401:
            time.sleep(1)
            if run('is-active',SERVICE,check=False).returncode==0 and panel()==401: return True
        time.sleep(1)
    return False
def read_file(name):
    if name not in ALLOWED: raise ValueError('unexpected path')
    fd=os.open(ROOT/name,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size>LIMIT: raise ValueError('unsafe original')
        data=f.read(LIMIT+1)
        if len(data)>LIMIT: raise ValueError('original too large')
    return data,st
def digest(data): return hashlib.sha256(data).hexdigest()
def status():
    service_ok()
    hashes={n:digest(read_file(n)[0]) for n in ALLOWED}
    return {'active':prop('ActiveState'),'panel_http':panel(),'sha256':hashes,'free_bytes':shutil.disk_usage(ROOT).free}
def put(name,data,st):
    fd,tmp=tempfile.mkstemp(prefix='.arzpulse-deploy-',dir=ROOT)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
            os.fchown(f.fileno(),st.st_uid,st.st_gid);os.fchmod(f.fileno(),stat.S_IMODE(st.st_mode)&0o777)
        os.replace(tmp,ROOT/name)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def parse(request):
    files=request.get('files');expected=request.get('expected')
    if not isinstance(files,dict) or not files or not isinstance(expected,dict) or set(files)!=set(expected) or not set(files)<=set(ALLOWED):
        raise ValueError('invalid file set')
    new={}
    for name,value in files.items():
        raw=base64.b64decode(value,validate=True)
        if not raw or len(raw)>LIMIT:raise ValueError('file size')
        compile(raw,name,'exec')
        new[name]=raw
    return new,expected
def prepare_backup(old):
    BACKUPS.mkdir(mode=0o700,exist_ok=True)
    st=BACKUPS.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=0 or stat.S_IMODE(st.st_mode)&0o077: raise RuntimeError('unsafe backup dir')
    dest=pathlib.Path(tempfile.mkdtemp(prefix='release-',dir=BACKUPS))
    for name,(raw,_) in old.items():(dest/name).write_bytes(raw)
    db=ROOT/'data'/'pulse.db'
    if not db.is_file() or db.is_symlink() or db.parent.is_symlink():raise RuntimeError('database path not recognized')
    if shutil.disk_usage(dest).free<2*db.stat().st_size+128*1024**2:raise RuntimeError('insufficient backup space')
    with sqlite3.connect(db.as_uri()+'?mode=ro',uri=True) as source,sqlite3.connect(dest/'pulse.db') as target:
        source.backup(target)
        if target.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise RuntimeError('backup integrity')
    return dest
def deploy(request):
    new,expected=parse(request);service_ok()
    if prop('ActiveState')!='active' or panel()!=401:raise RuntimeError('baseline health check failed')
    old={n:read_file(n) for n in new}
    if any(digest(old[n][0])!=expected[n] for n in new):raise RuntimeError('STALE_BASE; nothing changed')
    if all(old[n][0]==new[n] for n in new):return {'result':'NO_CHANGE',**status()}
    stopped=False;changed=False;backup=None
    try:
        stopped=True;run('stop',SERVICE)
        old2={n:read_file(n) for n in new}
        if any(digest(old2[n][0])!=expected[n] for n in new):raise RuntimeError('STALE_BASE_AFTER_STOP')
        backup=prepare_backup(old2)
        for n,raw in new.items():
            changed=True;put(n,raw,old2[n][1])
        run('start',SERVICE)
        if not healthy():raise RuntimeError('new service failed health check')
        return {'result':'DEPLOYED','backup':backup.name,**status()}
    except BaseException as e:
        if changed:
            run('stop',SERVICE,check=False)
            for n,(raw,st) in old.items():put(n,raw,st)
        if stopped:
            run('start',SERVICE,check=False)
            if not healthy():raise RuntimeError('ROLLBACK_UNHEALTHY; inspect service as root') from e
        raise RuntimeError('ROLLBACK_OK; data backup retained; '+type(e).__name__+': '+str(e)) from e
def main():
    os.umask(0o077)
    if os.geteuid()!=0 or len(sys.argv)!=1:raise RuntimeError('invalid invocation')
    raw=sys.stdin.buffer.read(8*LIMIT+1)
    if not raw or len(raw)>8*LIMIT:raise ValueError('invalid input size')
    request=json.loads(raw)
    if not isinstance(request,dict):raise ValueError('invalid input')
    lock=os.open('/run/lock/arzpulse-deploy.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(lock,'w') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        action=request.get('action')
        if action=='status':result=status()
        elif action=='deploy':result=deploy(request)
        else:raise ValueError('unknown action')
        print(json.dumps(result,sort_keys=True))
if __name__=='__main__':
    try:main()
    except Exception as exc:print('ARZPULSE_DEPLOY_ERROR:',str(exc),file=sys.stderr);sys.exit(1)
