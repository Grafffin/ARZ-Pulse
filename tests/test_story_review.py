import base64, importlib.util, json, pathlib, shutil, sys, tempfile, threading, time, types, urllib.error, urllib.parse, urllib.request
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(time.time());peer=-1001234567890;h=m.EDITORIAL_OFFICIAL_TG_HANDLE
 e=types.SimpleNamespace(username=h,usernames=[],broadcast=True);item=dict(id='tg:'+h,platform='tg',handle=h,url='https://t.me/'+h,status='active_verified',ingest_mode='public_posts_only')
 with m.db() as c:
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(h,peer,now));c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,1)",(peer,h));c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)));assert m.official_tg_observe(c,h,peer,peer,e,now)
  for i,text in enumerate(('Зимняя лихорадка стартует 23 декабря','Зимняя лихорадка уже завтра'),1):
   c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer,i,now-100+i,text));c.execute("INSERT INTO message_lifecycle(chat,id,revision) VALUES(?,?,1)",(peer,i))
  m.knowledge_official_sync(c,now);m.knowledge_story_sync(c,now)
  s=m.knowledge_story_desk(c,now)[0];sid=s['story_id'];token=s['review_token'];doc=s['members'][0]['doc_id']
 class NoRedirect(urllib.request.HTTPRedirectHandler):
  def redirect_request(self,*a,**k):return None
 opener=urllib.request.build_opener(NoRedirect)
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
 base=f'http://127.0.0.1:{server.server_port}';auth='Basic '+base64.b64encode(b'admin:fixture-password').decode()
 def post(action,token,expected,doc=None,authed=True,csrf=True):
  body=dict(story_id=sid,review_token=token,action=action,csrf=m.CSRF if csrf else 'wrong')
  if doc:body['doc_id']=doc
  req=urllib.request.Request(base+'/knowledge-story-review',data=urllib.parse.urlencode(body).encode(),headers={'Authorization':auth} if authed else {})
  try:
   with opener.open(req) as r:assert r.status==expected
  except urllib.error.HTTPError as e:assert e.code==expected,(e.code,expected)
 def current():
  with m.db() as c:return m.knowledge_story_desk(c,now)[0]
 try:
  post('interesting',token,401,authed=False);post('interesting',token,400,csrf=False)
  post('interesting',token,303);assert current()['review_state']=='interesting'
  post('interesting',token,303)
  post('exclude',token,303,doc);s=current();assert len(s['members'])==1 and len(s['excluded_members'])==1 and s['review_state']=='new';second=s['review_token']
  post('dismissed',token,400);post('exclude',second,400,s['members'][0]['doc_id'])
  post('restore',second,303,doc);assert current()['review_state']=='interesting' and len(current()['members'])==2
  post('dismissed',token,303);assert current()['review_state']=='dismissed'
  post('new',token,303);assert current()['review_state']=='new'
  with urllib.request.urlopen(urllib.request.Request(base+'/editorial-official-tg',headers={'Authorization':auth})) as r:
   html=r.read().decode();assert 'Исключить из истории' in html and 'В очередь' in html
  with m.db() as c:
   assert c.execute('SELECT count(*) FROM knowledge_story_review_log').fetchone()[0]==5
   c.execute("UPDATE message_lifecycle SET revision=2 WHERE chat=? AND id=1",(peer,))
  post('interesting',token,400)
 finally:server.shutdown();server.server_close();t.join()
 print('T11 review PASS: authenticated CSRF guarded POST, exact token, interest/dismiss/reset, reversible exclusion/restore, last-member guard, duplicate idempotence, stale revision; $0')
