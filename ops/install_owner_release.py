#!/usr/bin/env python3
"""Root operator installation for the audited owner read-only release.
No credential changes, no arbitrary SSH permissions, no DB overwrite on rollback.
"""
import base64,contextlib,fcntl,hashlib,json,os,pathlib,re,shutil,sqlite3,stat,subprocess,sys,tempfile,time,urllib.request,urllib.error,zipfile
ROOT=pathlib.Path("/opt/arzpulse");SERVICE="arzpulse.service";BACKUP=pathlib.Path("/var/backups/arzpulse-deploy")
DROP=pathlib.Path("/etc/systemd/system/arzpulse.service.d/90-owner-editorial.conf")
EXPECTED={"app.py":"2e9d79dfc09a07cf415f63e637b7a1614f41efb928bd74a45935f3a12049726a","panel_ui.py":"fc8492f609ca368585945c8e2987d0ca5d74cb1ed3ceb60dbf0b97a33f4aaa0a","radar.py":"de294b7775569272fff67f862ccb1c00d1c3cf928039b779615660112f0f2a72","semantic.py":"20d3b5285f5ebbe6ec0a59e40b9500ba59471681a493f706443464a9052c354c","ocr.py":"fef8ee1f6d9926afacfacca695b6b83fa8732fe2264cb9c7fe6175ba1a927bd1"}
PACKAGES={"cases","events","signals","radar_v1","quality","storage","editorial_ui","contracts"}
def sha(raw):return hashlib.sha256(raw).hexdigest()
def run(*a,check=True,timeout=60):return subprocess.run(a,check=check,timeout=timeout,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
def prop(n):return run("systemctl","show",SERVICE,"-p",n,"--value").stdout.strip()
def active():return prop("ActiveState")=="active"
def verify_path(p):
 if not p.is_relative_to(ROOT) or any(x.is_symlink() for x in [p,*p.parents] if x.is_relative_to(ROOT)):raise ValueError("unsafe_runtime_path")
def baseline():
 if ROOT.is_symlink() or prop("User")!="arzpulse" or prop("WorkingDirectory")!=str(ROOT) or not active():raise ValueError("unexpected_service_identity")
 for k,v in EXPECTED.items():
  p=ROOT/k;verify_path(p)
  if not p.is_file() or sha(p.read_bytes())!=v:raise ValueError("baseline_changed:"+k)
 if DROP.exists() or DROP.is_symlink():raise ValueError("owner_dropin_already_exists")
def package(path):
 with zipfile.ZipFile(path) as z:
  m=json.loads(z.read("candidate-manifest.json"))
  if m["kind"]!="source_code_only" or any(m["flags_default_off"].values()) or m["production_deploy_authorized"] is not False:raise ValueError("bad_manifest")
  expected={x["path"]:x for x in m["files"]};names=z.namelist()
  if len(names)!=len(set(names)) or set(names)!={*expected,"candidate-manifest.json"} or len(expected)>300:raise ValueError("unexpected_archive_paths")
  result={}
  for n,x in expected.items():
   p=pathlib.PurePosixPath(n)
   if p.is_absolute() or ".." in p.parts or not (n in EXPECTED or len(p.parts)>1 and p.parts[0] in PACKAGES and p.suffix in (".py",".json")):raise ValueError("unsafe_path")
   info=z.getinfo(n)
   if info.file_size!=x["bytes"] or info.file_size>2*1024**2 or stat.S_ISLNK(info.external_attr>>16):raise ValueError("bad_entry")
   raw=z.read(n)
   if sha(raw)!=x["sha256"]:raise ValueError("hash_mismatch")
   if p.suffix==".py":compile(raw,n,"exec")
   result[n]=raw
 return result
def backup_db(src,dst):
 if not src.is_file() or src.is_symlink():raise ValueError("unsafe_db")
 # sqlite3.Connection.__exit__ commits but does NOT close connections.
 # Explicitly close both handles before traversing staging files. The copied
 # DB can inherit WAL mode; convert ONLY the offline destination to DELETE
 # so transient -wal/-shm cannot disappear under the chown walk.
 with contextlib.closing(sqlite3.connect(src.as_uri()+"?mode=ro",uri=True,timeout=30)) as c, contextlib.closing(sqlite3.connect(dst)) as d:
  c.backup(d)
  d.commit()
  if d.execute("PRAGMA journal_mode=DELETE").fetchone()[0].lower()!="delete":raise ValueError("db_backup_journal_mode")
  if d.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("db_backup_integrity")
 if any(pathlib.Path(str(dst)+suffix).exists() for suffix in ("-wal","-shm","-journal")):raise ValueError("db_backup_sidecar_remaining")
def http(path,token=None):
 req=urllib.request.Request("http://127.0.0.1:8788"+path)
 if token:req.add_header("Authorization","Basic "+base64.b64encode(("admin:"+token).encode()).decode())
 try:
  with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=10) as r:return r.status,r.read(2*1024**2)
 except urllib.error.HTTPError as ex:return ex.code,b""
