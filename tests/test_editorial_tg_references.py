import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse,json,sqlite3
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True;m.heavy_ok=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time())
 root='https://forum.arizona-rp.com/threads/'
 m.external_save('forum.3767',[('111','Фиктивный аукцион',root+'111/','2026-12-23','Drake · Аукционная тема · Открыта')],{},now)
 m.external_save('forum.results',[('700','Фиктивный аукцион',root+'111/post-700','2026-12-23','Drake · Аукцион завершён')],{},now)
 m.editorial_reconcile(now)
 secret='FIXTURE_RAW_BODY_DO_NOT_EXPORT'
 def seed(peer,handle,policy,broadcast=1,removed=False):
  item=dict(id='tg:'+handle,platform='tg',handle=handle,url='https://t.me/'+handle,status='active_verified',ingest_mode=policy)
  with m.db() as c:
   c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(handle,peer,now))
   c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,?)",(peer,handle,broadcast))
   c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)))
   if removed:c.execute("INSERT INTO removed_sources VALUES(?)",(handle,))
   c.execute("INSERT INTO messages VALUES(?,12,?,?,1)",(peer,now-300,secret+' '+root+'111/post-700'))
 p=-1001234567890
 seed(p,'public_channel','public_posts_only')
 seed(p-1,'private_channel','public_posts_only',0)
 seed(p-2,'unknown_channel','manual')
 seed(p-3,'removed_channel','public_posts_only',1,True)
 with m.db() as c:
  c.executemany("INSERT INTO messages VALUES(?,?,?,?,0)",[(p,13,now-30,secret+' '+root+'other.111/page-2#post-999'),(p,14,now-25,secret+' '+root+'111/post-700'),(p,15,now-31*86400,root+'111/'),(p,16,now-5,'https://evil.example/?url='+root+'111/'),(p,17,now-5,root+'1110/'),(p,18,now-5,root+'111/post-700#post-701')])
  c.execute("INSERT INTO message_lifecycle(chat,id,revision,deleted) VALUES(?,14,2,1)",(p,))
  c.execute("INSERT INTO message_lifecycle(chat,id,revision,deleted) VALUES(?,12,3,0)",(p,))
 res=m.editorial_tg_references('forum:111',1,now)
 assert res['channels']==1 and [x['url'] for x in res['candidates']]==['https://t.me/public_channel/12','https://t.me/public_channel/13'],res
 assert res['candidates'][0]['known_post_ids']==['700'] and res['candidates'][0]['message_revision']==3 and res['candidates'][1]['known_post_ids']==[]
 assert secret not in repr(res) and str(p) not in repr(res) and 'private_channel' not in repr(res)
 assert not res['independent_confirmation']
 with m.db() as c:assert c.execute("SELECT COUNT(*) FROM editorial_tg_pointers").fetchone()[0]==0
 # Global pass excludes an unversioned post, deleted and private/unknown/removed channels.
 global_desk=m.editorial_tg_crosslink_desk(now)
 assert global_desk['channels']==1 and global_desk['unversioned']==2 and len(global_desk['items'])==1,global_desk
 assert global_desk['items'][0]['telegram_url']=='https://t.me/public_channel/12' and global_desk['items'][0]['kind']=='same_known_post' and not global_desk['items'][0]['independent_confirmation']
 with m.db() as c:
  c.execute("INSERT INTO messages VALUES(?,20,?,?,0)",(p,now-200,secret+' '+root+'111/post-700'))
  c.execute("INSERT INTO message_lifecycle(chat,id,revision) VALUES(?,20,1)",(p,))
  c.execute("INSERT INTO messages VALUES(?,21,?,?,0)",(p,now-100,root+'999999/'))
  c.execute("INSERT INTO message_lifecycle(chat,id,revision) VALUES(?,21,1)",(p,))
 global_desk=m.editorial_tg_crosslink_desk(now)
 assert global_desk['duplicates']==1 and global_desk['unknown_threads']==1 and len(global_desk['items'])==1 and secret not in repr(global_desk),global_desk
 from panel_ui import editorial_crosslink_html
 assert 'Проверить и связать' in editorial_crosslink_html(global_desk) and secret not in editorial_crosslink_html(global_desk)
 # Restore older fixture query expectations, and prove no auto writes.
 with m.db() as c:
  assert c.execute('SELECT count(*) FROM editorial_tg_pointers').fetchone()[0]==0
  c.execute('DELETE FROM messages WHERE chat=? AND id IN (20,21)',(p,));c.execute('DELETE FROM message_lifecycle WHERE chat=? AND id IN (20,21)',(p,))
 m.editorial_tg_add('forum:111',1,'https://t.me/public_channel/12',True,3)
 assert m.editorial_tg_references('forum:111',1,now)['candidates'][0]['already_linked']
 with m.db() as c:c.execute("UPDATE messages SET text='edited unrelated' WHERE chat=? AND id=12",(p,));c.execute("UPDATE message_lifecycle SET revision=4 WHERE chat=? AND id=12",(p,))
 assert len(m.editorial_tg_references('forum:111',1,now)['candidates'])==1
 assert m.editorial_tg_crosslink_desk(now)['items']==[]
 m.EDITORIAL_TG_CROSSLINK_LOCK.acquire()
 try:assert m.editorial_tg_crosslink_desk(now)['paused']
 finally:m.EDITORIAL_TG_CROSSLINK_LOCK.release()
 m.heavy_ok=lambda:False;assert m.editorial_tg_references('forum:111',1,now)['reason']=='resource_guard';m.heavy_ok=lambda:True
 from panel_ui import editorial_tg_reference_html
 html=editorial_tg_reference_html(res);assert 'Ссылка на известный пост' in html and secret not in html and 'Проверить и связать вручную' in html
 pathlib.Path('tg-forum-reference-fixture.html').write_text(html,encoding='utf-8')
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 def request(path,headers,code):
  try:
   with urllib.request.urlopen(urllib.request.Request(base+path,headers=headers)) as r:assert r.status==code;return r.read().decode()
  except urllib.error.HTTPError as e:assert e.code==code;return ''
 try:
  path='/editorial-tg-reference?id=forum%3A111&revision=1'
  request(path,{},401);assert 'public_channel/13' in request(path,auth,200)
  assert secret not in request(path+'&format=json',auth,200)
  request('/editorial-tg-reference?id=forum%3A111&revision=99',auth,409)
  m.EDITORIAL_TG_REFERENCE_LOCK.acquire()
  try:request(path,auth,429)
  finally:m.EDITORIAL_TG_REFERENCE_LOCK.release()
  request('/editorial-tg-reference?id=official%3A111111&revision=1',auth,400)
  request('/editorial-crosslinks',{},401);assert 'Новые связи' in request('/editorial-crosslinks',auth,200)
  request('/healthz/editorial-crosslinks',{},403);assert secret not in request('/healthz/editorial-crosslinks',{'Host':'127.0.0.1:8788'},200)
 finally:server.shutdown();server.server_close();th.join()
 print('PASS exact direct links, post vs thread, public policy/removed/private/deleted/old/edited, no raw export, no automated link, auth and stale guards')
