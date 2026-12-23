import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse,json,sqlite3
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time())
 def entry(t):return (t,'Фиктивная тема '+t,'https://forum.arizona-rp.com/threads/'+t+'/','2026-12-23','Drake · Аукционная тема · Открыта')
 m.external_save('forum.3767',[entry('111'),entry('222')],{},now);m.editorial_reconcile(now)
 m.editorial_relation_add('forum:111',1,'forum:222',1,'context',True)
 PEER=-1001234567890;URL='https://t.me/public_channel/12';SECRET='FIXTURE_RAW_BODY_DO_NOT_EXPORT'
 item=dict(id='tg:public_channel',platform='tg',handle='Public_Channel',url='https://t.me/Public_Channel',status='active_verified',ingest_mode='public_posts_only')
 with m.db() as c:
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES('public_channel',?,'Опрос OK',?)",(PEER,now))
  c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture','Public_Channel',1)",(PEER,))
  c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)))
  c.execute("INSERT INTO messages VALUES(?,12,?,?,1)",(PEER,now-600,SECRET))
  c.execute("INSERT INTO message_lifecycle(chat,id,revision) VALUES(?,12,2)",(PEER,))
  c.execute("INSERT INTO attachments VALUES(?,12,'photo','/private/fixture.png')",(PEER,))
 def fail(fn,*args):
  try:fn(*args);raise AssertionError(args)
  except ValueError:pass
 def add(eid='forum:111',rev=1,url=URL,confirmed=True):m.editorial_tg_add(eid,rev,url,confirmed)
 for url in ('http://t.me/public_channel/12','https://t.me/c/12/12','https://t.me/+abcdef/12','https://t.me/123456/12','https://t.me/public_channel/0','https://t.me/public_channel/2147483648','https://t.me/public_channel/12?x=y','https://t.me/public_channel/12#foo','https://t.me/public_channel/12/','https://t.me/joinchat/12','https://t.me/public_channel/13','https://t.me/unknown_chan/12'):
  fail(add,'forum:111',1,url)
 fail(add,'forum:111',1,URL,False)
 fail(add,'forum:111',2)
 for mutation,restore in (
  ("UPDATE channel_info SET public_broadcast=0","UPDATE channel_info SET public_broadcast=1"),
  ("UPDATE channel_info SET username='changed_channel'","UPDATE channel_info SET username='Public_Channel'"),
  ("UPDATE sources SET success=0","UPDATE sources SET success=1"),
  ("INSERT INTO removed_sources VALUES('public_channel')","DELETE FROM removed_sources"),
  ("UPDATE catalog SET payload='{}'","UPDATE catalog SET payload="+ "'"+json.dumps(item)+"'"),
  ("UPDATE message_lifecycle SET deleted=1","UPDATE message_lifecycle SET deleted=0")):
  with m.db() as c:c.execute(mutation)
  fail(add)
  with m.db() as c:c.execute(restore)
 # Prove no access to raw text/attachments in this path.
 realdb=m.db
 def guarded():
  c=realdb()
  c.set_authorizer(lambda action,table,col,*_:sqlite3.SQLITE_DENY if action==sqlite3.SQLITE_READ and (table=='attachments' or (table=='messages' and col in ('text','media'))) else sqlite3.SQLITE_OK)
  return c
 m.db=guarded
 add(url='https://t.me/Public_Channel/12');add();add('forum:222')
 packet=m.editorial_packet('forum:111',1,['forum:222@1'])
 assert packet['telegram_pointer_count']==1 and len(packet['telegram_pointers'][0]['events'])==2
 assert packet['telegram_pointers'][0]['message_revision']==2
 assert packet['unique_reference_count']==2 and packet['publication_ready'] is False
 assert SECRET not in repr(packet) and '/private/' not in repr(packet) and str(PEER) not in repr(packet)
 assert any('telegram_publication_date' in row['date_kinds'] and row['telegram_pointer_ids']==[1] for row in packet['source_chronology']['dated'])
 with m.db() as c:assert c.execute('SELECT count(*) FROM editorial_tg_pointers').fetchone()[0]==2
 from panel_ui import editorial_brief_html,editorial_packet_html
 html=editorial_brief_html(m.editorial_brief('forum:111',1),'fixture');assert 'Публикации Telegram' in html and URL in html and SECRET not in html
 out=editorial_packet_html(packet,['forum:222@1']);assert 'id=tg-1' in out and '#tg-1' in out and SECRET not in out
 pathlib.Path('tg-pointer-fixture.html').write_text(html,encoding='utf-8')
 pathlib.Path('tg-pointer-packet-fixture.html').write_text(out,encoding='utf-8')
 with m.db() as c:c.execute('UPDATE message_lifecycle SET revision=3')
 assert not m.editorial_brief('forum:111',1)['telegram_pointers'][0]['current']
 assert m.editorial_packet('forum:111',1,['forum:222@1'])['telegram_pointer_count']==0
 add();assert m.editorial_packet('forum:111',1,['forum:222@1'])['telegram_pointer_count']==1
 # POST authorization and CSRF; stale references in brief JSON are not exported.
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 def request(path,headers,code,form=None):
  data=urllib.parse.urlencode(form).encode() if form is not None else None
  try:
   with urllib.request.urlopen(urllib.request.Request(base+path,headers=headers,data=data)) as r:
    assert r.status==code;return r.read().decode()
  except urllib.error.HTTPError as e:assert e.code==code,(e.code,code);return ''
 try:
  form=dict(id='forum:111',revision=1,url=URL,action='add',confirmed=1,csrf=m.CSRF)
  request('/editorial-tg',{},401,form)
  request('/editorial-tg',auth,400,{**form,'csrf':'wrong'})
  request('/editorial-tg',auth,400,{**form,'confirmed':0})
  assert 'Публикации Telegram' in request('/editorial-tg',auth,200,form)
  path='/editorial-brief?id=forum%3A111&revision=1&format=json'
  with m.db() as c:c.execute("UPDATE channel_info SET username='renamed_channel'")
  b=json.loads(request(path,auth,200));assert b['telegram_stale_count']==1 and b['telegram_pointers']==[] and URL not in repr(b)
  request('/editorial-tg',auth,200,{**form,'action':'remove'})
  assert json.loads(request(path,auth,200))['telegram_stale_count']==0
  with m.db() as c:c.execute("UPDATE channel_info SET username='Public_Channel'")
  add()
  with m.db() as c:c.execute('UPDATE message_lifecycle SET deleted=1')
  assert m.editorial_packet('forum:111',1,['forum:222@1'])['telegram_pointer_count']==0
  with m.db() as c:c.execute('UPDATE message_lifecycle SET deleted=0');c.execute('DELETE FROM messages WHERE chat=?',(PEER,))
  assert m.editorial_packet('forum:111',1,['forum:222@1'])['telegram_pointer_count']==0
  with m.db() as c:
   c.executemany("INSERT INTO messages VALUES(?,?,?,?,0)",[(PEER,i,now,SECRET) for i in range(100,121)])
  # One stale pointer remains and counts toward the cap; no silent storage growth.
  for i in range(100,119):add(url='https://t.me/public_channel/'+str(i))
  fail(add,'forum:111',1,'https://t.me/public_channel/119')
  m.editorial_tg_remove('forum:111',1,URL);add(url='https://t.me/public_channel/119')
  p2=m.editorial_packet('forum:111',1,['forum:222@1']);assert p2['telegram_pointer_count']==20
  m.external_save('forum.3767',[('111','Обновлённая тема','https://forum.arizona-rp.com/threads/111/','2026-12-23','Drake · Аукционная тема · Открыта')],{},now+1)
  m.editorial_reconcile(now+1)
  brief=m.editorial_brief('forum:111',2);assert brief['telegram_stale_count']==20 and all(not x['current'] for x in brief['telegram_pointers'])

 finally:server.shutdown();server.server_close();th.join()
 print('PASS public broadcast/catalog/peer/url/revision gates; no raw SQL reads; duplicate grouping; timeline; auth/CSRF; edit/delete/rename/archive fail closed')