def wait_health(owner=False):
 token=(ROOT/"panel.password").read_text().strip()
 if not token:raise ValueError("missing_panel_password")
 for _ in range(25):
  try:
   if active() and http("/")[0]==401:
    if not owner:return
    code,raw=http("/editorial-workspace-v1",token)
    if code==200 and "рабочие данные · только чтение" in raw.decode("utf-8") and http("/?page=feed",token)[0]==200:return
  except (OSError,ValueError):pass
  time.sleep(2)
 raise RuntimeError("health_check_failed")
def put(p,raw,uid,gid,mode):
 if p.is_relative_to(ROOT):
  verify_path(p)
  here=ROOT
  for part in p.relative_to(ROOT).parts[:-1]:
   here=here/part
   if not here.exists():
    here.mkdir(mode=0o750);os.chown(here,0,gid);os.chmod(here,0o750)
   elif not here.is_dir():raise ValueError("not_directory")
 else:p.parent.mkdir(parents=True,exist_ok=True)
 fd,tmp=tempfile.mkstemp(prefix=".arz-owner-",dir=p.parent)
 try:
  with os.fdopen(fd,"wb") as w:w.write(raw);w.flush();os.fsync(w.fileno());os.fchown(w.fileno(),uid,gid);os.fchmod(w.fileno(),mode)
  os.replace(tmp,p)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
def manual_rollback(path):
 backup=pathlib.Path(path).resolve()
 if backup.parent!=BACKUP or not backup.name.startswith("owner-release-") or backup.stat().st_uid!=0 or stat.S_IMODE(backup.stat().st_mode)&0o077:raise ValueError("invalid_backup")
 record=json.loads((backup/"rollback.json").read_text())
 if record.get("state")!="installed":raise ValueError("release_not_installed")
 for n,d in record["new_hashes"].items():
  p=ROOT/n;verify_path(p)
  if not p.is_file() or sha(p.read_bytes())!=d:raise ValueError("current_release_changed:"+n)
 for n,d in EXPECTED.items():
  if sha((backup/n).read_bytes())!=d:raise ValueError("backup_hash_mismatch")
 if not DROP.is_file() or sha(DROP.read_bytes())!=record["drop_hash"]:raise ValueError("dropin_changed")
 run("systemctl","stop",SERVICE)
 for n in reversed(list(record["new_hashes"])):
  p=ROOT/n
  if n in EXPECTED:
   st=record["old_stats"][n];put(p,(backup/n).read_bytes(),st["uid"],st["gid"],st["mode"])
  else:p.unlink()
 DROP.unlink();run("systemctl","daemon-reload");run("systemctl","start",SERVICE);wait_health()
 record["state"]="rolled_back";(backup/"rollback.json").write_text(json.dumps(record))
 print("ROLLBACK_OK databases_retained="+str(backup),flush=True)

