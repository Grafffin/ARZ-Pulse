import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 now=int(time.time());handle='arizona_rpcom';peer=-1001234567890;other=-1009876543210
 def source(c,h,p,public=1):
  item=dict(id='tg:'+h,platform='tg',handle=h,url='https://t.me/'+h,status='active_verified',ingest_mode='public_posts_only',category='official')
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(h,p,now))
  c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,?)",(p,h,public))
  c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)))
 with m.db() as c:
  source(c,handle,peer);source(c,'unverified_official',other)
  posts=[(1,now-10,'Новый патч и исправление игры\nPRIVATE_BODY_NOT_EXPORTED'),(2,now-20,'Новый патч и исправление игры\nPRIVATE_BODY_NOT_EXPORTED'),(3,now-30,'Новый розыгрыш кейсов <script> @contact_name https://example.test/abc'),(4,now-40,'Подарки для игроков'),(5,now-8*86400,'Старая обнова'),(6,now+3600,'Будущая обнова'),(7,now-2*86400,'Технические работы'),(8,now-50,'  ')]
  c.executemany("INSERT INTO messages VALUES(?,?,?,?,0)",[(peer,i,t,x) for i,t,x in posts])
  c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(other,1,now-1,'Неофициальная запись SECRET_OTHER'))
  c.execute("INSERT INTO message_lifecycle(chat,id,revision,deleted) VALUES(?,?,?,?)",(peer,4,2,1))
  c.execute("INSERT INTO message_lifecycle(chat,id,revision,deleted) VALUES(?,?,?,?)",(peer,3,2,0))
 with m.db() as c:
  result=m.editorial_official_tg_desk(c,now)
  assert result['available'] and result['unique']==3 and result['duplicates']==1 and result['total']==3,result
  assert result['topics']==dict(update=1,event=1,economy=1,operations=1)
  assert [x['url'] for x in result['items']]==['https://t.me/arizona_rpcom/1','https://t.me/arizona_rpcom/3','https://t.me/arizona_rpcom/7']
  assert result['items'][1]['revision']==2 and 'contact_name' not in repr(result) and 'PRIVATE_BODY' not in repr(result) and 'SECRET_OTHER' not in repr(result)
  assert m.editorial_official_tg_desk(c,now,1)['total']==2
  assert m.editorial_official_tg_desk(c,now,7,'operations')['total']==1
  c.execute("UPDATE channel_info SET public_broadcast=0 WHERE peer=?",(peer,))
  assert not m.editorial_official_tg_desk(c,now)['available']
  c.execute("UPDATE channel_info SET public_broadcast=1 WHERE peer=?",(peer,))
 assert not m.editorial_official_tg_teaser('Контакт: +7 900 123 45 67 test@example.com').strip().endswith('test@example.com')
 assert m.editorial_desk_counts(now)['official_tg']==3
 s=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=s.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(s.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 def get(path,headers=auth):return urllib.request.urlopen(urllib.request.Request(base+path,headers=headers)).read().decode()
 try:
  body=get('/editorial-official-tg?topic=event')
  assert 'Оригинал' in body and '&lt;script&gt;' in body and '<script>' not in body and 'contact_name' not in body and 'Связать с существующей карточкой' in body
  assert 'Официальные объявления TG' in get('/?page=editorial')
  j=json.loads(get('/healthz',{'Host':'127.0.0.1:8788'}))['editorial_official_tg']
  assert j['unique']==3 and 'items' not in j and 'arizona_rpcom/3' not in repr(j) and 'teaser' not in repr(j)
  for path,headers,code in (('/editorial-official-tg',{},401),('/editorial-official-tg?days=30',auth,400),('/editorial-official-tg?topic=unknown',auth,400)):
   try:get(path,headers);assert False
   except urllib.error.HTTPError as ex:assert ex.code==code
 finally:s.shutdown();s.server_close();th.join()
 with m.db() as c:
  assert c.execute('SELECT count(*) FROM editorial_events').fetchone()[0]==0
  c.execute("INSERT INTO removed_sources VALUES(?)",(handle,))
  assert not m.editorial_official_tg_desk(c,now)['available']
 print('PASS exact observed official broadcast only, current edits/deletes, dates/dedup, bounded teaser, topic filters, authenticated links, aggregate health, no auto creation')
