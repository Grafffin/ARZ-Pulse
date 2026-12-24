"""Independent provider/local failure paths, read budget and resource guard."""
import asyncio,datetime,importlib.util,pathlib,shutil,sys,tempfile,time,types,json,sqlite3
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 now=int(time.time());peer=-1001234567890;h=m.EDITORIAL_OFFICIAL_TG_HANDLE
 item=dict(id='tg:'+h,platform='tg',handle=h,url='https://t.me/'+h,status='active_verified',ingest_mode='public_posts_only')
 with m.db() as c:
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(h,peer,now))
  c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,1)",(peer,h))
  c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)))
  assert m.official_tg_observe(c,h,peer,peer,types.SimpleNamespace(username=h,usernames=[],broadcast=True),now)
  for mid in range(1,5):c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer,mid,now-100+mid,'Обновление '+str(mid)))
 calls=[];pauses=[]
 async def wait():pass
 def msg(mid,p=peer,delta=0):return types.SimpleNamespace(id=mid,peer_id=p,date=datetime.datetime.fromtimestamp(now-100+mid+delta,datetime.timezone.utc),raw_text='Обновление '+str(mid),media=None,sticker=None,gif=None,photo=None,document=None,video=None)
 async def fetch(entity,ids):
  calls.append(ids);return [msg(1),msg(2),msg(3,peer-1),None]
 async def store(p,x):
  if x.id==2:raise sqlite3.OperationalError('PRIVATE_DIAGNOSTIC_FIXTURE')
  with m.db() as c:return m.official_model_observe_unversioned(c,p,x.id,int(x.date.timestamp()),x.raw_text,0,'')
 cap=m.capacity;m.capacity=lambda:True
 asyncio.run(m.official_recheck_cycle(None,peer,fetch,store,lambda p:p,wait,pauses.append))
 with m.db() as c:
  states=dict(c.execute('SELECT mid,state FROM official_model_rechecks'));assert states=={1:'observed_current',2:'local_db_error',3:'not_returned',4:'not_returned'},states
  assert m.editorial_official_tg_availability(c)[1]=='ok'
  assert c.execute('SELECT count(*) FROM official_recheck_error_bands').fetchone()[0]==0
  assert 'PRIVATE_DIAGNOSTIC_FIXTURE' not in repr(list(c.iterdump()))
 asyncio.run(m.official_recheck_cycle(None,peer,fetch,store,lambda p:p,wait,pauses.append))
 assert len(calls)==1
 # Simulate the next existing 6h window, not an immediate production retry.
 with m.db() as c:
  c.execute('UPDATE official_model_recheck_budget SET next_due=0');c.execute('UPDATE official_model_rechecks SET checked=0')
 async def provider_failure(*a,**kw):raise TimeoutError('PRIVATE_PROVIDER')
 asyncio.run(m.official_recheck_cycle(None,peer,provider_failure,store,lambda p:p,wait,pauses.append))
 with m.db() as c:
  assert dict(c.execute('SELECT reason,count FROM official_recheck_error_bands'))=={'timeout':1}
  assert m.editorial_official_tg_availability(c)[1]=='ok'
  assert not 'PRIVATE_PROVIDER' in repr(list(c.iterdump()))
 # Source changed while awaiting provider: do not send reserved request.
 with m.db() as c:
  c.execute('UPDATE official_model_recheck_budget SET next_due=0');c.execute('UPDATE official_model_rechecks SET checked=0')
 async def removed():
  with m.db() as c:c.execute("INSERT INTO removed_sources VALUES(?)",(h,))
 async def unexpected(*a,**kw):raise AssertionError('request after source removal')
 asyncio.run(m.official_recheck_cycle(None,peer,unexpected,store,lambda p:p,removed,pauses.append))
 with m.db() as c:assert dict(c.execute("SELECT mid,state FROM official_model_rechecks WHERE mid>1"))=={2:'local_deferred',3:'local_deferred',4:'local_deferred'}
 # FloodWait remains global; no more calls until the existing reservation
 # interval. Single result/shape and status persistence are isolated.
 with m.db() as c:
  c.execute("DELETE FROM removed_sources WHERE name=?",(h,))
  c.execute('UPDATE official_model_recheck_budget SET next_due=0');c.execute('UPDATE official_model_rechecks SET checked=0')
 class FloodWaitError(Exception):seconds=180
 async def flood(*a,**kw):raise FloodWaitError()
 asyncio.run(m.official_recheck_cycle(None,peer,flood,store,lambda p:p,wait,pauses.append))
 assert pauses==[185]
 with m.db() as c:
  assert all(x[0]=='floodwait' for x in c.execute('SELECT state FROM official_model_rechecks WHERE mid>1'))
  c.execute('UPDATE official_model_recheck_budget SET next_due=0');c.execute('UPDATE official_model_rechecks SET checked=0')
 old_finish=m.official_model_recheck_finish
 def failing_finish(p,mid,when,status):
  if mid==2:raise sqlite3.OperationalError('secret')
  return old_finish(p,mid,when,status)
 m.official_model_recheck_finish=failing_finish
 async def bad_shape(*a,**kw):return {'unexpected':'reply'}
 asyncio.run(m.official_recheck_cycle(None,peer,bad_shape,store,lambda p:p,wait,pauses.append))
 with m.db() as c:
  assert dict(c.execute('SELECT mid,state FROM official_model_rechecks WHERE mid>1'))=={2:'reserved',3:'response_shape',4:'response_shape'}
  assert m.editorial_official_tg_availability(c)[1]=='ok'
 m.official_model_recheck_finish=old_finish
 # Resource test: cache far below the cap, never when close or archiving,
 # and preserve current minimum free space / mem gate.
 m.capacity=cap;m.resource_snapshot=lambda force=False:{'state':'normal'}
 real_disk=m.shutil.disk_usage
 m.shutil.disk_usage=lambda _:types.SimpleNamespace(free=20*1024**3)
 probes=[];size=[128*m.MIB]
 def probe():probes.append(size[0]);return size[0],1
 m.data_capacity_probe=probe;m.data_capacity_invalidate()
 assert all(m.capacity() for _ in range(200))
 assert len(probes)==1 and m.capacity_diagnostics()['hits']>=199
 m.data_capacity_invalidate(archive_active=True)
 assert m.capacity() and m.capacity() and len(probes)==3
 m.data_capacity_invalidate(archive_active=False)
 size[0]=m.DATA_CAPACITY_LIMIT-1
 assert m.capacity() and m.capacity() and len(probes)==5
 size[0]=m.DATA_CAPACITY_LIMIT;assert not m.capacity()
 m.data_capacity_invalidate();m.data_capacity_probe=lambda:(_ for _ in ()).throw(PermissionError('PRIVATE_PATH'))
 assert not m.capacity() and 'PRIVATE_PATH' not in repr(m.capacity_diagnostics())
 m.shutil.disk_usage=lambda _:types.SimpleNamespace(free=8*1024**3);assert not m.capacity()
 m.shutil.disk_usage=real_disk
 print('Official recheck/capacity PASS: one call per existing budget, provider vs local, source removal, 200 calls/1 scan, near cap and archive full scan; $0')
