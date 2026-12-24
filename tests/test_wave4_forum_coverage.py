import importlib.util,sys,types,tempfile,pathlib,shutil,time,json,threading,urllib.request,base64
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(time.time())
 for title,expected in [('RUSSIA ONLINE! My first day','other'),('Россия Онлайн новый путь','other'),('Rob Run марафон','other'),('ROBLOX','other'),('Arizona RP против Russia Online','arizona'),('Arz vs Roblox','other'),('Фарм 10кк','unknown')]:
  assert m.video_game_scope(title)==expected,(title,m.video_game_scope(title))
 key=m.DATA/'youtube-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_yt_enable(True)
 assert len(m.EXT_YT_CHANNELS)==62 and len(m.EXT_YT_WAVE4)==4
 with m.external_yt_db() as c:c.executemany("UPDATE channel_discovery SET next_due=? WHERE candidate=?",[(now+86400,n) for n in (*m.EXT_YT_DISCOVERY,*m.EXT_YT_BATCH_CANDIDATES) if n not in m.EXT_YT_WAVE4])
 wave=m.EXT_YT_WAVE4;vc=['UC'+'a'*22,'UC'+'b'*22];existing=next(iter(m.EXT_YT_CHANNELS));calls=[]
 def req(method,params,key):
  calls.append(method)
  if method=='videos':
   assert set(params['id'].split(','))=={wave['Мунжиро'][1],wave['Фэлдан'][1]}
   return [dict(id=wave['Мунжиро'][1],snippet=dict(channelId=vc[0],title='Arizona RP обновление'),status=dict(privacyStatus='public')),dict(id=wave['Фэлдан'][1],snippet=dict(channelId=existing,title='Аризона РП'),status=dict(privacyStatus='public'))]
  assert set(params['id'].split(','))=={wave['Dapo Show'][1],wave['Revazz'][1],vc[0],existing}
  return [dict(id=i,snippet=dict(title='Fixture'),contentDetails=dict(relatedPlaylists=dict(uploads='UU'+'a'*22))) for i in params['id'].split(',')]
 m.external_yt_request=req;assert m.external_yt_discovery_tick(now) and calls==['videos','channels']
 states={x[0]:x[1] for x in m.external_yt_discovery_rows()}
 assert {n:states[n] for n in wave}=={'Dapo Show':'already_monitored','Revazz':'already_monitored','Мунжиро':'resolved','Фэлдан':'already_monitored'}
 with m.db() as c:
  assert c.execute('SELECT count(*) FROM youtube_calls').fetchone()==(2,)
  assert c.execute("SELECT count(*) FROM external_sources WHERE id LIKE 'youtube.%' AND enabled=1").fetchone()==(len(m.EXT_YT_CHANNELS),)
 # Matrix covers configured schedules, not forum-wide completeness.
 k=m.DATA/'forum-api.key';k.write_text('a'*32);k.chmod(0o600);m.external_forum_enable(True)
 drake=[sid for sid,x in m.EXT_FORUM_CONFIG.items() if x['server']=='Drake' and x['kind']=='complaint']
 assert len(drake)>=3
 with m.db() as c:
  c.execute("UPDATE external_sources SET status='OK',last_success=? WHERE id=?",(now,drake[0]))
  c.execute("UPDATE external_sources SET status='OK · даты: 1 неизвестно, 0 преобразовано',last_success=? WHERE id=?",(now,drake[1]))
  c.execute("UPDATE external_sources SET status='OK',last_success=? WHERE id=?",(now-999999,drake[2]))
  c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.results'")
 mat=m.forum_coverage_matrix(now=now);d=next(x for x in mat if x['server']=='Drake')
 assert sum(x['configured'] for x in mat)==len(m.EXT_FORUM_CONFIG)
 assert d['ever_ok']==3 and d['fresh_ok']==2 and d['enabled']==d['configured']-1
 assert d['kinds']['complaint']['configured']==len(drake)
 assert all(x['fresh_ok']<=x['ever_ok']<=x['configured'] and x['fresh_ok']<=x['enabled'] for x in mat)
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  with urllib.request.urlopen(urllib.request.Request(base+'/?page=forum',headers=auth)) as r:body=r.read().decode()
  assert 'Покрытие форума по серверам' in body and 'не гарантия покрытия всего форума' in body and 'Vice City' in body and 'server=Drake' in body and 'нет расписания' in body
  with urllib.request.urlopen(urllib.request.Request(base+'/healthz',headers={'Host':'127.0.0.1:8788'})) as r:j=json.loads(r.read())
  assert len(j['forum_coverage'])==len(mat) and sum(x['configured'] for x in j['forum_coverage'])==len(m.EXT_FORUM_CONFIG)
 finally:server.shutdown();server.server_close();th.join()
 print('PASS 4 discovery candidates in 2 requests without activation, explicit other-game filtering, per-server coverage fresh/ever/enabled, real authenticated HTML and health')
