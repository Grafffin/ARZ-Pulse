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
 auction='forum.3767';complaint=next(k for k,v in m.EXT_FORUM_CONFIG.items() if v['kind']=='complaint' and v['server']=='Drake')
 def seed(i,sid,stamp,due):
  provider=m.EXTERNAL_SPECS[sid][0]
  with m.db() as c:
   c.execute("INSERT INTO external_entries(provider,remote_id,title,url,first_seen,last_seen,baseline,published_label,flags) VALUES(?,?,?,?,?,?,?,?,?)",(provider,str(i),'Фиктивная тема','https://forum.arizona-rp.com/threads/'+str(i)+'/',now,now,1,stamp,'Drake'))
   c.execute("INSERT INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated) VALUES(?,?,?,?,?,'thread',?,?)",(str(i),sid,provider,1,'Фиктивная тема',due,now))
 for i,sid,stamp,due in [(101,complaint,date(1),now),(102,auction,date(1),now),(103,auction,date(10*86400),now-100),(104,complaint,'',now-200),(105,complaint,date(1),now-5*900),(106,auction,date(-1800),now-100),(107,complaint,date(1),now+1),(108,complaint,date(1),now),(109,complaint,date(1),now)]:
  seed(i,sid,stamp,due)
 with m.db() as c:
  c.execute("UPDATE forum_details SET phase='posts',pages=1,original_id='1' WHERE thread_id='108'")
  c.execute("UPDATE forum_details SET phase='post',post_id='1090',original_id='1' WHERE thread_id='109'")
  assert m.forum_detail_select(c,now)[0]=='109'
  c.execute("UPDATE forum_details SET phase='done' WHERE thread_id='109'")
  assert m.forum_detail_select(c,now)[0]=='108'
  c.execute("UPDATE forum_details SET phase='done' WHERE thread_id='108'")
  # The current weighted policy reserves oldest service on its explicit lane;
  # fresh service uses fresh source dates + auction bonus, not wait time.
  assert m.forum_detail_select_policy(c,now)[1:]==('fresh','fresh')
  assert m.forum_detail_select(c,now)[0]=='102'
  c.execute("UPDATE forum_details SET phase='done' WHERE thread_id='102'")
  assert m.forum_detail_select(c,now)[0]=='105'
  c.execute("UPDATE forum_details SET phase='done' WHERE thread_id='105'")
  assert m.forum_detail_select(c,now)[0]=='101'
  c.execute("UPDATE forum_details SET due=? WHERE thread_id='104'",(now-8*3600,))
  c.execute("INSERT OR REPLACE INTO counters VALUES('forum_fair_start_seq',3)")
  assert m.forum_detail_select_policy(c,now)[1:]==('oldest','oldest')
  assert m.forum_detail_select(c,now)[0]=='104' # oldest lane reserves FIFO service
  assert m.forum_detail_priority('',complaint,now-8*3600,now)>m.forum_detail_priority(date(10),auction,now-7*3600,now)
  assert m.forum_detail_priority('',complaint,now-7*3600,now)>m.forum_detail_priority(date(10),auction,now-6*3600,now)

  agg=m.forum_detail_triage(c,now)
  assert agg['due_thread_count']==4 and agg['source_date_bands']=={'day':1,'three_days':0,'week':0,'older':1,'unknown':2} and agg['waiting_7h_or_more']==1,agg
  c.execute("UPDATE external_sources SET enabled=0 WHERE id=?",(complaint,))
  assert m.forum_detail_select(c,now)[0]=='103' # pause respected; old dated vs future tie FIFO
  c.execute("UPDATE external_sources SET enabled=1 WHERE id=?",(complaint,))
  c.execute("UPDATE external_entries SET revision=2 WHERE remote_id='104'")
  assert m.forum_detail_select(c,now)[0]!='104' # stale excluded even on oldest lane
  c.execute("UPDATE counters SET value=0 WHERE name='forum_fair_start_seq'")
  assert m.forum_detail_select(c,now)[0]=='101' # resumed fresh lane
 # Mock requests, prove unchanged real reservation + provider 429.
 calls=[]
 def req(uri,key):calls.append(uri);return 429,{'Retry-After':'120'},b''
 m.external_forum_request=req
 real=m.time.time
 try:
  m.time.time=lambda:now
  assert m.external_forum_detail_tick(now) and len(calls)==1 and calls[0].endswith('/forum/thread/101')
  assert not m.external_forum_detail_tick(now+1)
  assert not m.external_forum_detail_tick(now+119)
  with m.db() as c:
   assert c.execute("SELECT cooldown FROM forum_budget").fetchone()[0]==now+120
   assert c.execute("SELECT count(*) FROM forum_calls").fetchone()[0]==1
 finally:m.time.time=real
 # Lab identical 12 request slots, all 3-stage, FIFO vs freshness.
 # Near-source date jobs represent useful recent evidence, not proof.
 def lab(rank):
  jobs=[[str(i),date(10*86400) if i<12 else date(60),complaint if i%2 else auction,now-300+i, 'thread'] for i in range(24)]
  for t in range(12):
   active=[j for j in jobs if j[4]!='done']
   job=min(active,key=lambda j:({'post':0,'posts':1,'thread':2}[j[4]],-m.forum_detail_priority(j[1],j[2],j[3],now+t*15) if rank and j[4]=='thread' else 0,j[3],j[0]))
   job[4]={'thread':'posts','posts':'post','post':'done'}[job[4]]
   # Ready immediately for next normal slot.
  return sum(j[4]=='done' for j in jobs),sum(j[4]=='done' and int(j[0])>=12 for j in jobs)
 old,new=lab(False),lab(True)
 assert old==(4,0) and new==(4,4),(old,new)
 print('PASS finish-first, actual source dates, aging/complaint fairness, future/unknown, pause+stale+429, same reservations; synthetic 12 slots recent completions 0→4 (total 4→4)')
