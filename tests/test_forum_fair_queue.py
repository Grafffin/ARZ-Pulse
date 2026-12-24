import collections, datetime, importlib.util, json, pathlib, shutil, sys, tempfile, time, types
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py')
 (d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 m.capacity=lambda:True;m.heavy_ok=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());root='https://forum.arizona-rp.com/threads/'
 def stamp(delta):return datetime.datetime.fromtimestamp(now+delta,datetime.timezone.utc).isoformat()
 def seed(c,tid,age,wait,pending=False,phase='thread',stale=False):
  tid=str(tid)
  c.execute("INSERT INTO external_entries(provider,remote_id,title,url,first_seen,last_seen,revision,published_label,flags) VALUES('forum_thread',?,'Fixture',?,?,?,1,?,'Drake · Жалоба: заявление, не доказанный факт · Открыта')",(tid,root+tid+'/',now-age,now,stamp(-age)))
  c.execute("INSERT INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated) VALUES(?,'forum.3630','forum_thread',?,'Fixture',?,?,?)",(tid,2 if stale else 1,phase,now-wait,now))
  if pending:c.execute("INSERT INTO forum_listing_versions VALUES('forum_thread',?,1,?,1,?)",(tid,stamp(-age),now-wait))
 with m.db() as c:
  for i in range(20):seed(c,100+i,10*86400,10*3600+i)
  for i in range(60):seed(c,200+i,200+i,60)
  for i in range(20):seed(c,300+i,20000+i,1000+i,True)
  seed(c,401,300,5000,phase='post');seed(c,402,300,9000,phase='posts')
  seed(c,403,1,50000,phase='post',stale=True)
  seed(c,404,10,-3600) # not due
  row,plan,lane=m.forum_detail_select_policy(c,now);assert row[0]=='401' and lane=='continuation'
  m.forum_detail_dispatch_record(c,plan,lane);c.execute("UPDATE forum_details SET phase='done' WHERE thread_id='401'")
  row,plan,lane=m.forum_detail_select_policy(c,now);assert row[0]=='402' and lane=='continuation'
  m.forum_detail_dispatch_record(c,plan,lane);c.execute("UPDATE forum_details SET phase='done' WHERE thread_id='402'")
  before=list(c.iterdump());start=m.forum_detail_fair_summary(c,now);assert before==list(c.iterdump()) and start['started']==0
  old_selected=[];actual=collections.Counter()
  for i in range(40):
   row,plan,lane=m.forum_detail_select_policy(c,now);assert row and plan==lane
   tid=int(row[0]);actual[lane]+=1
   if lane=='oldest':old_selected.append(tid)
   m.forum_detail_dispatch_record(c,plan,lane)
   c.execute("UPDATE forum_details SET phase='done' WHERE thread_id=?",(row[0],))
   # Continually arriving fresher topics cannot starve the oldest lane.
   seed(c,500+i,1,1)
  assert actual=={'fresh':24,'recheck':10,'oldest':6},actual
  assert old_selected==[119,118,117,116,115,114],old_selected
  assert m.forum_detail_fair_summary(c,now)['reserved_continuations']==2
  c.execute("UPDATE forum_details SET phase='done' WHERE thread_id NOT IN ('100','403','404')")
  # First fresh slot falls back immediately, no idle query or extra API.
  row,plan,lane=m.forum_detail_select_policy(c,now);assert row[0]=='100' and plan=='fresh' and lane=='oldest'
  # Test actual reserve wait path cannot advance the wheel.
  count=m.forum_detail_fair_summary(c,now)['started']
 m.external_forum_reserve=lambda now:('wait',now+15)
 m.external_forum_request=lambda *args:(_ for _ in ()).throw(AssertionError('request after wait'))
 assert not m.external_forum_detail_tick(now)
 with m.db() as c:assert m.forum_detail_fair_summary(c,now)['started']==count
 m.external_forum_reserve=lambda now:('ok',now)
 m.external_forum_request=lambda *args:(429,{'Retry-After':'60'},'')
 assert m.external_forum_detail_tick(now)
 with m.db() as c:
  res=m.forum_detail_fair_summary(c,now);assert res['started']==41 and res['fallbacks']==1,res
  assert c.execute("SELECT cooldown FROM forum_budget WHERE id=1").fetchone()[0]>=now+60
 print('T3 PASS: 40 starts with continuous arrivals => 24 fresh/10 recheck/6 oldest; active, stale, deferred, reserve-wait, 429, persistent wheel; zero network')
