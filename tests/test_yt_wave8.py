import importlib.util,sys,types,tempfile,pathlib,shutil,time
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'youtube-api.key';key.write_text('a'*32);key.chmod(0o600)
 m.external_yt_enable(True);now=int(time.time())
 with m.external_yt_db() as c:c.executemany("UPDATE channel_discovery SET next_due=? WHERE candidate=?",[(now+86400,n) for n in (*m.EXT_YT_DISCOVERY,*m.EXT_YT_BATCH_CANDIDATES) if n not in m.EXT_YT_WAVE8])
 existing=set(m.EXT_YT_CHANNELS)
 ids={'SAM THE ЖTA':'UCaFX4qLyWd5g36nqnQZC3dw','SC MASON':'UCci6Co7lyyuC2f-QfCn1bJg','QUINCY NEY':'UC'+'a'*22,'КАТАЛИНА':'UC1JWn8yCrQOeJL9VCihrKQg','Ися':'UC'+'b'*22}
 by_video={v:ids[n] for n,(method,v) in m.EXT_YT_WAVE8.items() if method=='video'}
 calls=[]
 def req(method,params,key):
  calls.append((method,params))
  if method=='videos':return [dict(id=v,snippet=dict(channelId=by_video[v],channelTitle='fixture',title='Arizona RP'),status=dict(privacyStatus='public')) for v in params['id'].split(',')]
  assert method=='channels'
  return [dict(id=v,snippet=dict(title='fixture'),contentDetails=dict(relatedPlaylists=dict(uploads='UU'+v[2:]))) for v in params['id'].split(',')]
 m.external_yt_request=req
 assert m.external_yt_discovery_tick(now)
 assert [x[0] for x in calls]==['videos','channels']
 with m.external_yt_db() as c:
  rows={a:(b,v) for a,b,v in c.execute("SELECT candidate,status,channel_id FROM channel_discovery") if a in m.EXT_YT_WAVE8}
 assert len(rows)==5 and all(v[0]==('already_monitored' if n in m.EXT_YT_WAVE8_CHANNELS.values() else 'resolved') for n,v in rows.items()),rows
 assert set(m.EXT_YT_CHANNELS)==existing
 with m.db() as c:assert c.execute("SELECT count(*) FROM external_sources WHERE id LIKE 'youtube.%' AND enabled=1").fetchone()==(len(existing),)
 print('PASS 5 research-only candidates, two batched API steps, no activation or changed channel plan')
