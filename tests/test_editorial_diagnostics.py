"""T1 read-only diagnostic endpoint and actual listing mutation replay."""
import base64, datetime, importlib.util, json, pathlib, shutil, sys, tempfile, threading, time, types, urllib.request, urllib.error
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
 title='FIXTURE_NOT_EXPORTED'
 def raw(t,delta,closed=False):
  return json.dumps({'status':'success','data':[{'thread_id':t,'thread_title':title,'is_closed':closed,'last_message_date':now+delta,'prefix':''}]})
 def save(t,delta,closed=False):
  entries=m.external_forum_list(raw(t,delta,closed),server='Drake')
  assert m.external_save('forum.3630',entries,{},now)
 save(111,-300)
 with m.db() as c:
  c.execute("UPDATE forum_details SET phase='done',original_id='10',post_id='11',reply_url=?,status='Открыта',reply_label='Решение не распознано · читать оригинал' WHERE thread_id='111'",(root+'111/post-11',))
 save(111,-100)
 # Confirm D1: last_message_date-only change increments revision and clears detail.
 with m.db() as c:
  assert c.execute("SELECT revision FROM external_entries WHERE remote_id='111'").fetchone()==(2,)
  assert c.execute("SELECT revision,phase,reply_url FROM forum_details WHERE thread_id='111'").fetchone()==(2,'thread','')
 save(111,-100) # no revision
 save(112,-2*86400,True);save(113,-500,True);save(114,-8*86400,True)
 save(115,-50,True);save(115,-50,False)
 recognized='В тексте: жалоба принята · требует проверки полномочий автора'
 with m.db() as c:
  for tid,dt,label in (('112','',recognized),('113',stamp(-10),recognized),('114',stamp(-8*86400),recognized)):
   c.execute("UPDATE forum_details SET phase='done',original_id='10',post_id='11',reply_url=?,status='Закрыта',reply_label=?,reply_date=? WHERE thread_id=?",(root+tid+'/post-11',label,dt,tid))
  c.execute("UPDATE forum_details SET due=? WHERE thread_id='111'",(now-8*3600,))
  c.execute("UPDATE forum_details SET revision=1 WHERE thread_id='115'")
 m.editorial_reconcile(now)
 with m.db() as c:
  c.execute('BEGIN');snapshot_before=list(c.iterdump());r=m.editorial_diagnostics(c,now);snapshot_after=list(c.iterdump())
  assert snapshot_before==snapshot_after
 assert r['revision_changes_since_instrumentation']=={'forum_activity_only':1,'forum_content_or_state':1,'forum_new':5,'forum_scope_only':0},r
 assert r['revision_alignment']=={'current':4,'revision_mismatch':1},r
 assert r['queue']['thread_waited_7h']==1 and r['next_selection_band']=='thread_waited_7h',r
 assert r['finished_current_enabled']==3 and r['reply_first_blocker']=={'date_missing_or_invalid':1,'recognized_text_signal_not_authority_proof':1,'outside_window':1},r
 assert title not in json.dumps(r) and root not in json.dumps(r) and not r['publication_ready']
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
 url=f'http://127.0.0.1:{server.server_port}/healthz/editorial-diagnostics'
 def get(headers,expected):
  try:
   with urllib.request.urlopen(urllib.request.Request(url,headers=headers)) as res:
    assert res.status==expected;return json.load(res)
  except urllib.error.HTTPError as exc:
   assert exc.code==expected
 try:
  assert get({'Host':'127.0.0.1:8788'},200)['method']=='opus_t1_v1'
  get({'Host':'127.0.0.1:8788','X-Forwarded-For':'127.0.0.1'},403);get({},403)
  m.capacity=lambda:False;get({'Host':'127.0.0.1:8788'},503)
 finally:server.shutdown();server.server_close();thread.join()
 print('T1 PASS: D1 replay, queue, reply reasons, read-only snapshot, endpoint access/resource guards; $0')
