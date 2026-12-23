import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 k=m.DATA/'forum-api.key';k.write_text('a'*32);k.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time())
 def ent(i,title,flags):return (str(i),title,f'https://forum.arizona-rp.com/threads/{i}/','2026-12-23',flags)
 m.external_save('forum.3767',[ent(101,'Тест аукцион 100%','Drake · Закрыта'),ent(102,'Аукцион <script>x</script>','Drake · Открыта')],{},now)
 m.external_save('forum.3630',[ent(1000+i,f'Жалоба {i}','Drake · Открыта') for i in range(35)],{},now)
 phoenix=next(sid for sid,x in m.EXT_FORUM_CONFIG.items() if x['server']=='Phoenix' and x['kind']=='complaint')
 m.external_save(phoenix,[ent(3000,'Жалоба на Phoenix','Phoenix · Закрыта')],{},now)
 # A duplicate ref in a second Drake section must not create another rendered topic.
 other=next(sid for sid,x in m.EXT_FORUM_CONFIG.items() if x['server']=='Drake' and x['kind']=='complaint' and sid!='forum.3630')
 m.external_save(other,[ent(1000,'Жалоба 0','Drake · Открыта')],{},now)
 with m.db() as c:
  c.execute("UPDATE forum_details SET phase='done',reply_url='https://forum.arizona-rp.com/threads/101/post-10',reply_label='Решение требует проверки' WHERE thread_id='101'")
 # 35 unique complaint rows, page clamped and filter isolated.
 def get(**q):return m.forum_rows({k:[str(v)] for k,v in q.items()})
 rows,total,page,*_=get(server='Drake',kind='complaint',state='open',p=999)
 assert total==35 and len(rows)==5 and page==2
 assert get(server='Phoenix',kind='complaint',state='closed')[1]==1
 assert get(server='Drake',kind='auction',state='answered')[1]==1
 assert get(q='%')[1]==1 and get(q="'; DROP TABLE external_entries; --")[1]==0
 assert get(q='тЕСт АУКЦИОН')[1]==1
 # Real authenticated panel route and escaping.
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port)
 auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  try:urllib.request.urlopen(base+'/?page=forum');assert False
  except urllib.error.HTTPError as e:assert e.code==401
  url=base+'/?'+urllib.parse.urlencode(dict(page='forum',server='Drake',kind='auction'))
  b=urllib.request.urlopen(urllib.request.Request(url,headers=auth)).read().decode()
  assert 'Тест аукцион 100%' in b and 'Открыть ответ' in b and 'Жалоба 0' not in b
  assert '&lt;script&gt;x&lt;/script&gt;' in b and '<script>x</script>' not in b and 'fixture-password' not in b
  url=base+'/?'+urllib.parse.urlencode(dict(page='forum',server='Drake',kind='complaint',p=2))
  b=urllib.request.urlopen(urllib.request.Request(url,headers=auth)).read().decode()
  assert 'Страница 2 из 2' in b and 'Назад' in b
 finally:server.shutdown();server.server_close();th.join()
 print('PASS forum filters, literal Cyrillic search, dedup, page clamp, auth/escaping and live HTTP route')
