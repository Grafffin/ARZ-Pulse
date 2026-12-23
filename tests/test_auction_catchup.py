import importlib.util,sys,types,tempfile,pathlib,shutil,time,json,datetime
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time())
 def date(offset):return datetime.datetime.fromtimestamp(now-offset,datetime.timezone.utc).isoformat()
 sid='forum.results';other=next(k for k,v in m.EXT_FORUM_CONFIG.items() if v['kind']=='result' and k!=sid)
 def seed(i,source,when,first=None,bad=False,ref=True):
  pid=str(i);tid=str(i+1000);url='https://forum.arizona-rp.com/threads/'+tid+'/post-'+pid if not bad else 'https://forum.arizona-rp.com/threads/'+tid+'/'
  with m.db() as c:
   c.execute("INSERT INTO external_entries(provider,remote_id,title,url,first_seen,last_seen,baseline,published_label,flags) VALUES(?,?,?,?,?,?,?,?,?)",('forum_result',pid,'Аукцион',url,now if first is None else first,now,1,when,'Drake · Аукцион завершён'))
   if ref:c.execute("INSERT INTO external_refs VALUES(?,?,?,?)",(source,'forum_result',pid,now))
  return pid
 for i,source,when,first,bad,ref in [
   (101,sid,date(60),None,False,True),
   (102,sid,date(7200),None,False,True),
   (103,sid,'',now-2*86400,False,True), # aged unknown before new
   (104,other,date(5),None,False,True),
   (105,sid,date(1),None,True,True),
   (106,sid,date(1),None,False,False),
   (107,sid,date(1),None,False,True),
   (108,sid,date(1),None,False,True),
  ]:seed(i,source,when,first,bad,ref)
 with m.db() as c:
  c.execute("UPDATE external_sources SET enabled=0 WHERE id=?",(other,))
  # Current manual and completed not retried.
  for pid,state in [('107','manual'),('108','partial')]:
   c.execute("INSERT INTO auction_checks(post_id,thread_id,source_id,revision,state,due,updated) VALUES(?,?,?,?,?,?,?)",(pid,str(int(pid)+1000),sid,1,state,now,now))
  c.execute("INSERT INTO external_refs VALUES(?,?,?,?)",(other,'forum_result','101',now)) # duplicate path
 def count():
  with m.db() as c:return c.execute("SELECT count(*) FROM auction_checks").fetchone()[0]
 assert m.forum_queue_dashboard(now=now)['auction_backfill_eligible']==3
 calls=[]
 def req(uri,key):
  pid=uri.rsplit('/',1)[1];calls.append(pid);return 200,{},json.dumps(dict(status='success',data=dict(id=int(pid),thread=dict(id=int(pid)+1000,is_closed=True),url='https://forum.arizona-rp.com/posts/'+pid+'/',create_date=now,text_content='Аукцион завершен. Победитель: Fixture_Player Ставка: 100$'))).encode()
 m.external_forum_request=req
 real=m.time.time;tick=now
 try:
  m.time.time=lambda:tick
  assert not m.external_auction_tick(tick) and count()==2 # fallback never seeds
  assert m.external_auction_primary_tick(tick) and count()==3 and calls==['103']
  assert not m.external_auction_primary_tick(tick+1) and len(calls)==1 and count()==4 # one locally queued, no API bypass
  tick+=15;assert m.external_auction_primary_tick(tick) and calls==['103','101']
  # existing due work has precedence; duplicate source refs still one record.
  tick+=15;assert m.external_auction_primary_tick(tick) and calls==['103','101','102']
  tick+=15;assert not m.external_auction_primary_tick(tick) and count()==5
  with m.db() as c:
   assert c.execute("SELECT count(*) FROM forum_calls").fetchone()[0]==3
   assert c.execute("SELECT count(*) FROM auction_checks WHERE post_id IN ('104','105','106')").fetchone()[0]==0
   assert c.execute("SELECT count(*) FROM auction_checks WHERE post_id='101'").fetchone()[0]==1
   assert c.execute("SELECT state FROM auction_checks WHERE post_id='107'").fetchone()[0]=='manual'
   c.execute("UPDATE external_entries SET revision=2 WHERE remote_id='101'")
  assert m.external_auction_primary_tick(tick) and calls[-1]=='101'
  tick+=15;seed(109,sid,date(1))
  m.external_forum_request=lambda *a:(429,{'Retry-After':'60'},b'')
  assert m.external_auction_primary_tick(tick)
  assert not m.external_auction_primary_tick(tick+15)
  with m.db() as c:
   assert c.execute("SELECT cooldown FROM forum_budget").fetchone()[0]==tick+60
   assert c.execute("SELECT count(*) FROM forum_calls").fetchone()[0]==5
  m.external_forum_enable(False);tick+=60;assert not m.external_auction_primary_tick(tick)
 finally:m.time.time=real
 print('PASS empty fallback no catchup, primary one existing result, age/fresh order, paused/invalid/unreferenced excluded, exact dedup/current manual, changed revision, 15s reservation/429/disable')
