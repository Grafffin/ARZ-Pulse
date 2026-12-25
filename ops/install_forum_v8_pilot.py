#!/usr/bin/env python3
"""Owner-authorized P65 one-cohort pilot. Exactly one reviewed app.py, one
time-limited drop-in. Never overwrites data, adjusts collectors, or sends API
requests. Exit/rollback on baseline mismatch, unhealthy service or bad lease.
"""
import contextlib, fcntl, hashlib, json, os, pathlib, re, shutil, sqlite3, stat, subprocess, sys, tempfile, time, urllib.request, urllib.error, base64
ROOT=pathlib.Path('/opt/arzpulse')
SERVICE='arzpulse.service'
BACKUPS=pathlib.Path('/var/backups/arzpulse-deploy')
DROP=pathlib.Path('/etc/systemd/system/arzpulse.service.d/91-forum-v8-pilot.conf')
OWNER_DROP=DROP.parent/'90-owner-editorial.conf'
OLD='473f4b0dded4c81f8a6503655d6a60f2f9534f9ee6e99a000a19f9d515b7984a'
NEW='6f07aad6ba186d1f6fd539e99775efccd7112b1c1916866e0bb88e60accc3cd9'
OTHER={'panel_ui.py':'86779700493b096e2ede3eeaa0fd96b483bc3c823817417a0fbc327c9d179304','semantic.py':'75b3f32e6e67787cd472e1311e0dceef080d56ff0858d4b634dd724dca62050f','radar.py':'de294b7775569272fff67f862ccb1c00d1c3cf928039b779615660112f0f2a72','ocr.py':'fef8ee1f6d9926afacfacca695b6b83fa8732fe2264cb9c7fe6175ba1a927bd1'}
SOURCES=frozenset(('forum.3630','forum.3548','forum.1202','forum.1203','forum.1294','forum.1215','forum.3870','forum.1218'))
MAX_SECONDS=21600
MAX_ROWS=128
GIB=1024**3
def sha(raw):return hashlib.sha256(raw).hexdigest()
def checked_regular(path):
 if path.is_symlink() or not path.is_file():raise ValueError('unsafe_file:'+path.name)
 return path.read_bytes()
def run(*args,timeout=60):
 return subprocess.run(args,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=timeout).stdout.strip()
def prop(name):return run('systemctl','show',SERVICE,'-p',name,'--value')
def identity():
 if ROOT.is_symlink() or prop('User')!='arzpulse' or prop('WorkingDirectory')!=str(ROOT):raise ValueError('service_identity')
 if DROP.parent.is_symlink() or not OWNER_DROP.is_file() or OWNER_DROP.is_symlink():raise ValueError('owner_mode_missing')
 if prop('MemoryMax')!=str(2*GIB):raise ValueError('memory_limit_changed')
 for name,digest in OTHER.items():
  if sha(checked_regular(ROOT/name))!=digest:raise ValueError('runtime_baseline_changed:'+name)
def payload(path):
 raw=checked_regular(path)
 if sha(raw)!=NEW or len(raw)>1024**2:raise ValueError('candidate_sha_mismatch')
 compile(raw,'app.py','exec')
 return raw
def lease_and_drop(now,enabled):
 if type(now) is not int or now<1 or not set(enabled) or not set(enabled)<=SOURCES:raise ValueError('invalid_cohort')
 lease=dict(start=now,end=now+MAX_SECONDS,sources=sorted(set(enabled)),max_rows=MAX_ROWS)
 value=json.dumps(lease,separators=(',',':'),sort_keys=True)
 return lease,('[Service]\nEnvironment=ARZPULSE_FORUM_SHADOW_V8=local-shadow-v8-leased-v1\nEnvironment='+json.dumps('ARZPULSE_FORUM_SHADOW_V8_LEASE='+value)+'\n').encode()
def put(path,data,st=None):
 if path.is_symlink():raise ValueError('unsafe_target')
 fd,temp=tempfile.mkstemp(prefix='.arz-v8-',dir=path.parent)
 try:
  with os.fdopen(fd,'wb') as f:
   f.write(data);f.flush();os.fsync(f.fileno())
   os.fchown(f.fileno(),st.st_uid if st else 0,st.st_gid if st else 0);os.fchmod(f.fileno(),stat.S_IMODE(st.st_mode) if st else 0o644)
  os.replace(temp,path)
 finally:
  if os.path.exists(temp):os.unlink(temp)
def http(path,auth=False):
 req=urllib.request.Request('http://127.0.0.1:8788'+path)
 if auth:
  pw=checked_regular(ROOT/'panel.password').decode().strip()
  if not pw:raise ValueError('missing_panel_auth')
  req.add_header('Authorization','Basic '+base64.b64encode(('admin:'+pw).encode()).decode())
 try:
  with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=15) as r:return r.status,r.read(2*1024**2)
 except urllib.error.HTTPError as e:return e.code,b''
