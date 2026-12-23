import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse,json,sqlite3
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time())
 def entry(t,title):return (t,title,'https://forum.arizona-rp.com/threads/'+t+'/','2026-12-23','Drake · Аукционная тема · Открыта')
 m.external_save('forum.3767',[entry('111','Аукцион отеля <script>X</script>'),entry('222','Другое событие')],{},now);m.editorial_reconcile(now)
 # Use synthetic fixture policy; real public master snapshot is tested for cardinality and precision.
 assert len(m.TG_EDITORIAL_LEGACY_ALLOWLIST)==114
 master=pathlib.Path('research/ARZ-Pulse-master.json')
 if master.is_file():
  rows=json.loads(master.read_text())['sources']
  exact={x['handle'].lower() for x in rows if x.get('platform')=='tg' and x.get('ingest_mode')=='public_posts_only' and x.get('status') not in ('excluded','private') and isinstance(x.get('handle'),str) and x.get('id')=='tg:'+x['handle'].lower() and isinstance(x.get('url'),str) and x['url'].lower()=='https://t.me/'+x['handle'].lower()}
  assert m.TG_EDITORIAL_LEGACY_ALLOWLIST<=exact

 m.TG_EDITORIAL_LEGACY_ALLOWLIST=frozenset(['fixture_channel'])
 PEER=-1001234567890;URL='https://t.me/fixture_channel/12';SECRET='FIXTURE_RAW_BODY_DO_NOT_EXPORT'
 item=dict(id='tg:fixture_channel',platform='tg',handle='Fixture_Channel',url='https://t.me/Fixture_Channel',status='candidate')
 assert m.editorial_tg_policy(item,'fixture_channel')=='legacy_master'
 for change in (dict(status='excluded'),dict(ingest_mode='private'),dict(ingest_mode=None),dict(url='https://t.me/other_channel'),dict(id='tg:other_channel'),dict(status='active_verified')):
  assert m.editorial_tg_policy({**item,**change},'fixture_channel') is None
 assert m.editorial_tg_policy({**item,'ingest_mode':'public_posts_only'},'fixture_channel')=='explicit'
 assert m.editorial_tg_policy(item,'other_channel') is None
 with m.db() as c:
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES('fixture_channel',?,'Опрос OK',?)",(PEER,now))
  c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture','Fixture_Channel',1)",(PEER,))
  c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)))
  c.execute("INSERT INTO messages VALUES(?,12,?,?,1)",(PEER,now-600,SECRET))
  c.execute("INSERT INTO message_lifecycle(chat,id,revision) VALUES(?,12,2)",(PEER,))
  c.execute("INSERT INTO attachments VALUES(?,12,'photo','/private/fixture.png')",(PEER,))
 realdb=m.db
 def guarded():
  c=realdb();c.set_authorizer(lambda action,table,col,*_:sqlite3.SQLITE_DENY if action==sqlite3.SQLITE_READ and (table=='attachments' or (table=='messages' and col in ('text','media'))) else sqlite3.SQLITE_OK)
  return c
 m.db=guarded
 with m.db() as c:
  links=m.editorial_tg_feed_links(c,[(PEER,12,'Fixture_Channel'),(PEER,13,'Fixture_Channel'),(PEER+1,12,'Fixture_Channel'),(PEER,12,'other_handle')]);assert set(links)=={(PEER,12)}
  assert c.execute("SELECT payload FROM catalog").fetchone()[0]==json.dumps(item) and c.execute("SELECT count(*) FROM sources").fetchone()[0]==1
 assert not m.editorial_tg_choose(URL,'')['candidates']
 assert not m.editorial_tg_choose(URL,'ау')['candidates']
 data=m.editorial_tg_choose(URL,'аукцион')
 assert [x['event_id'] for x in data['candidates']]==['forum:111'] and SECRET not in repr(data)
 assert data['message_revision']==2
 from panel_ui import editorial_tg_choose_html
 page=editorial_tg_choose_html(data,'fixture');assert '<script>X</script>' not in page and '&lt;script&gt;' in page and SECRET not in page
 pathlib.Path('tg-chooser-fixture.html').write_text(page,encoding='utf-8')
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 def request(path,headers,code,form=None):
  data=urllib.parse.urlencode(form).encode() if form is not None else None
  try:
   with urllib.request.urlopen(urllib.request.Request(base+path,headers=headers,data=data)) as r:
    assert r.status==code;return r.read().decode()
  except urllib.error.HTTPError as e:assert e.code==code,(e.code,code);return ''
 try:
  path=links[(PEER,12)]+'&q='+urllib.parse.quote('аукцион')
  request(path,{},401);html=request(path,auth,200);assert 'Прикрепить к карточке' in html and SECRET not in html and 'value="2"' in html
  form=dict(id='forum:111',revision=1,url=URL,action='add',confirmed=1,csrf=m.CSRF,message_revision=2)
  request('/editorial-tg',auth,400,{**form,'message_revision':1})
  with m.db() as c:c.execute('UPDATE message_lifecycle SET revision=3')
  request('/editorial-tg',auth,400,form)
  request('/editorial-tg',auth,200,{**form,'message_revision':3})
  assert m.editorial_brief('forum:111',1)['telegram_pointers'][0]['current']
  with m.db() as c:c.execute("UPDATE catalog SET payload=?",(json.dumps({**item,'ingest_mode':'private'}),))
  request(path,auth,400)
  assert not m.editorial_brief('forum:111',1)['telegram_pointers'][0]['current']
 finally:server.shutdown();server.server_close();th.join()
 print('PASS exact legacy policy, no override/no source writes/no raw reads, chooser 401/400, race rejection, explicit selection and feed link')
