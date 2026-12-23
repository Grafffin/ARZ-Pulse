import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 def get(**q):return m.external_panel_rows({k:[str(v)] for k,v in q.items()})
 assert get(platform='vk')[2]==39 and get(platform='youtube')[2]==len(m.EXT_YT_CHANNELS)
 assert len(get()[0])==40 and get()[2]==len(m.EXTERNAL_SPECS)
 rows,_,total,page,*_=get(platform='forum',p=999)
 assert 0<len(rows)<=40 and page==(total+39)//40 and all(x[0].startswith('forum.') for x in rows)
 assert get(platform='vk',state='enabled')[2]==0 and get(platform='vk',state='paused')[2]==39
 assert get(q='ДРЕЙК')[2]==0 # catalog uses English server name
 assert get(q='dRaKe',platform='forum')[2]>0
 assert get(q="' OR 1=1;--")[2]==0
 m.external_save('official.patchnotes',[('123456','Тестовый 100% <script>','https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456-test')],{},int(time.time()))
 assert get(view='publications',platform='official',q='%')[2]==1
 assert get(view='publications',platform='vk')[2]==0
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=0,status='HTTP 403' WHERE id='official.patchnotes'")
 assert get(state='error',platform='official')[2]==1
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port)
 auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  r=urllib.request.urlopen(urllib.request.Request(base+'/?page=external&view=publications&platform=official',headers=auth));body=r.read().decode()
  assert r.status==200 and '100% &lt;script&gt;' in body and '<script>' not in body
  r=urllib.request.urlopen(urllib.request.Request(base+'/?page=external&platform=vk',headers=auth));body=r.read().decode()
  assert r.status==200 and 'Найдено: 39' in body and 'name=id value="vk.' in body and 'name=id value="youtube.' not in body
  post=urllib.parse.urlencode(dict(csrf=m.CSRF,id='official.updates',enabled='0',platform='official',state='paused',view='sources',p=1,q='Новости')).encode()
  r=urllib.request.urlopen(urllib.request.Request(base+'/external-toggle',headers=auth,data=post));body=r.read().decode()
  assert 'platform=official' in r.url and 'state=paused' in r.url and 'paused' in body
  print('PASS 40/page, platform and state, literal query, escaped publication, filter preserved on POST')
 finally:server.shutdown();server.server_close();th.join()