def diag():
 code,raw=http('/healthz/editorial-diagnostics')
 if code!=200:raise RuntimeError('diagnostic_http')
 x=json.loads(raw)
 return {k:x.get(k) for k in ('observed_at','queue','reply_first_blocker','closed_reply_content','forum_shadow_v8')}
def check_health(expect_lease=None):
 if prop('ActiveState')!='active' or http('/')[0]!=401 or http('/editorial-workspace-v1')[0]!=401:raise RuntimeError('unauth_or_service')
 code,raw=http('/editorial-workspace-v1',True)
 if code!=200 or 'рабочие данные · только чтение' not in raw.decode('utf-8') or http('/?page=feed',True)[0]!=200:raise RuntimeError('owner_legacy_routes')
 info=diag();v=info.get('forum_shadow_v8') or {}
 if expect_lease is None:
  if v.get('enabled') is not False:raise RuntimeError('unexpected_active_v8')
 else:
  actual=v.get('lease') or {};digest=sha(json.dumps(expect_lease,sort_keys=True,separators=(',',':')).encode())
  if not v.get('enabled') or actual.get('active') is not True or actual.get('policy_sha256')!=digest or actual.get('source_count')!=len(expect_lease['sources']) or actual.get('max_rows')!=MAX_ROWS or v.get('publication_ready') is not False:raise RuntimeError('lease_not_verified')
  if v.get('recorded_cohort') and v['recorded_cohort']['policy_sha256']!=digest:raise RuntimeError('recorded_cohort_mismatch')
 return info
def wait_health(lease=None):
 for _ in range(25):
  try:return check_health(lease)
  except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):time.sleep(2)
 raise RuntimeError('health_timeout')
def db_backup(src,dst):
 with contextlib.closing(sqlite3.connect(src.as_uri()+'?mode=ro',uri=True,timeout=20)) as c, contextlib.closing(sqlite3.connect(dst)) as d:
  c.backup(d);d.commit()
  if d.execute('PRAGMA journal_mode=DELETE').fetchone()[0].lower()!='delete' or d.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('backup_integrity')
 if any(pathlib.Path(str(dst)+s).exists() for s in ('-wal','-shm','-journal')):raise ValueError('backup_sidecars')
def resource():
 mem=int(prop('MemoryCurrent'));free=shutil.disk_usage(ROOT).free
 if mem>=2*GIB*8//10 or free<=8*GIB+256*1024**2:raise ValueError('resource_headroom')
 return dict(memory_current=mem,memory_max=2*GIB,free_bytes=free,nrestarts=int(prop('NRestarts')))
def sample_latency():
 values=[]
 for _ in range(10):
  t=time.monotonic()
  if http('/healthz')[0]!=200:raise ValueError('health_probe')
  values.append(round((time.monotonic()-t)*1000));time.sleep(.1)
 return sorted(values)[9] # empirical nearest-rank p95, n=10, no external API
