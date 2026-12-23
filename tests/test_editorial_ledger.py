import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 k=m.DATA/'forum-api.key';k.write_text('a'*32);k.chmod(0o600);m.external_forum_enable(True)
 m.capacity=lambda:True;now=int(time.time())
 m.external_save('forum.3767',[('111','Аукцион <img>','https://forum.arizona-rp.com/threads/111/','2026-12-23','Drake · Аукционная тема · Закрыта')],{},now)
 flags='Drake · Непроверенный поисковый фрагмент · Аукцион завершён · В тексте победитель: Fake_Game · Сумма: 100 $'
 m.external_save('forum.results',[('888','Аукцион','https://forum.arizona-rp.com/threads/111/post-888','2026-12-23',flags)],{},now)
 m.external_save('official.patchnotes',[('123456789','Патч','https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456789-patch')],{},now)
 assert m.editorial_reconcile(now)==2
 with m.db() as c:
  e=c.execute("SELECT kind,scope,verification,revision,evidence FROM editorial_events WHERE event_id='forum:111'").fetchone()
  assert e[:4]==('auction','Drake','needs_review',1) and len(json.loads(e[4]))==2 and 'Fake_Game' not in e[4]
 assert m.editorial_reconcile(now+1)==0
 m.editorial_change('forum:111',1,'review','проверить первоисточник')
 with m.db() as c:
  c.execute("UPDATE auction_checks SET state='agreement' WHERE post_id='888'")
  m.editorial_mark_post(c,'forum_result','888',now+2)
 assert m.editorial_reconcile(now+2)==1
 rows,total,*_=m.editorial_rows({'kind':['auction'],'state':['new']});assert total==1 and rows[0][4:6]==('same_post_agreement',2)
 try:m.editorial_change('forum:111',1,'review','stale');assert False
 except ValueError:pass
 with m.db() as c:assert c.execute("SELECT count(*) FROM editorial_history WHERE event_id='forum:111'").fetchone()==(2,)
 assert m.editorial_identity('youtube','x','https://www.youtube.com/watch?v=abcdefghijk') is None
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  try:urllib.request.urlopen(base+'/?page=editorial');assert False
  except urllib.error.HTTPError as e:assert e.code==401
  body=urllib.request.urlopen(urllib.request.Request(base+'/?page=editorial',headers=auth)).read().decode()
  assert 'Аукцион &lt;img&gt;' in body and 'совпали' in body and '2 ссылок-оснований' in body
  form=urllib.parse.urlencode(dict(csrf=m.CSRF,id='forum:111',revision=2,state='review',note='проверено редактором')).encode()
  r=urllib.request.urlopen(urllib.request.Request(base+'/editorial-review',headers=auth,data=form));assert r.status==200
  assert m.editorial_rows({'kind':['auction'],'state':['review']})[1]==1
 finally:server.shutdown();server.server_close();th.join()
 print('PASS stable event from same auction thread, bounded evidence, revision history, stale review reset, no YouTube copy, authenticated editorial route')
