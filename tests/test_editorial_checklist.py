import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 k=m.DATA/'forum-api.key';k.write_text('a'*32);k.chmod(0o600);m.external_forum_enable(True)
 m.capacity=lambda:True;now=int(time.time())
 flags='Drake · Непроверенный поисковый фрагмент · Аукцион завершён · В тексте победитель: Fake_Game · Сумма: 100 $'
 m.external_save('forum.results',[('888','Аукцион <script>x</script>','https://forum.arizona-rp.com/threads/111/post-888','2026-12-23',flags)],{},now)
 m.editorial_reconcile(now)
 b=m.editorial_brief('forum:111',1)
 assert b['publication_ready'] is False and b['human_review_required'] and not b['independent_confirmation']
 assert 'Fake_Game' not in repr(b) and '100 $' not in repr(b) and len(b['source_records'])==1
 with m.db() as c:
  c.execute("UPDATE auction_checks SET state='agreement',winner='Fake_Game',amount='100',currency='$',closed=1 WHERE post_id='888'")
  m.editorial_mark_post(c,'forum_result','888',now+1)
 try:m.editorial_brief('forum:111',1);assert False
 except RuntimeError:pass
 m.editorial_reconcile(now+1)
 b=m.editorial_brief('forum:111',2);assert b['source_records'][0]['direct_result']['amount']=='100'
 assert not b['source_records'][0]['direct_result']['role_verified'] and 'Fake_Game' not in repr(b)
 s=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=s.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(s.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 def request(path,headers,code):
  try:
   r=urllib.request.urlopen(urllib.request.Request(base+path,headers=headers));assert r.status==code;return r
  except urllib.error.HTTPError as e:assert e.code==code
 try:
  path='/editorial-brief?id=forum%3A111&revision=2&format=json'
  request(path,{},401)
  r=request(path,auth,200);assert r.headers['Cache-Control']=='no-store' and json.loads(r.read())['event_id']=='forum:111'
  r=request('/editorial-brief?id=forum%3A111&revision=2',auth,200);body=r.read().decode();assert 'Публиковать пока нельзя' in body and '&lt;script&gt;' in body and '<script>' not in body and 'default-src' in r.headers['Content-Security-Policy']
  request('/editorial-brief?id=forum%3A111&revision=1',auth,409)
  request('/editorial-brief?id=forum%3A999&revision=1',auth,404)
  request('/editorial-brief?id=../../etc/passwd&revision=1',auth,400)
  r=request('/?page=editorial',auth,200);assert 'фактчек-бриф' in r.read().decode()
  def post(check,state='checked',rev=2,headers=auth,csrf=m.CSRF,code=200):
   data=urllib.parse.urlencode(dict(id='forum:111',revision=rev,check_id=check,state=state,csrf=csrf)).encode()
   try:
    r=urllib.request.urlopen(urllib.request.Request(base+'/editorial-check',headers=headers,data=data));assert r.status==code
   except urllib.error.HTTPError as e:assert e.code==code
  before=m.editorial_brief('forum:111',2)
  assert len(before['checklist'])==4 and not before['checklist_complete']
  post('scope',headers={},code=401)
  post('scope',csrf='bad',code=400)
  post('wrong',code=400)
  post('scope',rev=1,code=400)
  post('scope')
  assert m.editorial_brief('forum:111',2)['checklist'][0]['state']=='checked'
  post('authority','blocked')
  assert not m.editorial_brief('forum:111',2)['checklist_complete']
  for c in before['checklist']:post(c['id'])
  complete=m.editorial_brief('forum:111',2)
  assert complete['checklist_complete'] and complete['publication_ready'] is False
  assert m.CSRF not in json.dumps(complete)
  post('scope','pending')
  assert not m.editorial_brief('forum:111',2)['checklist_complete']
  with m.db() as c:
   c.execute("UPDATE auction_checks SET state='conflict' WHERE post_id='888'")
   m.editorial_mark_post(c,'forum_result','888',now+5)
  post('scope',code=400)
  m.editorial_reconcile(now+5)
  br=m.editorial_brief('forum:111',3)
  assert not br['checklist_complete'] and all(x['state']=='pending' for x in br['checklist'])
  post('conflict',rev=3,code=400)
  post('conflict','blocked',rev=3)
  br=m.editorial_brief('forum:111',3)
  assert br['checklist'][0]['state']=='blocked' and not br['checklist_complete']
 finally:s.shutdown();s.server_close();th.join()
print('PASS manual checklist, CSRF, unknown check, revision invalidation, block conflict, completion does not authorize publication')