def record(backup,value):
 put(backup/'pilot.json',(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode(),backup.stat())
 os.chmod(backup/'pilot.json',0o600)
def apply(candidate):
 raw=payload(candidate);identity()
 if DROP.exists() or DROP.is_symlink() or sha(checked_regular(ROOT/'app.py'))!=OLD:raise ValueError('baseline_or_pilot_already_exists')
 before=check_health();res0=resource();lat0=sample_latency()
 db=ROOT/'data'/'pulse.db'
 if db.is_symlink() or not db.is_file() or db.parent.is_symlink():raise ValueError('unsafe_database')
 with contextlib.closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=15)) as c:
  c.execute('PRAGMA query_only=ON')
  enabled=[r[0] for r in c.execute('SELECT id FROM external_sources WHERE enabled=1 AND provider=? AND id IN ('+','.join('?' for _ in SOURCES)+')',('forum_thread',*sorted(SOURCES)))]
  if not enabled:raise ValueError('no_enabled_approved_sources')
  if c.execute("SELECT 1 FROM sqlite_master WHERE name IN ('knowledge_forum_shadow_v8','knowledge_forum_shadow_v8_lease')").fetchone():raise ValueError('existing_pilot_requires_review')
 if res0['free_bytes']<=2*db.stat().st_size+8*GIB+256*1024**2:raise ValueError('insufficient_backup_headroom')
 BACKUPS.mkdir(mode=0o700,exist_ok=True)
 if BACKUPS.is_symlink() or BACKUPS.stat().st_uid!=0 or stat.S_IMODE(BACKUPS.stat().st_mode)&0o077:raise ValueError('unsafe_backup_dir')
 backup=pathlib.Path(tempfile.mkdtemp(prefix='forum-v8-pilot-',dir=BACKUPS))
 old=checked_regular(ROOT/'app.py');st=(ROOT/'app.py').stat()
 (backup/'app.py').write_bytes(old);(backup/'candidate.py').write_bytes(raw)
 db_backup(db,backup/'pulse.db')
 resource()
 lease,drop=lease_and_drop(int(time.time()),enabled);(backup/'pilot.conf').write_bytes(drop)
 rec=dict(state='prepared',old_sha=OLD,new_sha=NEW,drop_sha=sha(drop),lease=lease,old_mode=stat.S_IMODE(st.st_mode),old_uid=st.st_uid,old_gid=st.st_gid,before=before,resource_before=res0,legacy_health_p95_ms_before=lat0,external_reads=0,paid_micro=0,publication_ready=False)
 record(backup,rec)
 stopped=False;changed=False;config=False
 try:
  run('systemctl','stop',SERVICE);stopped=True
  if sha(checked_regular(ROOT/'app.py'))!=OLD or DROP.exists():raise ValueError('baseline_drift_after_stop')
  put(ROOT/'app.py',raw,st);changed=True
  put(DROP,drop);config=True
  run('systemctl','daemon-reload');run('systemctl','start',SERVICE)
  after=wait_health(lease);res1=resource();lat1=sample_latency()
  if lat1>lat0+max(50,lat0//4):raise ValueError('legacy_health_latency_regression')
  identity()
  if sha(checked_regular(ROOT/'app.py'))!=NEW:raise ValueError('post_start_sha_mismatch')
  rec.update(state='active',after=after,resource_after=res1,legacy_health_p95_ms_after=lat1);record(backup,rec)
  print(json.dumps(dict(result='V8_PILOT_LIVE',backup=str(backup),lease=lease,app_sha=NEW,resource_after=res1,legacy_health_p95_ms_before=lat0,legacy_health_p95_ms_after=lat1,shadow=after['forum_shadow_v8'],publication_ready=False),ensure_ascii=False,sort_keys=True),flush=True)
 except BaseException:
  if changed or config:
   run('systemctl','stop',SERVICE)
   if changed:put(ROOT/'app.py',old,st)
   if config:
    if sha(checked_regular(DROP))!=sha(drop):raise RuntimeError('pilot_dropin_changed_do_not_overwrite')
    DROP.unlink()
   run('systemctl','daemon-reload')
  if stopped:run('systemctl','start',SERVICE);wait_health()
  rec['state']='rolled_back';record(backup,rec)
  print('V8_ROLLBACK_OK backup='+str(backup),flush=True)
  raise
def rollback(backup):
 p=backup.resolve()
 if p.parent!=BACKUPS or not p.name.startswith('forum-v8-pilot-') or p.stat().st_uid!=0 or stat.S_IMODE(p.stat().st_mode)&0o077:raise ValueError('unsafe_backup')
 rec=json.loads(checked_regular(p/'pilot.json'));identity()
 if rec.get('state')!='active' or rec.get('old_sha')!=OLD or rec.get('new_sha')!=NEW or sha(checked_regular(ROOT/'app.py'))!=NEW or sha(checked_regular(DROP))!=rec['drop_sha']:raise ValueError('current_pilot_changed')
 old=checked_regular(p/'app.py')
 if sha(old)!=OLD:raise ValueError('backup_sha_mismatch')
 raw=checked_regular(ROOT/'app.py');drop=checked_regular(DROP);st=(ROOT/'app.py').stat()
 run('systemctl','stop',SERVICE)
 try:
  put(ROOT/'app.py',old,st);DROP.unlink();run('systemctl','daemon-reload');run('systemctl','start',SERVICE);wait_health()
 except BaseException:
  run('systemctl','stop',SERVICE);put(ROOT/'app.py',raw,st);put(DROP,drop);run('systemctl','daemon-reload');run('systemctl','start',SERVICE);raise
 rec['state']='rolled_back';record(p,rec);print('V8_ROLLBACK_OK backup='+str(p),flush=True)
def main():
 if os.geteuid()!=0 or len(sys.argv)!=3 or sys.argv[1] not in ('--apply','--rollback'):raise SystemExit('root: install_forum_v8_pilot.py --apply app.py OR --rollback backup')
 os.umask(0o077)
 with os.fdopen(os.open('/run/lock/arzpulse-deploy.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600),'w') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  (apply if sys.argv[1]=='--apply' else rollback)(pathlib.Path(sys.argv[2]))
if __name__=='__main__':
 try:main()
 except Exception as e:print('STOP:',type(e).__name__,str(e),file=sys.stderr);sys.exit(1)
