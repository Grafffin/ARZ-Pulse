import importlib.util,sys,types,tempfile,pathlib,shutil,time,json,threading,urllib.request
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 real_time=time.time;now=int(real_time());sid='forum.3767';url=m.EXTERNAL_SPECS[sid][2]
 fixtures=[(b'not-json-secret','json_decode'),(json.dumps({'status':'not-success','message':'private-body-should-not-save'}).encode(),'forum_response_status'),(json.dumps({'status':'success','data':{}}).encode(),'forum_response_data'),(json.dumps({'status':'success','data':[{}]*101}).encode(),'forum_response_count'),(json.dumps({'status':'success','data':[{'thread_id':1,'thread_title':'Аукцион','is_closed':'true'}]}).encode(),'forum_closed_flag')]
 for i,(raw,code) in enumerate(fixtures):
  t=now+i*400; m.time.time=lambda:t; m.external_forum_request=lambda *a:(200,{},raw)
  assert m.external_forum_tick(sid,url,t)
  with m.db() as c:
   r=c.execute('SELECT status,enabled FROM external_sources WHERE id=?',(sid,)).fetchone();assert code in r[0] and r[1]==1
   assert c.execute('SELECT count FROM forum_error_counts WHERE stage=? AND reason=?',('listing',code)).fetchone()==(1,)
   assert c.execute('SELECT cooldown FROM forum_budget').fetchone()[0]<=t
   assert c.execute('SELECT count(*) FROM external_entries').fetchone()==(0,)
 m.time.time=real_time
 # Unknown error string, even a raw response or credential, never persisted.
 assert m.forum_error_reason(ValueError('secret-abc'))=='schema_unknown'
 assert m.forum_error_reason(TimeoutError('secret-abc'))=='timeout'
 with m.db() as c:
  m.forum_record_error(c,'listing','json_decode',now+5000)
  assert c.execute("SELECT count FROM forum_error_counts WHERE reason='json_decode'").fetchone()==(2,)
 s=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=s.serve_forever,daemon=True);th.start()
 try:
  r=urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:'+str(s.server_port)+'/healthz',headers={'Host':'127.0.0.1:8788'}))
  j=json.loads(r.read());assert len(j['forum_errors'])==5 and 'private-body' not in repr(j) and 'not-json-secret' not in repr(j)
 finally:s.shutdown();s.server_close();th.join()
 print('PASS bounded error codes and aggregate, no raw data/key, source-specific pause and no invalid entry persisted')
