import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse,json,re
if not pathlib.Path('upload_review.py').exists():sys.path.insert(0,str(pathlib.Path('research/video-pilot').resolve()))
from upload_review import upload
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 now=int(time.time());vid='a'*32
 m.external_save('rutube.51080761',[(vid,'Тест','https://rutube.ru/video/'+vid+'/','2026-12-23','Аризона')],{},now)
 m.video_change('rutube',vid,1,'await_media','сохранить заметку')
 manifest=dict(version='0.1',rights='owner',input_sha256='a'*64,duration=15,candidates=[dict(id=1,start=0,end=10,topics=['аукцион'],low_confidence=False,transcript='SECRET BODY')])
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  form=urllib.parse.urlencode(dict(csrf=m.CSRF,action='issue')).encode()
  resp=urllib.request.urlopen(urllib.request.Request(base+'/video-worker-token',headers=auth,data=form))
  body=resp.read().decode();token=re.search(r'[a-f0-9]{16}\.[A-Za-z0-9_-]{43}',body).group()
  assert resp.headers['Cache-Control']=='no-store'
  assert token not in repr(m.video_worker_list())
  with m.db() as c:
   assert not m.video_worker_valid(c,token,now+8*86400)
   assert not m.video_worker_valid(c,token[:-1]+('a' if token[-1]!='a' else 'b'),now)
  assert upload(base,token,'rutube',vid,1,manifest)=='imported'
  assert upload(base,token,'rutube',vid,1,manifest)=='already_imported'
  with m.db() as c:
   r=c.execute('SELECT state,note,manifest FROM video_review').fetchone();assert r[:2]==('review','сохранить заметку') and 'SECRET BODY' not in r[2]
  try:upload(base,token,'rutube',vid,2,manifest);assert False
  except RuntimeError as e:assert str(e)=='HTTP 409'
  try:upload(base,token,'rutube',vid,1,dict(manifest,rights='unknown'));assert False
  except RuntimeError as e:assert str(e)=='HTTP 400'
  try:urllib.request.urlopen(urllib.request.Request(base+'/?page=video',headers={'Authorization':'Bearer '+token}));assert False
  except urllib.error.HTTPError as e:assert e.code==401
  # Separate YouTube cache, same current revision and TTL guard.
  yid='Abcdef12345';channel=next(iter(m.EXT_YT_CHANNELS));sid='youtube.'+channel
  ykey=m.DATA/'youtube-api.key';ykey.write_text('a'*32);ykey.chmod(0o600);m.external_yt_enable(True)
  assert m.external_yt_save(sid,[(yid,'Видео','https://www.youtube.com/watch?v='+yid,'2026-12-23T12:00:00Z','Аризона')],[yid],now)
  assert upload(base,token,'youtube',yid,1,manifest)=='imported'
  with m.external_yt_db() as y:assert y.execute("SELECT state FROM video_review WHERE remote_id=?",(yid,)).fetchone()==('review',)
  with m.db() as c:assert not c.execute("SELECT 1 FROM video_review WHERE remote_id=?",(yid,)).fetchone()
  # A human-approved review cannot be replaced by a worker.
  m.video_change('rutube',vid,1,'reviewed','проверено')
  other=dict(manifest,input_sha256='b'*64)
  try:upload(base,token,'rutube',vid,1,other);assert False
  except RuntimeError as e:assert str(e)=='HTTP 409'
  # Optional prior owner-provided ASR output: local isolated fixture only, no production video identity guessed.
  import os
  if os.environ.get('REAL_MANIFEST_PATH'):
   real=json.loads(pathlib.Path(os.environ['REAL_MANIFEST_PATH']).read_text());realid='b'*32
   m.external_save('rutube.51080761',[(realid,'Разрешённый локальный тест','https://rutube.ru/video/'+realid+'/','2026-12-23','Аризона')],{},now)
   assert upload(base,token,'rutube',realid,1,real)=='imported'
   with m.db() as c:
    stored=json.loads(c.execute("SELECT manifest FROM video_review WHERE remote_id=?",(realid,)).fetchone()[0]);assert len(stored['candidates'])==len(real['candidates'])
   print('REAL OWNER MANIFEST IMPORTED',len(stored['candidates']),'segments',stored['duration'],'seconds')
  # Bounded hourly usage, including authenticated stale revision attempts.
  with m.db() as c:
   n=c.execute('SELECT count(*) FROM video_worker_calls WHERE token_id=?',(token.split('.')[0],)).fetchone()[0]
   c.executemany('INSERT INTO video_worker_calls VALUES(?,?)',[(token.split('.')[0],now)]*(60-n))
  try:upload(base,token,'youtube',yid,1,manifest);assert False
  except RuntimeError as e:assert str(e)=='HTTP 429'
  form=urllib.parse.urlencode(dict(csrf=m.CSRF,action='revoke',id=token.split('.')[0])).encode()
  urllib.request.urlopen(urllib.request.Request(base+'/video-worker-token',headers=auth,data=form)).close()
  try:upload(base,token,'rutube',vid,1,manifest);assert False
  except RuntimeError as e:assert str(e)=='HTTP 401'
 finally:server.shutdown();server.server_close();th.join()
 print('PASS scoped key issue/revoke, no-store, rights, idempotency, stale revision, note preservation, body minimization and denied read access')
