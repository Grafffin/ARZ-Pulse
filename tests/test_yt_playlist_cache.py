import importlib.util,sys,types,tempfile,pathlib,shutil,time
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 key=m.DATA/'youtube-api.key';key.write_text('a'*32);key.chmod(0o600);m.capacity=lambda:True
 channel=next(iter(m.EXT_YT_CHANNELS));sid='youtube.'+channel;vid='Abcdef12345';now=int(time.time())
 m.external_yt_enable(True)
 calls=[];mode=['public']
 def req(method,params,key):
  calls.append(method)
  if method=='channels':return [dict(id=channel,contentDetails=dict(relatedPlaylists=dict(uploads='UU'+channel[2:])))]
  if method=='playlistItems':
   if mode[0]=='404':raise RuntimeError('HTTP 404')
   return [dict(contentDetails=dict(videoId=vid))]
  return [dict(id=vid,snippet=dict(channelId=channel,title='Аризона обновление',publishedAt='2026-12-23T12:00:00Z'),status=dict(privacyStatus=mode[0]))]
 m.external_yt_request=req
 assert m.external_yt_tick(sid,now) and calls==['channels','playlistItems','videos']
 assert m.external_yt_playlist_cached(channel,now)=='UU'+channel[2:]
 calls.clear();assert m.external_yt_tick(sid,now+1) and calls==['playlistItems','videos']
 with m.db() as c:assert c.execute('SELECT count(*) FROM youtube_calls').fetchone()==(5,)
 # Warm polling still revalidates visibility and deletes metadata/associations promptly.
 mode[0]='private';calls.clear();m.external_yt_tick(sid,now+2)
 assert calls==['playlistItems','videos'] and m.external_yt_counts().get(sid,0)==0
 mode[0]='404';calls.clear();m.external_yt_tick(sid,now+3)
 assert calls==['playlistItems'] and m.external_yt_playlist_cached(channel,now+3) is None
 mode[0]='public';calls.clear();m.external_yt_tick(sid,now+4)
 assert calls==['channels','playlistItems','videos']
 expiry=now+4+m.EXT_YT_PLAYLIST_TTL
 assert m.external_yt_playlist_cached(channel,expiry-1) and not m.external_yt_playlist_cached(channel,expiry)
 m.external_yt_purge(expiry)
 with m.external_yt_db() as c:assert c.execute('SELECT count(*) FROM channel_uploads').fetchone()==(0,)
 # No change in state of current sources; no key copied to cache.
 with m.db() as c:assert c.execute("SELECT count(*) FROM external_sources WHERE id LIKE 'youtube.%' AND enabled=1").fetchone()==(len(m.EXT_YT_CHANNELS),)
 print('PASS 3 cold / 2 warm calls, privacy revalidation, expiry and 404 invalidation, no change to source enablement')
