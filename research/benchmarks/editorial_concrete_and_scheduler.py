import os,tempfile,pathlib,shutil,sys,types,importlib.util,time,sqlite3,json,statistics,datetime
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 now=int(time.time());root='https://forum.arizona-rp.com/';date=datetime.datetime.fromtimestamp(now-20,datetime.timezone.utc).isoformat();sid='forum.3630'
 with m.db() as c:
  c.execute("UPDATE external_sources SET enabled=1 WHERE id=?",(sid,))
  entries=[];members=[];events=[];refs=[];details=[]
  for i in range(10000):
   tid=str(i+10000);eid='forum:'+tid;url=root+'threads/'+tid+'/';record=dict(provider='forum_thread',id=tid,revision=1,url=url);state='needs_review'
   if i<50:
    state='reply_available';pid=str(i+30000);reply=root+'threads/'+tid+'/post-'+pid;record['reply_url']=reply
    details.append((tid,sid,'forum_thread',1,'fixture','done',now,now,str(i+40000),pid,'Закрыта',date,reply,'В тексте: жалоба принята · требует проверки полномочий автора'))
   entries.append(('forum_thread',tid,'fixture',url,now,now,1,1,date,'Drake'))
   members.append(('forum_thread',tid,eid));events.append((eid,'complaint','fixture','Drake',state,1,now,now,'fixture',json.dumps([record])))
   refs.append((sid,'forum_thread',tid,now))
  c.executemany('INSERT INTO external_entries(provider,remote_id,title,url,first_seen,last_seen,revision,baseline,published_label,flags) VALUES(?,?,?,?,?,?,?,?,?,?)',entries)
  c.executemany('INSERT INTO editorial_members VALUES(?,?,?)',members)
  c.executemany('INSERT INTO editorial_events VALUES(?,?,?,?,?,?,?,?,?,?)',events)
  c.executemany('INSERT INTO external_refs VALUES(?,?,?,?)',refs)
  c.executemany('INSERT INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,status,reply_date,reply_url,reply_label) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',details)
 with m.db() as c:
  measure=[]
  for i in range(15):
   start=time.perf_counter();count=m.editorial_concrete_counts(c,now);measure.append((time.perf_counter()-start)*1000);assert count=={'complaint':50},count
 print('synthetic 10000 events/50 explicit replies:',round(statistics.median(measure),3),'ms median',round(max(measure),3),'ms max')
 start=time.perf_counter();rows,total,*_=m.editorial_rows({'focus':['concrete']});assert total==50;print('page SQL',round((time.perf_counter()-start)*1000,3),'ms',total)
 # Illustrative deterministic work durations; not measurements of VPS, not API calls.
 durations=[0.3,1.5,4,8,12,25]
 for cadence in (15,30):
  def count(new):
   t=n=0
   while True:
    work=durations[n%len(durations)]
    complete=t+work+(m.external_worker_sleep_seconds(cadence,work,True) if new else cadence)
    if complete>3600:return n
    t=complete;n+=1
  print('synthetic cadence',cadence,'work samples',durations,'old slots',count(False),'new slots',count(True),'no API calls simulated; provider guards unchanged')
