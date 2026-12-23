import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time())
 def entry(t,title,server):return (t,title,'https://forum.arizona-rp.com/threads/'+t+'/','2026-12-23',server+' · Аукционная тема · Открыта')
 m.external_save('forum.3767',[entry('111','Первое <script>x</script>','Drake'),entry('222','Второе событие','Drake'),entry('333','Третье событие','Drake')],{},now)
 m.external_save('forum.start.1053',[entry('111','Та же тема',m.EXT_FORUM_CONFIG['forum.start.1053']['server'])],{},now)
 m.editorial_reconcile(now)
 m.editorial_relation_add('forum:111',1,'forum:222',1,'context',True)
 m.editorial_relation_add('forum:111',1,'forum:222',1,'discrepancy',True)
 packet=m.editorial_packet('forum:111',1,['forum:222@1'])
 assert packet['event_count']==2 and packet['unique_reference_count']==2
 assert len(packet['relationships'])==2 and all(r['other_event_id']=='forum:222' for r in packet['relationships'])
 assert packet['publication_ready'] is False and packet['independent_confirmation'] is False
 assert len(next(r for r in packet['references'] if r['url'].endswith('/111/'))['evidence'])==2
 assert packet['events'][0]['verification']=='conflict' and 'forum:333' not in repr(packet)
 for selected in ([],['forum:111@1'],['forum:222@1','forum:222@1'],['forum:222@0'],['forum:222@1']*5):
  try:m.editorial_packet('forum:111',1,selected);raise AssertionError(selected)
  except ValueError:pass
 for selected in (['forum:333@1'],['forum:222@2']):
  try:m.editorial_packet('forum:111',1,selected);raise AssertionError(selected)
  except RuntimeError:pass
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 path='/editorial-packet?'+urllib.parse.urlencode(dict(id='forum:111',revision=1,include='forum:222@1'))
 def request(path,headers,code):
  try:
   with urllib.request.urlopen(urllib.request.Request(base+path,headers=headers)) as r:
    assert r.status==code;return r.read().decode(),r.headers
  except urllib.error.HTTPError as e:assert e.code==code,(e.code,code);return '',e.headers
 try:
  request(path,{},401)
  html,head=request(path,auth,200);assert 'Пакет событий' in html and 'Проверка обязательна' in html and '<script>x</script>' not in html and '&lt;script&gt;' in html and head['Cache-Control']=='no-store'
  assert json.loads(request(path+'&format=json',auth,200)[0])['unique_reference_count']==2
  brief=request('/editorial-brief?id=forum%3A111&revision=1',auth,200)[0];assert brief.count('value="forum:222@1"')==1
  request(path+'&include=forum%3A222%401',auth,400)
  m.external_save('forum.3767',[entry('222','Изменённая тема','Drake')],{},now+1)
  request(path,auth,409)
  m.editorial_reconcile(now+1);request(path,auth,409)
 finally:server.shutdown();server.server_close();th.join()
 print('PASS explicit revision-bound 2-card packet, identical URL dedup with 2 origins, conflict retained, 401/400/409, escaping, read-only')
