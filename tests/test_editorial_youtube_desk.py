import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,base64,threading,urllib.request,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True;m.heavy_ok=lambda:True
 for fname in ('forum-api.key','youtube-api.key'):
  key=m.DATA/fname;key.write_text('a'*32);key.chmod(0o600)
 m.external_forum_enable(True);m.external_yt_enable(True);now=int(time.time())
 root='https://forum.arizona-rp.com/';date=datetime.datetime.fromtimestamp(now-20,datetime.timezone.utc).isoformat()
 def ent(t):return (t,'Фиктивная тема '+t,root+'threads/'+t+'/',date,'Drake · Аукционная тема · Открыта')
 m.external_save('forum.3767',[ent(str(t)) for t in (111,222,333,444,555,666,777,888,999)],{},now)
 m.external_save('forum.results',[('700','Фиктивный итог',root+'threads/222/post-700',date,'Drake · Аукцион завершён')],{},now)
 m.editorial_reconcile(now)
 # Known reply (not merely a post ID guessed by video).
 with m.db() as c:
  c.execute("""INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,post_id,original_id,reply_url,reply_date) VALUES('333','forum.3767','forum_thread',1,'Фиктивная тема 333','done',0,0,'800','801',?,?)""",(root+'threads/333/post-800',date))
  m.editorial_mark_post(c,'forum_thread','333',now)
 m.editorial_reconcile(now)
 channel=next(iter(m.EXT_YT_CHANNELS));sid='youtube.'+channel
 ids=[f'Video{k:06}' for k in range(1,10)]
 entries=[(v,'Arizona RP тест' if i!=6 else 'Roblox survival', 'https://www.youtube.com/watch?v='+v,date,'fixture') for i,v in enumerate(ids)]
 links={ids[0]:{('111',None),('111','99999')},ids[1]:{(None,'700')},ids[2]:{(None,'800')},ids[3]:{(None,'999')},ids[4]:{('444',None)},ids[5]:{('555',None)},ids[6]:{('666',None)},ids[7]:{('777',None)},ids[8]:{('888',None)}}
 m.external_yt_save(sid,entries,ids,now,links)
 with m.db() as c:
  c.execute("UPDATE editorial_events SET verification='conflict' WHERE event_id='forum:444'")
  c.execute("UPDATE editorial_events SET verification='unavailable' WHERE event_id='forum:555'")
  c.execute("INSERT INTO editorial_dirty VALUES('forum:777',?)",(now,))
 m.editorial_change('forum:888',1,'dismissed','')
 def found(**q):return {row[0] for row in m.editorial_rows({'focus':['yt_refs'],**{k:[str(v)] for k,v in q.items()}})[0]}
 expected={'forum:111','forum:222','forum:333'}
 assert found()==expected,found()
 assert m.editorial_desk_counts(now)['yt_refs']==3
 assert found(q='222')=={'forum:222'} and not found(q='999')
 assert found(fresh='day')==expected
 # All selected records really appear through the canonical current brief.
 for eid in expected:
  with m.db() as c:rev=c.execute('SELECT revision FROM editorial_events WHERE event_id=?',(eid,)).fetchone()[0]
  assert m.editorial_context_video(eid,rev,now)['exact_references'],eid
 # Stale evidence, disabled sources and stale description observations disappear.
 with m.db() as c:
  c.execute("UPDATE external_entries SET revision=revision+1 WHERE provider='forum_result' AND remote_id='700'")
 assert found()=={'forum:111','forum:333'}
 with m.external_yt_db() as c:
  c.execute("UPDATE youtube_description_check SET checked=checked-1 WHERE video_id=?",(ids[0],))
 assert found()=={'forum:333'}
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id=?",(sid,))
 assert not found() and m.editorial_desk_counts(now)['yt_refs']==0
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id=?",(sid,))
 assert found()=={'forum:333'}
 # Read-only real HTTP entry point, including anonymous aggregate health.
 s=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=s.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(s.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 def get(path,headers=auth):return urllib.request.urlopen(urllib.request.Request(base+path,headers=headers)).read().decode()
 try:
  body=get('/?page=editorial&focus=yt_refs')
  assert 'Есть точная ссылка из YouTube' in body and 'Фиктивная тема 333' in body and 'Фиктивная тема 111' not in body
  assert 'не подтверждают рассказ' in body
  assert json.loads(get('/healthz',{'Host':'127.0.0.1:8788'}))['youtube_editorial_linked_events']==1
 finally:s.shutdown();s.server_close();th.join()
 print('PASS exact citation desk: direct thread, known result/reply, duplicate collapse, no guessed post, wrong game, stale/dirty/dismissed/conflict/unavailable/disabled exclusions, HTTP + anonymous aggregate')
