import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True;m.heavy_ok=lambda:True
 for fname in ('forum-api.key','youtube-api.key'):
  key=m.DATA/fname;key.write_text('a'*32);key.chmod(0o600)
 m.external_forum_enable(True);m.external_yt_enable(True);now=int(time.time())
 def date(offset):return datetime.datetime.fromtimestamp(now+offset,datetime.timezone.utc).isoformat()
 channel=next(iter(m.EXT_YT_CHANNELS));sid='youtube.'+channel
 ids=[f'Video{k:06}' for k in range(1,8)]
 entries=[(v,'Arizona RP тест' if i!=4 else 'неопределённая тема','https://www.youtube.com/watch?v='+v,date(-100*86400 if i==3 else -i*60),'fixture') for i,v in enumerate(ids)]
 links={ids[0]:{('111',None),('111','99999')},ids[1]:{('222',None)},ids[2]:{('333',None)},ids[3]:{('444',None)},ids[4]:{('555',None)},ids[5]:{(None,'666')},ids[6]:{('777',None)}}
 m.external_yt_save(sid,entries,ids,now,links)
 calls=[];responses=[(200,{},json.dumps({'status':'success','data':{'id':3767}}).encode()),(429,{'Retry-After':'600'},b''),(403,{},b'')]
 def request(url,key):
  calls.append(url);return responses.pop(0)
 m.external_forum_request=request
 def stats(t=now):
  with m.db() as c:m.external_yt_attach(c);return m.forum_citation_audit_counts(c,t)
 assert stats()['eligible_threads']==4 and stats()['due_threads']==4,stats()
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=1,status='pending',next_due=?,last_success=0 WHERE id LIKE 'forum.%'",(now,))
 assert m.forum_citation_category_tick(now)==False and not calls
 with m.db() as c:c.execute("UPDATE external_sources SET last_success=?,status='OK' WHERE id LIKE 'forum.%'",(now,))
 assert m.forum_citation_category_tick(now)
 assert calls==[m.EXT_FORUM_BASE+'forum/thread/111/category']
 assert stats()['states']=={'mapped_auction':1} and stats()['calls_24h']==1
 # Exact category only; no automatic topic ingestion, post read, title or body storage.
 with m.db() as c:
  assert not c.execute("SELECT 1 FROM editorial_events").fetchone()
  assert c.execute("SELECT state,node_id,server,kind FROM forum_citation_audit WHERE thread_id='111'").fetchone()==('mapped_auction',3767,'Drake','auction')
 items=m.editorial_youtube_citation_desk(now=now)['items']
 assert all(x['category_audit']['kind']=='auction' for x in items if x['thread_id']=='111')
 assert m.forum_citation_category_tick(now+1799)==False and len(calls)==1
 assert m.forum_citation_category_tick(now+1800) and calls[-1].endswith('/222/category')
 with m.db() as c:assert c.execute("SELECT cooldown FROM forum_budget").fetchone()[0]==now+2400
 assert m.forum_citation_category_tick(now+2000)==False
 # Same topic not repeated immediately; 403 pauses only the optional audit.
 assert m.forum_citation_category_tick(now+3600) and calls[-1].endswith('/222/category')
 assert stats(now+3600)['states']['access_denied']==1
 with m.db() as c:
  assert c.execute("SELECT count(*) FROM external_sources WHERE id LIKE 'forum.%' AND enabled=1").fetchone()[0]>0
  assert c.execute("SELECT cooldown FROM forum_citation_policy").fetchone()[0]>=now+3600+7*86400
 assert not m.forum_citation_category_tick(now+5400) and len(calls)==3
 # Persistent daily cap, even with no global pacing delay and new candidates.
 with m.db() as c:
  c.execute("UPDATE forum_citation_policy SET cooldown=0")
  c.executemany("INSERT INTO forum_citation_calls(ts) VALUES(?)",[(now-10000+i,) for i in range(5)])
 assert stats(now+5400)['calls_24h']==8 and not m.forum_citation_category_tick(now+5400)
 # Worker uses only spare slot after primary external work, no extra calls.
 log=[]
 m.external_forum_scope_tick=lambda t:False;m.external_tick=lambda flag:log.append('normal') or True
 m.forum_citation_category_tick=lambda t:log.append('optional') or True
 assert m.external_worker_slot(6,now+6000) and log==['normal']
 m.external_tick=lambda flag:log.append('normal') or False;m.resource_snapshot=lambda *a,**k:{'state':'normal'}
 assert m.external_worker_slot(6,now+6000) and log[-2:]==['normal','optional']
 print('PASS category-only audit: exact recent public game threads, dedup and first-pass gate, no import, global pacing/429, optional 403 cooldown, daily cap, spare slot')
