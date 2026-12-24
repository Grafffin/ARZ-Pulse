import importlib.util,sys,types,tempfile,pathlib,shutil,time,json,datetime
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time())
 sid=next(k for k,v in m.EXT_FORUM_CONFIG.items() if v['kind']=='complaint' and v['server']=='Drake')
 disabled=next(k for k,v in m.EXT_FORUM_CONFIG.items() if v['kind']=='complaint' and v['server']=='Tucson')
 def stamp(offset):return datetime.datetime.fromtimestamp(now-offset,datetime.timezone.utc).isoformat()
 def ent(i,date,url=None):return (str(i),'Фиктивная жалоба '+str(i),url or 'https://forum.arizona-rp.com/threads/'+str(i)+'/',date,'Drake · Жалоба: заявление, не доказанный факт · Закрыта')
 m.external_save(sid,[ent(111,stamp(30)),ent(112,stamp(60)),ent(113,stamp(90)),ent(114,stamp(72*3600)),ent(115,''),ent(116,stamp(60)[:10]),ent(117,stamp(120),'https://evil.example/threads/117/'),ent(118,stamp(360)),ent(119,stamp(480))],{},now)
 m.external_save(disabled,[ent(121,stamp(10))],{},now)
 with m.db() as c:
  c.execute("UPDATE external_sources SET enabled=0 WHERE id=?",(disabled,))
  c.execute("UPDATE forum_details SET phase='done',reply_label='Ответов пока нет' WHERE thread_id='111'")
  # Manual current revision never requeued; stale old revision can be recovered.
  c.execute("INSERT INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated) VALUES('118',?,'forum_thread',1,'fixture','manual',?,?)",(sid,now,now))
  c.execute("INSERT INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated) VALUES('119',?,'forum_thread',0,'fixture','stale',?,?)",(sid,now,now))
  assert m.forum_recent_detail_candidates(c,now,None)==3
  assert [r[1] for r in m.forum_recent_detail_candidates(c,now,32)]==['112','113','119']
 # No default backfill when invoked as another work class fallback.
 assert not m.external_forum_detail_tick(now)
 calls=[];real=m.time.time;tick=now
 def req(url,key):
  route=url.split('/api/v1/')[1];calls.append(route)
  if route.startswith('forum/thread/') and '/posts' not in route:
   tid=int(route.split('/')[-1]);data=dict(id=tid,pages_count=1,is_closed=True,thread_post_id=tid*10,prefix='Закрыто')
  elif '/posts' in route:
   tid=int(route.split('/')[2]);data=[str(tid*10),str(tid*10+1)]
  else:
   pid=int(route.split('/')[-1]);data=dict(id=pid,thread=dict(id=pid//10),url='https://forum.arizona-rp.com/posts/'+str(pid)+'/',create_date=now,text_content='Ответ рассмотрен.')
  return 200,{},json.dumps(dict(status='success',data=data)).encode()
 m.external_forum_request=req
 try:
  m.time.time=lambda:tick
  assert m.external_forum_detail_primary_tick(tick) and calls==['forum/thread/112']
  assert not m.external_forum_detail_primary_tick(tick+1) and len(calls)==1
  tick+=15;assert m.external_forum_detail_primary_tick(tick) and calls[-1]=='forum/thread/112/posts?page=1'
  tick+=15;assert m.external_forum_detail_primary_tick(tick) and calls[-1]=='forum/post/1121'
  tick+=15;assert m.external_forum_detail_primary_tick(tick) and calls[-1]=='forum/thread/113'
  with m.db() as c:
   assert c.execute("SELECT phase FROM forum_details WHERE thread_id='118'").fetchone()==('manual',)
   assert c.execute("SELECT count(*) FROM forum_calls").fetchone()==(4,)
   assert m.forum_recent_detail_candidates(c,tick,None)==1
  m.external_forum_enable(False);tick+=15;assert not m.external_forum_detail_primary_tick(tick)
 finally:m.time.time=real
 # Serial scheduler: listing takes precedence over idle; no forced calls, no
 # historical auction seed in fallback, no extra work when resource guard not normal.
 order=[]
 def mock(name,value):
  def f(*args,prefer_official=False):order.append(name);return value
  return f
 m.external_tick=mock('listing',True);m.external_forum_detail_primary_tick=mock('detail',True);m.external_auction_tick=mock('auction',True)
 m.external_auction_primary_tick=mock('auction_primary',True);m.external_forum_detail_tick=mock('detail_regular',True)
 m.external_forum_scope_tick=mock('scope',False);m.external_yt_discovery_tick=mock('discovery',False);m.resource_snapshot=lambda:{'state':'normal'}
 assert m.external_worker_slot(2,now) and order==['listing'];order.clear()
 assert m.external_worker_slot(4,now) and order==['auction_primary'];order.clear()
 m.external_tick=mock('listing',False)
 assert m.external_worker_slot(2,now) and order==['listing','detail'];order.clear()
 m.resource_snapshot=lambda:{'state':'heavy_paused'}
 assert not m.external_worker_slot(2,now) and order==['listing']
 # Synthetic 24 normal worker slots, eight 3-phase jobs, 18 idle listing slots.
 # Existing 6 reserved detail slots vs available 18 idle slots: not live rate.
 def simulate(idle_enabled):
  progress=0; listings=0; provider_calls=0
  def details(*_):
   nonlocal progress,provider_calls
   if progress>=24:return False
   progress+=1;provider_calls+=1;return True
  def listing(*_,prefer_official=False):
   nonlocal listings,provider_calls
   if listings>=8:return False
   listings+=1;provider_calls+=1;return True
  m.forum_citation_category_tick=lambda *_:False
  m.external_auction_primary_tick=m.external_auction_tick=m.external_forum_scope_tick=m.external_yt_discovery_tick=lambda *_:False
  m.external_forum_detail_primary_tick=m.external_forum_detail_tick=details
  m.external_tick=listing;m.resource_snapshot=lambda:{'state':'normal' if idle_enabled else 'heavy_paused'}
  for i in range(1,25):m.external_worker_slot(i,now)
  return progress//3,listings,provider_calls
 before=simulate(False);after=simulate(True)
 assert before==(2,8,14) and after==(5,8,24),(before,after)
 print('LAB 24 slots, 8 listings preserved; completed',before[0],'→',after[0],'detail jobs; max 1 provider call/slot')

 print('PASS recent exact dates only, current manual/done not repeated, paused/wrong URL excluded, shared 15s pacing, finish first, idle-only fallback and memory guard')
