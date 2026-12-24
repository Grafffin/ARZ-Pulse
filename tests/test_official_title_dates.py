import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,json,base64,threading,urllib.request
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(time.time())
 day=datetime.datetime.fromtimestamp(now-2*86400,datetime.timezone.utc).strftime('%d.%m.%Y')
 iso=datetime.datetime.fromtimestamp(now-2*86400,datetime.timezone.utc).date().isoformat()
 older=datetime.datetime.fromtimestamp(now-40*86400,datetime.timezone.utc).strftime('%d.%m.%Y')
 future=datetime.datetime.fromtimestamp(now+8*86400,datetime.timezone.utc).strftime('%d.%m.%Y')
 def ent(i,title):return (str(i),title,f'https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/{i}-fixture')
 first=ent(123456789,'🛠️ Исправления и улучшения от '+day)
 second=ent(123456790,'🔥 Обновление от '+older+' - Праздник')
 bad=[ent(123456791,'Патч без даты'),ent(123456792,'Обновление от '+future),ent(123456793,'Обновление от '+day+' по '+future),ent(123456794,'Обновление от 31.02.2026'),ent(123456795,'1798071111 - обновление')]
 m.external_save('official.patchnotes',[first,second,*bad],{},now)
 m.editorial_reconcile(now)
 with m.db() as c:
  assert m.editorial_concrete_counts(c,now)=={} # heading date is NEVER publication proof
  assert m.editorial_concrete_summary(c,now)[1]==dict(official_title_date_only=2,basis_missing_or_invalid=5)
  assert c.execute("SELECT count(*) FROM external_entries WHERE provider='official_help' AND published_label<>''").fetchone()==(0,)
 def q(**kw):return m.editorial_rows({k:[str(v)] for k,v in kw.items()})
 assert q(focus='official_titles')[1]==2 and q(focus='official_titles',fresh='week')[1]==1 and q(focus='official_titles',fresh='archive')[1]==1
 assert q(focus='concrete')[1]==0 and q(fresh='unknown')[1]==7
 assert m.editorial_desk_counts(now)['official_titles']==2
 brief=m.editorial_brief('official:123456789',1)
 assert brief['source_records'][0]['official_title_date']==iso and brief['source_records'][0]['source_date'] is None
 # Disabled or stale source not in date lane.
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='official.patchnotes'")
 assert q(focus='official_titles')[1]==0
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id='official.patchnotes'")
 assert q(focus='official_titles')[1]==2
 s=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=s.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(s.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  with urllib.request.urlopen(urllib.request.Request(base+'/?page=editorial&focus=official_titles',headers=auth)) as r:body=r.read().decode()
  assert 'Дата обновления в официальном заголовке' in body and 'не дата публикации' in body and 'Патч без даты' not in body
 finally:s.shutdown();s.server_close();th.join()
 print('PASS explicit title dates only, malformed/future/range rejected, date-specific lane, no publication date or concrete claim, stale/disabled guard, authenticated UI')