def main():
 if os.geteuid()!=0 or len(sys.argv)!=3 or sys.argv[1] not in ("--apply","--rollback"):raise SystemExit("usage: root install_owner_release.py --apply candidate.zip OR --rollback backup_path")
 if sys.argv[1]=="--rollback":manual_rollback(sys.argv[2]);return
 os.umask(0o077);files=package(pathlib.Path(sys.argv[2]));baseline();wait_health()
 import pwd
 user=pwd.getpwnam("arzpulse")
 pre=prop("ExecStart");m=re.search(r"(?:^|[ {;])path=([^ ;}]+)",pre)
 if not m:raise ValueError("cannot_resolve_service_python")
 interpreter=pathlib.Path(m[1])
 if not interpreter.exists() or not interpreter.name.startswith("python") or not (interpreter.is_relative_to(ROOT) or interpreter.is_relative_to(pathlib.Path("/usr/bin"))):raise ValueError("unexpected_service_python")
 # Strictly new package files only, no uninspected collision.
 for n in files:
  p=ROOT/n;verify_path(p)
  if n not in EXPECTED and p.exists():raise ValueError("existing_package_collision:"+n)
 dbs=[ROOT/"data"/"pulse.db"]
 cache=ROOT/"data"/"youtube-cache.db"
 if cache.exists():dbs.append(cache)
 data_size=sum(p.stat().st_size for p in dbs)
 if shutil.disk_usage(ROOT).free<2*data_size+8*1024**3+256*1024**2:raise ValueError("insufficient_space_for_backup_and_headroom")
 BACKUP.mkdir(mode=0o700,exist_ok=True)
 if BACKUP.is_symlink() or BACKUP.stat().st_uid!=0 or stat.S_IMODE(BACKUP.stat().st_mode)&0o077:raise ValueError("unsafe_backup_dir")
 backup=pathlib.Path(tempfile.mkdtemp(prefix="owner-release-",dir=BACKUP))
 original_stats={n:(ROOT/n).stat() for n in EXPECTED}
 for n in EXPECTED:shutil.copy2(ROOT/n,backup/n)
 # An actual current read-only SQLite copy, not the live DB.
 stage=pathlib.Path(tempfile.mkdtemp(prefix="arz-owner-preflight-"))
 try:
  for n,raw in files.items():
   p=stage/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
  (stage/"data").mkdir()
  for p in dbs:backup_db(p,stage/"data"/p.name)
  (stage/"panel.password").write_text("preflight-test-password");(stage/"telegram-sources.json").write_text('{"sources":[]}')
  # Execute only as the service user; no credentials; network calls blocked.
  for p in (stage,*stage.rglob("*")):
   os.chown(p,user.pw_uid,user.pw_gid);os.chmod(p,0o700 if p.is_dir() else 0o600)
  probe="""import sys,os,sqlite3,socket,threading,urllib.request,base64,types
from pathlib import Path
root=Path(sys.argv[1]);sys.path.insert(0,str(root));os.chdir(root)
def deny(*a,**k):raise RuntimeError('external network denied in preflight')
old=socket.socket.connect;old_ex=socket.socket.connect_ex
def connect(self,a):
 if not isinstance(a,tuple) or a[0]!='127.0.0.1':return deny()
 return old(self,a)
def connect_ex(self,a):
 if not isinstance(a,tuple) or a[0]!='127.0.0.1':return deny()
 return old_ex(self,a)
socket.socket.connect=connect;socket.socket.connect_ex=connect_ex
os.environ['ARZPULSE_EDITORIAL_WORKSPACE']='owner-readonly-v1'
for k in ('ARZPULSE_OBSERVED_QUEUE_PREVIEW','ARZPULSE_COMPLAINT_V1_PREVIEW','ARZPULSE_CASEV1_PREVIEW','ARZPULSE_RADAR_V1_PREVIEW','ARZPULSE_AUCTION_SCHEDULE_PREVIEW'):os.environ.pop(k,None)
keys=('messages','message_lifecycle','external_entries','forum_details','editorial_events','knowledge_forum_observations','catalog')
def counts():
 with sqlite3.connect(root/'data'/'pulse.db') as c:
  if c.execute('pragma quick_check').fetchone()[0]!='ok':raise RuntimeError('integrity')
  names={r[0] for r in c.execute("select name from sqlite_master where type='table'")}
  return {k:c.execute('select count(*) from '+k).fetchone()[0] for k in keys if k in names}
def policy():
 with sqlite3.connect(root/'data'/'pulse.db') as c:
  if not c.execute("select 1 from sqlite_master where name='external_sources'").fetchone():return {}
  return dict(c.execute("select id,enabled from external_sources"))
before=counts();source_policy=policy()
import app
after=counts();after_policy=policy()
if any(after_policy.get(k)!=v for k,v in source_policy.items()) or any(v for k,v in after_policy.items() if k not in source_policy):raise RuntimeError('source_policy_change')
if any(after.get(k,-1)<v for k,v in before.items()):raise RuntimeError('row_count_decrease')
with app.ThreadingHTTPServer(('127.0.0.1',0),app.Panel) as s:
 t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
 try:
  u='http://127.0.0.1:'+str(s.server_port);auth='Basic '+base64.b64encode(b'admin:preflight-test-password').decode()
  op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
  for p in ('/editorial-workspace-v1','/editorial-workspace-v1?section=radar','/editorial-workspace-v1?section=selection','/editorial-workspace-v1?section=analytics','/?page=feed'):
   with op.open(urllib.request.Request(u+p,headers={'Authorization':auth}),timeout=20) as r:
    if r.status!=200:raise RuntimeError('bad route')
    if p.startswith('/editorial-workspace') and 'рабочие данные · только чтение' not in r.read().decode():raise RuntimeError('owner mode missing')
 finally:s.shutdown();t.join()
print('COPY_PREFLIGHT_OK')
"""
  result=run("runuser","-u","arzpulse","--","env","-i","PATH=/usr/bin:/bin","LANG=C.UTF-8",str(interpreter),"-B","-c",probe,str(stage),timeout=120)
  if "COPY_PREFLIGHT_OK" not in result.stdout:raise RuntimeError("copy_preflight_failed")
  print("COPY_PREFLIGHT_OK",flush=True)
 finally:
  shutil.rmtree(stage) # only our private, newly created staging tree
 # Stop only for final SQLite backup and measured file swap.
 baseline();changed=[];stopped=False;drop_created=False
 try:
  run("systemctl","stop",SERVICE);stopped=True
  for p in dbs:backup_db(p,backup/p.name)
  for n,raw in files.items():
   p=ROOT/n;verify_path(p)
   if n in EXPECTED:
    st=p.stat()
    if sha(p.read_bytes())!=EXPECTED[n]:raise ValueError("baseline_changed_after_stop")
    uid,gid,mode=st.st_uid,st.st_gid,stat.S_IMODE(st.st_mode)
   else:uid,gid,mode=0,user.pw_gid,0o640
   changed.append(n);put(p,raw,uid,gid,mode)
  DROP.parent.mkdir(parents=True,exist_ok=True)
  if DROP.exists():raise ValueError("dropin_collision")
  drop_created=True
  put(DROP,b'[Service]\nEnvironment=ARZPULSE_EDITORIAL_WORKSPACE=owner-readonly-v1\nEnvironment=ARZPULSE_OBSERVED_QUEUE_PREVIEW=\nEnvironment=ARZPULSE_COMPLAINT_V1_PREVIEW=\nEnvironment=ARZPULSE_CASEV1_PREVIEW=\nEnvironment=ARZPULSE_RADAR_V1_PREVIEW=\nEnvironment=ARZPULSE_AUCTION_SCHEDULE_PREVIEW=\n',0,0,0o644)
  run("systemctl","daemon-reload");run("systemctl","start",SERVICE);wait_health(True)
  record=dict(state="installed",new_hashes={n:sha(raw) for n,raw in files.items()},old_stats={n:dict(uid=st.st_uid,gid=st.st_gid,mode=stat.S_IMODE(st.st_mode)) for n,st in original_stats.items()},drop_hash=sha(DROP.read_bytes()))
  (backup/"rollback.json").write_text(json.dumps(record))
  print("OWNER_RELEASE_LIVE backup="+str(backup),flush=True)
 except BaseException:
  if stopped:
   run("systemctl","stop",SERVICE,check=False)
   for n in reversed(changed):
    p=ROOT/n
    if n in EXPECTED:
     old=backup/n;st=original_stats[n];put(p,old.read_bytes(),st.st_uid,st.st_gid,stat.S_IMODE(st.st_mode))
    elif p.exists():p.unlink()
   if drop_created and DROP.exists():DROP.unlink()
   run("systemctl","daemon-reload",check=False);run("systemctl","start",SERVICE,check=False)
   wait_health()
   print("ROLLBACK_OK backup="+str(backup),flush=True)
  raise
if __name__=="__main__":
 try:
  if os.geteuid()!=0:raise ValueError("root_required")
  fd=os.open("/run/lock/arzpulse-deploy.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
  with os.fdopen(fd,"w") as lock:
   fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);main()
 except Exception as e:print("STOP:",type(e).__name__,str(e)[:300],file=sys.stderr);sys.exit(1)
