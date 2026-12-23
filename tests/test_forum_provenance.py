import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 k=m.DATA/'forum-api.key';k.write_text('a'*32);k.chmod(0o600);m.external_forum_enable(True)
 m.capacity=lambda:True;now=int(time.time())
 b=next(sid for sid,spec in m.EXT_FORUM_CONFIG.items() if spec['server']=='Phoenix' and spec['kind']=='result')
 def entry(server,txt='Непроверенный поисковый фрагмент · Аукцион завершён'):
  return ('888','Аукцион','https://forum.arizona-rp.com/threads/111/post-888','2026-12-23',server+' · '+txt)
 def row():
  with m.db() as c:return c.execute("SELECT revision,flags FROM external_entries WHERE provider='forum_result' AND remote_id='888'").fetchone()
 m.external_save('forum.results',[entry('Drake')],{},now)
 m.editorial_reconcile(now)
 assert m.editorial_rows({'q':['forum:111']})[0][0][4]=='needs_review'
 assert row()[0]==1
 m.external_save(b,[entry('Phoenix')],{},now+1)
 assert row()[0]==1 and row()[1].startswith('Несколько серверов')
 m.editorial_reconcile(now+1)
 e=m.editorial_rows({'q':['forum:111']})[0][0]
 assert e[3]=='Drake, Phoenix' and e[4:6]==('conflict',2)
 assert json.loads(e[7])[0]['source_scopes']=={'Drake':['result'],'Phoenix':['result']}
 for n in range(2,8):
  sid,server=('forum.results','Drake') if n%2 else (b,'Phoenix')
  m.external_save(sid,[entry(server)],{},now+n);m.editorial_reconcile(now+n)
 assert row()[0]==1 and m.editorial_rows({'q':['forum:111']})[0][0][5]==2
 # Actual changed outcome still triggers revision and re-check.
 m.external_save(b,[entry('Phoenix','Непроверенный поисковый фрагмент · Аукцион завершён · Сумма: 100 $')],{},now+8)
 assert row()[0]==2
 # On legacy migration, forum page displays multiple source scopes even if stored prefix was last-writer.
 with m.db() as c:
  c.execute("UPDATE external_entries SET flags=replace(flags,'Несколько серверов','Phoenix') WHERE provider='forum_result' AND remote_id='888'")
  c.execute("DELETE FROM editorial_migrations WHERE name='scope_v3'")
 m.editorial_init();m.editorial_reconcile(now+9)
 res=m.forum_rows({'server':['Drake'],'kind':['result']})[0]
 assert len(res)==1 and res[0][6].startswith('Несколько серверов')
 serv=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=serv.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(serv.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  r=urllib.request.urlopen(urllib.request.Request(base+'/?page=editorial&verification=conflict',headers=auth));body=r.read().decode()
  assert 'Drake — поиск итога' in body and 'Phoenix — поиск итога' in body and 'конфликт блокирует публикацию' in body
  r=urllib.request.urlopen(urllib.request.Request(base+'/healthz',headers={'Host':'127.0.0.1:8788'}))
  assert json.loads(r.read())['editorial_scope_conflicts']==1
 finally:serv.shutdown();serv.server_close();th.join()
print('PASS cross-server duplicate retains provenance, no revision oscillation, real changes still revise, migration, scoped UI and aggregate health')
