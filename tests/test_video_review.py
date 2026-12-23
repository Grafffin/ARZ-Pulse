import base64,importlib.util,sys,threading,urllib.request,urllib.error,urllib.parse,shutil,json,tempfile,pathlib,types
from panel_ui import video_table
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py')
 (d/'panel.password').write_text('fixture-password');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace()
 sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 ident='a'*32;fake='b'*32
 r=(ident,'Новый <script> аукцион 100%', 'https://rutube.ru/video/'+ident+'/', '2026-12-23T12:00:00Z','Аризона')
 mod.external_save('rutube.21714835',[r],{},100)
 mod.external_save('official.patchnotes',[('123456','patch','https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456-patch')],{},100)
 assert mod.video_rows({'q':['АУКЦИОН']})[1]==1
 assert mod.video_rows({'q':['%']})[1]==1
 assert mod.video_rows({'q':['_']})[1]==0
 assert mod.video_rows({'state':['reviewed']})[1]==0
 server=mod.ThreadingHTTPServer(('127.0.0.1',0),mod.Panel)
 th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port)
 auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 def get(path='/\x3fpage=video',headers=auth):return urllib.request.urlopen(urllib.request.Request(base+path,headers=headers)).read().decode()
 def post(path,fields):
  return urllib.request.urlopen(urllib.request.Request(base+path,headers=auth,data=urllib.parse.urlencode(fields).encode())).read().decode()
 def rejected(fn,code=400):
  try:fn();assert False
  except urllib.error.HTTPError as e:assert e.code==code
 f=dict(csrf=mod.CSRF,provider='rutube',id=ident,revision=1,state='reviewed',note='<img src=x onerror=alert(1)>')
 manifest=dict(version='0.1',rights='owner',input_sha256='c'*64,duration=30,candidates=[dict(id=1,start=3,end=20,topics=['аукцион'],low_confidence=False,context='PRIVATE_TRANSCRIPT')],path='PRIVATE_PATH')
 try:
  rejected(lambda:get(headers={}),401)
  body=get();assert 'Видеоразведка' in body and '&lt;script&gt;' in body and '<script>' not in body and 'patch' not in body
  rejected(lambda:post('/video-review',dict(f,csrf='bad')))
  rejected(lambda:post('/video-review',dict(f,id=fake)))
  rejected(lambda:post('/video-review',dict(f,state='arbitrary')))
  body=post('/video-review',f);assert 'Проверено редактором' in body and '&lt;img' in body and '<img src=x' not in body
  assert mod.video_rows({'state':['reviewed']})[1]==1
  body=post('/video-import',dict(f,confirmed='1',manifest=json.dumps(manifest)))
  assert '00:03–00:20' in body and 'PRIVATE_TRANSCRIPT' not in body and 'PRIVATE_PATH' not in body
  with mod.db() as c:
   stored=c.execute('SELECT manifest FROM video_review').fetchone()[0];assert 'PRIVATE_TRANSCRIPT' not in stored and 'PRIVATE_PATH' not in stored
  rejected(lambda:post('/video-import',dict(f,manifest=json.dumps(manifest))))
  rejected(lambda:post('/video-import',dict(f,confirmed='1',manifest=json.dumps(dict(manifest,rights='unknown')))))
  rejected(lambda:post('/video-import',dict(f,confirmed='1',manifest=json.dumps(dict(manifest,candidates=[dict(id=1,start=-1,end=20,topics=['x'],low_confidence=False)])))))
  # New metadata revision must reset review and hide stale result.
  mod.external_save('rutube.21714835',[(ident,'Исправленный заголовок',*r[2:])],{},200)
  body=get();assert 'Метаданные изменились' in body and '00:03–00:20' not in body
  rejected(lambda:post('/video-review',f))
  new=dict(f,revision=2,state='review')
  post('/video-import',dict(new,confirmed='1',manifest=json.dumps(manifest)))
  post('/video-review',dict(new,clear='1'))
  assert '00:03–00:20' not in get()
  print('PASS authenticated video page, casefold and literal search, CSRF, unknown/stale IDs, escaped HTML, valid and rejected manifest, minimal storage, revision reset, clear')
 finally:server.shutdown();server.server_close();th.join()
