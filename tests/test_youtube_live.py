import base64,importlib.util,sys,threading,urllib.request,urllib.error,urllib.parse,shutil,json,tempfile,pathlib,types,time,os
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py')
 (d/'panel.password').write_text('fixture-password');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 channel=next(iter(m.EXT_YT_CHANNELS));sid='youtube.'+channel;ids=['Abcdef12345','Xbcdef12345']
 def get(method,params,key):
  assert 'key' not in params
  if method=='channels':return [dict(id=channel,contentDetails=dict(relatedPlaylists=dict(uploads='UU'+channel[2:])))]
  if method=='playlistItems':return [dict(contentDetails=dict(videoId=i)) for i in ids+ids[:1]]
  assert params['id']==','.join(ids)
  return [dict(id=i,snippet=dict(channelId=channel,title='Аризона обновление',publishedAt='2026-12-23T12:00:00Z'),status=dict(privacyStatus='public' if idx==0 else 'private')) for idx,i in enumerate(ids)]
 entries,requested=m.external_yt_collect(channel,'fixture',get);assert len(entries)==1 and len(requested)==2
 fake=m.DATA/'youtube-api.key';fake.write_text('a'*39);fake.chmod(0o644);assert not m.external_yt_key()
 try:m.external_yt_enable(True);assert False
 except ValueError:pass
 fake.chmod(0o600);m.external_yt_enable(True)
 with m.db() as c:assert c.execute("SELECT count(*) FROM external_sources WHERE id LIKE 'youtube.%' AND enabled=1").fetchone()==(len(m.EXT_YT_CHANNELS),)
 now=int(time.time());m.external_yt_save(sid,entries,requested,now)
 with m.db() as c:assert not c.execute("SELECT 1 FROM external_entries WHERE provider='youtube'").fetchone()
 with m.external_yt_db() as c:assert c.execute('SELECT baseline FROM external_entries').fetchone()==(1,)
 assert m.video_rows({'q':['АРИЗОНА']})[1]==1 and m.external_yt_counts()[sid]==1
 m.video_change('youtube',ids[0],1,'review','editor-note')
 with m.db() as c:assert not c.execute("SELECT 1 FROM video_review WHERE provider='youtube'").fetchone()
 with m.external_yt_db() as c:assert c.execute('SELECT note FROM video_review').fetchone()==('editor-note',)
 m.external_yt_save(sid,[],requested,now+1)
 assert m.video_rows({})[1]==0
 m.external_yt_save(sid,entries,requested,now+2)
 m.external_yt_purge(now+2+28*86400+1)
 assert m.video_rows({})[1]==0
 with m.external_yt_db() as c:assert c.execute('SELECT count(*) FROM external_entries').fetchone()==(0,)
 # Reserve three budget units per poll; cap at 2499 with no partial request.
 for i in range(833):assert m.external_yt_reserve(now+i)==0
 assert m.external_yt_reserve(now+833)==now+86400
 print('PASS 23 channels gated, API fixture, private exclusion, separate cache, deletion/TTL, quota')
 m.external_yt_save(sid,entries,requested,now+4)
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  r=urllib.request.urlopen(urllib.request.Request(base+'/?page=external&view=publications&platform=youtube',headers=auth));body=r.read().decode()
  assert 'Включить YouTube' in body and 'a'*39 not in body and 'youtube.com/watch?v='+ids[0] in body
  r=urllib.request.urlopen(urllib.request.Request(base+'/?page=video',headers=auth));assert 'Аризона обновление' in r.read().decode()
  r=urllib.request.urlopen(urllib.request.Request(base+'/healthz',headers={'Host':'127.0.0.1:8788'}));j=json.loads(r.read())
  assert j['video_total']==1 and sum(v['count'] for v in j['external'] if v['id']==sid)==1
  print('PASS actual authenticated external/video pages and health counts, key non-disclosure')
 finally:server.shutdown();server.server_close();th.join()
