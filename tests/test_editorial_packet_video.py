import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse,json,hashlib
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time())
 def entry(t,title):return (t,title,'https://forum.arizona-rp.com/threads/'+t+'/','2026-12-23','Drake · Аукционная тема · Открыта')
 m.external_save('forum.3767',[entry('111','Первое событие'),entry('222','Второе событие'),entry('333','Третье событие')],{},now)
 m.editorial_reconcile(now);m.editorial_relation_add('forum:111',1,'forum:222',1,'context',True)
 vid='a'*32;url='https://rutube.ru/video/'+vid+'/'
 m.external_save('rutube.51080761',[(vid,'Разрешённое видео <script>x</script>',url,'2026-12-23','Аризона')],{},now)
 manifest=dict(version='0.1',rights='owner',input_sha256='a'*64,duration=120,candidates=[dict(id=i,start=i+0.125,end=i+2,topics=['do-not-export-topic'],low_confidence=(i==1)) for i in range(1,32)])
 m.video_change('rutube',vid,1,'review',manifest=json.dumps(manifest));m.video_event_add('rutube',vid,1,1,'forum:111','do-not-export-note');m.video_event_add('rutube',vid,1,1,'forum:222','do-not-export-note2');m.video_event_add('rutube',vid,1,2,'forum:333','unselected')
 ykey=m.DATA/'youtube-api.key';ykey.write_text('a'*32);ykey.chmod(0o600);m.external_yt_enable(True)
 channel=next(iter(m.EXT_YT_CHANNELS));yid='Abcdef12345';yurl='https://www.youtube.com/watch?v='+yid
 m.external_yt_save('youtube.'+channel,[(yid,'Видео YouTube',yurl,'2026-12-23T12:00:00Z','Аризона')],[yid],now)
 m.video_change('youtube',yid,1,'review',manifest=json.dumps(manifest));m.video_event_add('youtube',yid,1,2,'forum:111','private-note')
 def packet():return m.editorial_packet('forum:111',1,['forum:222@1'])
 def pointers():return packet()['video_pointers']
 def counts():
  with m.db() as c,m.external_yt_db() as y:return (c.execute('SELECT count(*) FROM video_event_links').fetchone()[0],y.execute('SELECT count(*) FROM video_event_links').fetchone()[0])
 assert counts()==(3,1)
 p=packet();assert p['video_pointer_count']==2 and not p['video_pointers_truncated'] and not p['publication_ready'] and not p['independent_confirmation']
 r=next(x for x in p['video_pointers'] if x['provider']=='rutube');assert r['start_seconds']==1.125 and r['end_seconds']==3 and {x['event_id'] for x in r['events']}=={'forum:111','forum:222'} and r['low_confidence']
 assert all(x['status']=='manual_reference_not_confirmation' for x in p['video_pointers'])
 j=json.dumps(p);assert all(s not in j for s in ('do-not-export','private-note','input_sha256','manifest_sha','forum:333','unselected'))
 assert counts()==(3,1)
 with m.db() as c:c.execute("UPDATE video_event_links SET start=99 WHERE provider='rutube' AND remote_id=? AND event_id='forum:222'",(vid,))
 r=next(x for x in pointers() if x['provider']=='rutube');assert len(r['events'])==1
 with m.db() as c:c.execute("UPDATE video_event_links SET start=1.125 WHERE provider='rutube' AND remote_id=? AND event_id='forum:222'",(vid,))
 with m.external_yt_db() as y:y.execute("UPDATE external_entries SET url='https://bad.example/x' WHERE remote_id=?",(yid,))
 assert {x['provider'] for x in pointers()}=={'rutube'}
 with m.external_yt_db() as y:y.execute('UPDATE external_entries SET url=?,last_seen=? WHERE remote_id=?',(yurl,now-m.EXT_YT_TTL-10,yid))
 assert len(pointers())==1
 with m.external_yt_db() as y:y.execute('UPDATE external_entries SET last_seen=? WHERE remote_id=?',(now,yid))
 m.video_change('youtube',yid,1,'discarded',manifest=json.dumps(manifest));assert len(pointers())==1
 m.video_change('youtube',yid,1,'review',manifest=json.dumps(manifest));assert len(pointers())==2
 m.video_change('youtube',yid,1,'review',manifest=json.dumps(dict(manifest,input_sha256='b'*64)));assert len(pointers())==1
 m.video_change('youtube',yid,1,'review',manifest=json.dumps(manifest));assert len(pointers())==2
 with m.external_yt_db() as y:y.execute("UPDATE external_entries SET revision=2 WHERE remote_id=?",(yid,))
 assert len(pointers())==1
 with m.external_yt_db() as y:y.execute("UPDATE external_entries SET revision=1 WHERE remote_id=?",(yid,))
 for i in range(2,29):m.video_event_add('rutube',vid,1,i,'forum:111','do-not-export')
 p=packet();assert len(p['video_pointers'])==25 and p['video_pointers_truncated']
 # GET authorization and HTML no injection/notes, no auto playback, JSON explicit video-only group.
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 path='/editorial-packet?'+urllib.parse.urlencode(dict(id='forum:111',revision=1,include='forum:222@1'))
 def req(path,headers,code):
  try:
   with urllib.request.urlopen(urllib.request.Request(base+path,headers=headers)) as r:assert r.status==code;return r.read().decode()
  except urllib.error.HTTPError as e:assert e.code==code,(e.code,code);return ''
 try:
  before=counts();req(path,{},401)
  html=req(path,auth,200);assert 'Связанные видеофрагменты' in html and 'до 25 фрагментов' in html and 'do-not-export' not in html and '<script>x</script>' not in html and '<iframe' not in html
  data=json.loads(req(path+'&format=json',auth,200));assert len(data['video_pointers'])==25 and counts()==before
  m.external_save('forum.3767',[entry('222','Изменённая тема')],{},now+1);req(path,auth,409)
 finally:server.shutdown();server.server_close();th.join()
 print('PASS packet video mixed stores, exact revisions/hash/times, TTL, invalid URLs, cap, duplicate segments, no notes/transcript, no writes, auth and stale')
