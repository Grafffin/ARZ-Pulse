import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 now=int(time.time());m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 m.external_save('forum.3767',[('111','Аукцион','https://forum.arizona-rp.com/threads/111/','2026-12-23','Drake · Аукционная тема · Закрыта')],{},now)
 m.editorial_reconcile(now)
 vid='a'*32;m.external_save('rutube.51080761',[(vid,'Разрешённый ролик','https://rutube.ru/video/'+vid+'/','2026-12-23','Аризона')],{},now)
 manifest=dict(version='0.1',rights='owner',input_sha256='a'*64,duration=15,candidates=[dict(id=1,start=2,end=10,topics=['аукцион'],low_confidence=False)])
 m.video_change('rutube',vid,1,'review',manifest=json.dumps(manifest))
 # UI uses exact same event ID and only valid candidate IDs.
 m.video_event_add('rutube',vid,1,1,'forum:111','<script>test</script>')
 rows=m.video_event_rows(event_id='forum:111');assert len(rows)==1 and rows[0]['current'] and rows[0]['start']==2
 assert m.video_event_rows_batch(pairs=[('rutube',vid)])[('rutube',vid)][0]['event_id']=='forum:111'
 for args in [('rutube',vid,1,99,'forum:111',''),('rutube',vid,1,1,'forum:999',''),('rutube',vid,99,1,'forum:111','')]:
  try:m.video_event_add(*args);assert False
  except ValueError:pass
 # Revision changed: no longer assert same evidence until explicit re-link.
 m.external_save('forum.3767',[('111','Аукцион исправлен','https://forum.arizona-rp.com/threads/111/','2026-12-24','Drake · Аукционная тема · Закрыта')],{},now+1)
 m.editorial_reconcile(now+1);assert not m.video_event_rows(event_id='forum:111')[0]['current']
 # YouTube data+links stay only in the TTL cache.
 ykey=m.DATA/'youtube-api.key';ykey.write_text('a'*32);ykey.chmod(0o600);m.external_yt_enable(True)
 channel=next(iter(m.EXT_YT_CHANNELS));yid='Abcdef12345';m.external_yt_save('youtube.'+channel,[(yid,'Видео','https://www.youtube.com/watch?v='+yid,'2026-12-23T12:00:00Z','Аризона')],[yid],now)
 m.video_change('youtube',yid,1,'review',manifest=json.dumps(manifest));m.video_event_add('youtube',yid,1,1,'forum:111','проверено вручную')
 with m.db() as c:assert c.execute("SELECT count(*) FROM video_event_links WHERE provider='youtube'").fetchone()==(0,)
 assert len(m.video_event_rows(event_id='forum:111'))==2
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  body=urllib.request.urlopen(urllib.request.Request(base+'/?page=editorial',headers=auth)).read().decode()
  assert 'Устаревшая связь' in body and 't=2s' in body and '&lt;script&gt;test&lt;/script&gt;' in body and '<script>test</script>' not in body
  body=urllib.request.urlopen(urllib.request.Request(base+'/?page=video',headers=auth)).read().decode()
  assert 'Связать фрагмент с событием' in body
  form=urllib.parse.urlencode(dict(csrf=m.CSRF,provider='rutube',id=vid,revision=1,segment=1,event_id='forum:111',confirmed=1,note='новая сверка')).encode()
  r=urllib.request.urlopen(urllib.request.Request(base+'/video-link',headers=auth,data=form));assert r.status==200
  assert all(x['current'] for x in m.video_event_rows(event_id='forum:111'))
 finally:server.shutdown();server.server_close();th.join()
 m.external_yt_purge(now+m.EXT_YT_TTL+1)
 with m.external_yt_db() as y:assert y.execute('SELECT count(*) FROM video_event_links').fetchone()==(0,)
 # Changing approved manifest in place invalidates its digest.
 m.video_change('rutube',vid,1,'review',manifest=json.dumps(dict(manifest,input_sha256='b'*64)))
 assert not m.video_event_rows(event_id='forum:111')[0]['current']
 m.video_event_remove('rutube',vid,1,'forum:111');assert not m.video_event_rows(event_id='forum:111')
 print('PASS manual exact event link, timestamps, revision/digest invalidation, YT TTL separation, authenticated UI and remove')
