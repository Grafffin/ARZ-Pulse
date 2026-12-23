import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 url='https://www.tiktok.com/@scout2015/video/6718335390845095173'
 assert m.manual_video_add(url+'?_r=1','Игровой контекст <script>x</script>')
 assert not m.manual_video_add(url.replace('scout2015','wrong_handle'),'do not overwrite')
 assert len(m.manual_video_rows())==1 and m.manual_video_rows()[0][1]=='scout2015'
 for bad in ['https://vm.tiktok.com/foo','https://www.tiktok.com.evil.example/@scout2015/video/6718335390845095173','https://www.tiktok.com/@scout2015']:
  try:m.manual_video_add(bad,'');assert False
  except ValueError:pass
 assert m.video_rows({})[1]==0
 m.external_yt_request=lambda *args:(_ for _ in ()).throw(AssertionError('no external API'))
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 def post(path,fields,code):
  try:
   r=urllib.request.urlopen(urllib.request.Request(base+path,headers=auth,data=urllib.parse.urlencode(fields).encode()));assert r.status==code;return r
  except urllib.error.HTTPError as e:assert e.code==code
 try:
  r=urllib.request.urlopen(urllib.request.Request(base+'/?page=video',headers=auth));body=r.read().decode()
  assert 'Ручная очередь TikTok' in body and 'Игровой контекст &lt;script&gt;' in body and '<script>' not in body
  assert 'autoplay=0&amp;controls=1' in body and '<iframe' not in body
  post('/manual-video-change',dict(csrf='bad',id='6718335390845095173',state='review'),400)
  post('/manual-video-change',dict(csrf=m.CSRF,id='6718335390845095173',state='review',note='Посмотреть оригинал'),200)
  assert m.manual_video_rows()[0][3]=='review'
  post('/manual-video-add',dict(csrf=m.CSRF,url=url.replace('6718335390845095173','6718335390845095174'),note='Второй'),200)
  r=urllib.request.urlopen(urllib.request.Request(base+'/healthz',headers={'Host':'127.0.0.1:8788'}));j=json.loads(r.read())
  assert j['manual_video_links']=={'new':1,'review':1} and j['video_total']==0
  post('/manual-video-change',dict(csrf=m.CSRF,id='6718335390845095173',state='remove'),200)
  assert len(m.manual_video_rows())==1
 finally:server.shutdown();server.server_close();th.join()
print('PASS manual link intake bound, duplicate identity safe, no automatic network/iframe, authenticated CSRF and remove, separated video counters')
