import importlib.util,sys,types,tempfile,pathlib,shutil,time,json,threading,urllib.request
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 real=time.time;now=int(real());sid='forum.1217';url=m.EXTERNAL_SPECS[sid][2]
 def raw(n,invalid=False):
  return json.dumps({'status':'success','data':[dict(thread_id=i+10000,thread_title='Жалоба '+str(i),prefix='',is_closed=False,last_message_date=None,pinned=i<10,author='PRIVATE-FIXTURE-AUTHOR') if not invalid or i<n-1 else {} for i in range(n)]}).encode()
 for n in (50,51,60,100):
  issues={};shape={};out=m.external_forum_list(raw(n),False,'Fixture',issues,shape)
  assert len(out)==n and shape['rows_bucket']==n and issues['forum_date_missing']==n
 for n in (51,100):
  for parser in (m.external_forum_results,m.external_forum_start):
   try:parser(raw(n),'Fixture');assert False
   except ValueError as ex:assert str(ex)=='forum_response_count'
 m.time.time=lambda:now
 m.external_forum_request=lambda *a:(200,{},raw(60))
 assert m.external_forum_tick(sid,url,now)
 with m.db() as c:
  assert c.execute("SELECT count(*) FROM external_entries WHERE provider='forum_thread'").fetchone()[0]==60
  assert c.execute("SELECT rows_bucket,state,max_valid_rows FROM forum_listing_sizes WHERE source_id=?",(sid,)).fetchone()==(60,'ok',60)
  assert c.execute("SELECT count FROM forum_error_counts WHERE stage='listing' AND reason='forum_date_missing'").fetchone()==(60,)
  assert c.execute("SELECT last_success FROM external_sources WHERE id=?",(sid,)).fetchone()==(now,)
  assert 'PRIVATE-FIXTURE-AUTHOR' not in repr(c.execute("SELECT * FROM external_entries").fetchall())
 # More than bounded maximum is rejected; do not silently truncate or mutate previous coverage.
 for i,(payload,expected) in enumerate(((raw(125),'oversize'),(raw(70,True),'schema_error')),1):
  t=now+i*400;m.time.time=lambda:t;m.external_forum_request=lambda *a:(200,{},payload)
  assert m.external_forum_tick(sid,url,t)
  with m.db() as c:
   assert c.execute("SELECT count(*) FROM external_entries WHERE provider='forum_thread'").fetchone()[0]==60
   assert c.execute("SELECT last_success FROM external_sources WHERE id=?",(sid,)).fetchone()==(now,)
   assert c.execute("SELECT rows_bucket,state,max_valid_rows FROM forum_listing_sizes WHERE source_id=?",(sid,)).fetchone()==(101 if i==1 else 70,expected,60)
   assert c.execute("SELECT cooldown FROM forum_budget").fetchone()[0]>=t+300
 m.time.time=real
 s=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=s.serve_forever,daemon=True);th.start()
 try:
  with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:'+str(s.server_port)+'/healthz',headers={'Host':'127.0.0.1:8788'})) as resp:j=json.loads(resp.read())
  assert j['forum_listing_sizes']['max_valid_rows']==60 and j['forum_listing_sizes']['wide_sources'][0]['state']=='schema_error'
  assert 'PRIVATE-FIXTURE-AUTHOR' not in json.dumps(j)
 finally:s.shutdown();s.server_close();th.join()
 print('PASS category listing 51-100 rows validated, all retained; 50-search cap, >100/malformed rejected atomically, raw count buckets only, date errors retained')
