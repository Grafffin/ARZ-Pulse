import importlib.util,sys,types,tempfile,pathlib,shutil,time,json,ast,asyncio,datetime,sqlite3
import semantic
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=semantic
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 peer=-1001234567890;h=m.EDITORIAL_OFFICIAL_TG_HANDLE;now=int(time.time())
 item=dict(id='tg:'+h,platform='tg',handle=h,url='https://t.me/'+h,status='active_verified',ingest_mode='public_posts_only')
 e=types.SimpleNamespace(username=h,usernames=[],broadcast=True)
 with m.db() as c:
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(h,peer,now))
  c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'official',?,1)",(peer,h))
  c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)))
  for i in range(1,8):c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer,i,now-i,'Патч и транспорт'))
  c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer,8,now-4*86400,'Старое'))
  c.execute("INSERT INTO message_lifecycle(chat,id,revision,deleted) VALUES(?,?,1,0)",(peer,1))
  assert m.official_tg_observe(c,h,peer,peer,e,now)
  r=m.editorial_official_tg_desk(c,now);assert r['model_lifecycle']==dict(current=1,missing=6,recheck={})
 # Local derived suggestion is allowed but cannot enter paid queue.
 entry=dict(url='https://t.me/'+h+'/2',revision=1)
 m._model_official_display(peer,entry,now);assert entry['model_context_unversioned'] and entry['local_model_angle']=='explain_change'
 assert m.editorial_model_current(f'official_tg:{-peer}:2',now) is None
 # Scheduler cap, exact source and current remote message observation,
 # no guessing from snapshot; mismatch remains unversioned.
 calls=[]
 main=next(n for n in ast.parse(pathlib.Path('app.py').read_text()).body if isinstance(n,ast.AsyncFunctionDef) and n.name=='main')
 fn=next(n for n in main.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='official_model_recheck')
 class FakeClient:
  async def get_messages(self,entity,ids):
   calls.append(ids)
   return [types.SimpleNamespace(id=i,peer_id=peer if i!=3 else peer-1,date=datetime.datetime.fromtimestamp(now-i,datetime.timezone.utc),raw_text='Патч и транспорт',sticker=False,gif=False,photo=None,document=None,video=False,media=None) for i in ids if i!=4]
 async def store(p,msg):
  with m.db() as c:
   m.official_model_observe_unversioned(c,p,msg.id,now-msg.id,'wrong' if msg.id==5 else 'Патч и транспорт',0,'')
  return True
 async def wait_provider():pass
 env=dict(official_model_recheck_reserve=m.official_model_recheck_reserve,official_model_recheck_finish=m.official_model_recheck_finish,time=time,client=FakeClient(),wait_provider=wait_provider,utils=types.SimpleNamespace(get_peer_id=lambda p:p),store=store,media_kind=m.media_kind,sqlite3=sqlite3,db=m.db,errors=types.SimpleNamespace(FloodWaitError=TimeoutError),pause_provider=lambda n:None)
 exec(compile(ast.Module(body=[fn],type_ignores=[]),'fixture','exec'),env)
 asyncio.run(env['official_model_recheck'](e,peer))
 assert calls==[[7,6,5,4,3]],calls
 assert m.official_model_recheck_reserve(peer,now+1)==[]
 with m.db() as c:
  expected={'observed_current':2,'mismatch':1,'not_returned':2}
  assert m.official_model_lifecycle_summary(c,peer,now)==dict(current=3,missing=4,recheck=expected)
  assert c.execute('SELECT count(*) FROM messages').fetchone()[0]==8
  assert not m.official_model_observe_unversioned(c,peer,5,now-5,'wrong',0,'')
  # Run an ordinary batch with actual store and one local failure between valid records.
  for i in range(11,14):
   c.execute('INSERT INTO messages VALUES(?,?,?,?,0)',(peer,i,now-i,'Патч и транспорт'))
   c.execute('INSERT INTO seen VALUES(?,?)',(peer,i))
  c.execute('UPDATE official_model_recheck_budget SET next_due=0')
 actual_store=next(n for n in main.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='store')
 env.update(capacity=lambda:True,media_identity=m.media_identity,invalidate_message=m.invalidate_message,official_model_observe_unversioned=m.official_model_observe_unversioned)
 exec(compile(ast.Module(body=[actual_store],type_ignores=[]),'fixture','exec'),env)
 real_store=env['store']
 async def isolated_store(p,msg):
  if msg.id==12:raise sqlite3.OperationalError('private error omitted')
  if msg.id==13:msg.raw_text='Патч изменён';msg.edit_date=datetime.datetime.fromtimestamp(now,datetime.timezone.utc)
  return await real_store(p,msg)
 env['store']=isolated_store
 asyncio.run(env['official_model_recheck'](e,peer))
 assert calls[-1]==[13,12,11,2],calls
 with m.db() as c:
  assert dict(c.execute('SELECT mid,state FROM official_model_rechecks WHERE mid>=11'))=={11:'observed_current',12:'local_db_error',13:'observed_current'}
  assert c.execute('SELECT revision FROM message_lifecycle WHERE id=13').fetchone()==(2,)
  assert c.execute('SELECT text FROM messages WHERE id=13').fetchone()==('Патч изменён',)
  assert not c.execute('SELECT 1 FROM message_lifecycle WHERE id=12').fetchone()
  c.execute('UPDATE official_tg_identity SET observed=?',(now-901,))
 assert m.official_model_recheck_reserve(peer,now+21601)==[]
 print('PASS aggregate current/missing, safe local snapshot without paid calls, one bounded 5-ID request, 6h cooldown, exact peer/content/date, mismatch/no deletion and proof expiry')
