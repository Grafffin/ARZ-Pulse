import importlib.util,sys,types,tempfile,pathlib,shutil,time
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 k=m.DATA/'youtube-api.key';k.write_text('a'*32);k.chmod(0o600);m.capacity=lambda:True
 now=int(time.time())
 m.external_yt_enable(True)
 assert len(m.EXT_YT_CHANNELS)==62 and len(m.EXT_YT_WAVE2)==11
 with m.external_yt_db() as c:
  c.executemany("UPDATE channel_discovery SET next_due=? WHERE candidate=?",[(now+86400,n) for n in (*m.EXT_YT_DISCOVERY,*m.EXT_YT_BATCH_CANDIDATES) if n not in m.EXT_YT_WAVE2])
 vids=[v for method,v in m.EXT_YT_WAVE2.values() if method=='video']
 existing=next(iter(m.EXT_YT_CHANNELS));new='UC'+'a'*22
 calls=[]
 def req(method,params,key):
  calls.append((method,params))
  if method=='videos':
   assert set(params['id'].split(','))==set(vids)
   return [dict(id=vids[0],snippet=dict(channelId=existing,title='ARIZONA RP',description='DO NOT KEEP'),status=dict(privacyStatus='public')),
    dict(id=vids[1],snippet=dict(channelId=new,title='Аризона РП'),status=dict(privacyStatus='public')),
    dict(id=vids[2],snippet=dict(channelId='UC'+'b'*22,title='Other game'),status=dict(privacyStatus='public'))]
  assert method=='channels'
  return [dict(id=i,snippet=dict(title='Fixture Channel'),contentDetails=dict(relatedPlaylists=dict(uploads='UU'+'a'*22))) for i in params['id'].split(',')]
 m.external_yt_request=req
 assert m.external_yt_discovery_tick(now) and len(calls)==2
 with m.db() as c:
  assert c.execute('SELECT count(*) FROM youtube_calls').fetchone()==(2,)
  assert c.execute("SELECT count(*) FROM external_sources WHERE id LIKE 'youtube.%' AND enabled=1").fetchone()==(len(m.EXT_YT_CHANNELS),)
 statuses={x[0]:x[1] for x in m.external_yt_discovery_rows()}
 assert statuses['OSTAP']=='already_monitored' and statuses['Katsu Babetape']=='resolved' and statuses['Baron Koron']=='topic_unverified'
 assert statuses['Mau Damiano']=='already_monitored' and statuses['Venni']=='already_monitored'
 assert not m.external_yt_discovery_tick(now+1)
 assert 'DO NOT KEEP' not in repr(m.external_yt_discovery_rows())
 # Error only retries wave2; global cooldown for quota/rate and no automatic source activation.
 with m.external_yt_db() as c:c.execute("UPDATE channel_discovery SET next_due=? WHERE candidate='OSTAP'",(now,))
 m.external_yt_request=lambda *args:(_ for _ in ()).throw(RuntimeError('HTTP 429'))
 assert m.external_yt_discovery_tick(now+2)
 with m.db() as c:assert c.execute('SELECT cooldown FROM youtube_budget').fetchone()[0]>=now+21600
 assert not m.external_yt_discovery_tick(now+3)
 m.external_yt_purge(now+m.EXT_YT_TTL+1)
 assert not any(x[2] for x in m.external_yt_discovery_rows())
 print('PASS 11 candidate batch, two reserved units, public topic validation, exact dedup, no automatic activation, quota cooldown, TTL')
