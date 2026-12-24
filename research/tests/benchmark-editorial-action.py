import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,json,statistics
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);now=int(time.time())
 stamp=datetime.datetime.fromtimestamp(now-3600,datetime.timezone.utc).isoformat()
 with m.db() as c:
  c.execute("UPDATE external_sources SET enabled=1 WHERE id='forum.3630'")
  for i in range(6500):
   tid=str(100000+i);e='forum:'+tid;url='https://forum.arizona-rp.com/threads/'+tid+'/'
   state='conflict' if i<9 else 'reply_available' if i<30 else 'needs_review'
   c.execute("INSERT INTO external_entries(provider,remote_id,title,url,first_seen,last_seen,baseline,published_label,flags) VALUES('forum_thread',?,?,?,?,?,?,?,?)",(tid,'Fixture',url,now,now,1,stamp,'Drake · Закрыта'))
   c.execute("INSERT INTO external_refs VALUES('forum.3630','forum_thread',?,?)",(tid,now))
   c.execute("INSERT INTO editorial_members VALUES('forum_thread',?,?)",(tid,e))
   c.execute('INSERT INTO editorial_events VALUES(?,?,?,?,?,?,?,?,?,?)',(e,'complaint','Fixture','Drake',state,1,now,now,'fixture',json.dumps([dict(provider='forum_thread',id=tid,url=url,revision=1)])))
 old=[];new=[];queue=[]
 action=m.EDITORIAL_FOCUS.pop('action')
 for _ in range(8):
  t0=time.perf_counter();a=m.editorial_desk_counts(now);old.append((time.perf_counter()-t0)*1000)
  m.EDITORIAL_FOCUS['action']=action
  t0=time.perf_counter();b=m.editorial_desk_counts(now);new.append((time.perf_counter()-t0)*1000)
  t0=time.perf_counter();rows,n,*_=m.editorial_rows({'focus':['action']});queue.append((time.perf_counter()-t0)*1000)
  assert b.pop('action')==n==len(rows)==30 and a==b
  m.EDITORIAL_FOCUS.pop('action')
 print(json.dumps(dict(events=6500,actionable=30,old_desk_ms=round(statistics.median(old),2),new_desk_ms=round(statistics.median(new),2),action_query_ms=round(statistics.median(queue),2),parity=True)))
