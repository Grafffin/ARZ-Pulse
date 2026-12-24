import importlib.util,sys,types,tempfile,pathlib,shutil,time
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'youtube-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_yt_enable(True);now=int(time.time())
 assert len(m.EXT_YT_CHANNELS)==71 and len(m.EXT_YT_WAVE7)==6
 with m.external_yt_db() as c:c.executemany("UPDATE channel_discovery SET next_due=? WHERE candidate=?",[(now+86400,n) for n in (*m.EXT_YT_DISCOVERY,*m.EXT_YT_BATCH_CANDIDATES) if n not in m.EXT_YT_WAVE7])
 vids={v[1]:'UC'+k*22 for k,v in zip('pqrstu',m.EXT_YT_WAVE7.values())};calls=[]
 def req(method,params,key):
  calls.append(method)
  if method=='videos':
   assert set(params['id'].split(','))==set(vids)
   return [dict(id=vid,snippet=dict(channelId=cid,title='Arizona RP — игровой материал'),status=dict(privacyStatus='public')) for vid,cid in vids.items()]
  assert method=='channels' and set(params['id'].split(','))==set(vids.values())
  return [dict(id=i,snippet=dict(title='Fixture channel'),contentDetails=dict(relatedPlaylists=dict(uploads='UU'+i[2:]))) for i in vids.values()]
 m.external_yt_request=req
 assert m.external_yt_discovery_tick(now) and calls==['videos','channels']
 out={r[0]:(r[1],r[2]) for r in m.external_yt_discovery_rows()}
 for label,(_,vid) in m.EXT_YT_WAVE7.items():assert out[label]==('resolved',vids[vid])
 with m.db() as c:
  assert c.execute("SELECT COUNT(*) FROM external_sources WHERE id LIKE 'youtube.%' AND enabled=1").fetchone()==(71,)
  assert c.execute("SELECT COUNT(*) FROM youtube_calls").fetchone()==(2,)
 assert not m.external_yt_discovery_tick(now+1)
 print('PASS six recent public evidence candidates in one normal 2-unit batch, unchanged activation and quota')
