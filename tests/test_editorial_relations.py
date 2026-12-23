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
 m.external_save('forum.3767',[entry('111','Первое событие','Drake'),entry('222','Второе событие','Drake')],{},now)
 other=next(k for k,v in m.EXT_FORUM_CONFIG.items() if v['server']!='Drake' and v['kind']=='auction')
 m.external_save(other,[entry('333','Другая локация',m.EXT_FORUM_CONFIG[other]['server'])],{},now)
 m.editorial_reconcile(now)
 def reject(*args):
  try:m.editorial_relation_add(*args);assert False
  except ValueError:pass
 reject('forum:111',1,'forum:111',1,'context',True)
 reject('forum:111',1,'forum:222',1,'context',False)
 reject('forum:111',1,'forum:222',2,'context',True)
 reject('forum:111',1,'forum:333',1,'followup',True)
 reject('forum:111',1,'forum:222',1,'prove',True)
 m.editorial_relation_add('forum:111',1,'forum:222',1,'context',True)
 m.editorial_relation_add('forum:222',1,'forum:111',1,'context',True)
 m.editorial_relation_add('forum:111',1,'forum:222',1,'followup',True)
 m.editorial_relation_add('forum:111',1,'forum:333',1,'discrepancy',True)
 b=m.editorial_brief('forum:111',1)
 assert len(b['related_events'])==3 and all(x['current'] for x in b['related_events'])
 assert b['publication_ready'] is False and b['independent_confirmation'] is False
 br=m.editorial_brief('forum:222',1)
 assert len(br['related_events'])==2 and all(x['direction']=='incoming' for x in br['related_events'])
 m.external_save('forum.3767',[entry('222','Второе изменено','Drake')],{},now+1)
 b=m.editorial_brief('forum:111',1);assert sum(not x['current'] for x in b['related_events'])==2
 reject('forum:111',1,'forum:222',1,'context',True)
 m.editorial_reconcile(now+1)
 b=m.editorial_brief('forum:111',1);assert sum(not x['current'] for x in b['related_events'])==2
 m.editorial_relation_add('forum:111',1,'forum:222',2,'context',True)
 assert sum(not x['current'] for x in m.editorial_brief('forum:111',1)['related_events'])==1
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 def request(path,headers,code,data=None):
  try:
   r=urllib.request.urlopen(urllib.request.Request(base+path,headers=headers,data=data));assert r.status==code;return r
  except urllib.error.HTTPError as e:assert e.code==code
 try:
  r=request('/editorial-brief?id=forum%3A111&revision=1',auth,200);html=r.read().decode();assert 'Связанные события' in html and 'Устарела' in html and 'forum%3A222' in html
  data=urllib.parse.urlencode(dict(id='forum:111',revision=1,action='add',target_id='forum:222',target_revision=2,relation='followup',confirmed=1,csrf=m.CSRF)).encode()
  request('/editorial-relation',{},401,data)
  request('/editorial-relation',auth,400,data.replace(m.CSRF.encode(),b'invalid'))
  request('/editorial-relation',auth,200,data)
  assert all(x['current'] for x in m.editorial_brief('forum:111',1)['related_events'])
  rel=next(x for x in m.editorial_brief('forum:111',1)['related_events'] if x['relation']=='followup')
  data=urllib.parse.urlencode(dict(id='forum:111',revision=1,action='remove',link_id=rel['id'],csrf=m.CSRF)).encode()
  request('/editorial-relation',auth,200,data)
  assert len(m.editorial_brief('forum:111',1)['related_events'])==2
 finally:server.shutdown();server.server_close();th.join()
 print('PASS manual relation types, same server followup, symmetric dedup, stale/dirty, auth and CSRF, explicit remove, no automatic verification')
