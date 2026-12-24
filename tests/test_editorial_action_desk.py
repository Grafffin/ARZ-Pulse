import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,base64,threading,urllib.request,urllib.error
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());t=datetime.datetime.fromtimestamp(now-20,datetime.timezone.utc).isoformat();root='https://forum.arizona-rp.com/threads/'
 def ent(i):return (str(i),f'Fixture {i} <script>',root+str(i)+'/',t,'Drake · Жалоба: заявление, не доказанный факт · Закрыта')
 m.external_save('forum.3630',[ent(i) for i in range(101,108)],{},now)
 m.external_save('official.patchnotes',[('123456789','Обновление от 01.12.2026','https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456789-patch','','официальное')],{},now)
 m.editorial_reconcile(now)
 with m.db() as c:
  for i in (101,103,105):c.execute("UPDATE editorial_events SET verification='conflict' WHERE event_id=?",('forum:'+str(i),))
  for i in (102,104,106):c.execute("UPDATE editorial_events SET verification='reply_available' WHERE event_id=?",('forum:'+str(i),))
  c.execute("UPDATE editorial_events SET scope='' WHERE event_id='forum:106'")
  c.execute("INSERT INTO editorial_dirty VALUES('forum:103',?)",(now,))
  c.execute("UPDATE external_entries SET revision=revision+1 WHERE provider='forum_thread' AND remote_id='104'")
 m.editorial_change('forum:105',1,'dismissed','')
 rows,total,_,_=m.editorial_rows({'focus':['action']})
 assert total==3 and [x[0] for x in rows]==['forum:101','forum:106','forum:102'],[(x[0],x[-1]) for x in rows]
 assert [x[-1] for x in rows]==['conflict','scope_unconfirmed','basis_missing_or_invalid']
 assert m.editorial_desk_counts(now)['action']==3
 with m.db() as c:
  _,reasons=m.editorial_concrete_summary(c,now)
  assert reasons['conflict']==2 and reasons['scope_unconfirmed']==1 and reasons['basis_missing_or_invalid']==1 and reasons['stale_or_other']==1 and reasons['dismissed']==1 and reasons['no_direct_evidence']==1 and reasons['official_title_date_only']==1,reasons
 # No mutations or network in the desk; authorized view retains exact original links.
 m.external_yt_request=lambda *a,**k:(_ for _ in ()).throw(AssertionError('unexpected network'))
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port)+'/?page=editorial&focus=action'
 try:
  try:urllib.request.urlopen(base);raise AssertionError('auth')
  except urllib.error.HTTPError as e:assert e.code==401
  auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
  with urllib.request.urlopen(urllib.request.Request(base,headers=auth)) as r:h=r.read().decode()
  assert 'Требуют решения редактора' in h and 'Причина отбора: Сервер не подтверждён' in h and 'Причина отбора: Основание неполное' in h
  assert 'Fixture 101 &lt;script&gt;' in h and '<script>' not in h and 'Fixture 105' not in h and 'Fixture 104' not in h and 'Fixture 103' not in h
  assert 'forum:101' in h and 'revision=1' in h
 finally:server.shutdown();server.server_close();th.join()
 print('PASS same health gate reasons; actionable queue exact counts, priority conflict/scope/basis, no stale/dirty/dismissed; safe auth HTML, no API')
