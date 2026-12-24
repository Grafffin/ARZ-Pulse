import importlib.util,sys,types,tempfile,pathlib,shutil,time
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'youtube-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_yt_enable(True);now=int(time.time())
 with m.external_yt_db() as c:c.executemany("UPDATE channel_discovery SET next_due=? WHERE candidate=?",[(now+86400,n) for n in (*m.EXT_YT_DISCOVERY,*m.EXT_YT_BATCH_CANDIDATES) if n not in m.EXT_YT_WAVE9])
 existing=set(m.EXT_YT_CHANNELS)
 ids={'FOZEROV':'UCa79LlsC_s8TXXoFwCoPN7w','Ися — альтернативный пример':'UC'+'z'*22}
 by_video={v:ids[n] for n,(_,v) in m.EXT_YT_WAVE9.items()};calls=[]
 def req(method,params,key):
  calls.append(method)
  if method=='videos':return [dict(id=v,snippet=dict(channelId=by_video[v],title='Arizona RP'),status=dict(privacyStatus='public')) for v in params['id'].split(',')]
  assert method=='channels';return [dict(id=v,snippet=dict(title='fixture'),contentDetails=dict(relatedPlaylists=dict(uploads='UU'+v[2:]))) for v in params['id'].split(',')]
 m.external_yt_request=req
 assert m.external_yt_discovery_tick(now) and calls==['videos','channels']
 out={r[0]:(r[1],r[2]) for r in m.external_yt_discovery_rows()}
 for n in ids:assert out[n]==('already_monitored' if n=='FOZEROV' else 'resolved',ids[n])
 assert set(m.EXT_YT_CHANNELS)==existing and len(existing)==71
 with m.db() as c:assert c.execute("SELECT COUNT(*) FROM youtube_calls").fetchone()==(2,)
 print('PASS two research-only recent/historical public evidence candidates in one bounded 2-unit batch, unchanged activation')
