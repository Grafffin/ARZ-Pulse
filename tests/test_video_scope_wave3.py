import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 titles=[('ЛУЧШИЙ СТАРТ в GTA 5 RP (RMRP)','other'),('Majestic RP','other'),('Гранд Мобайл','other'),('Родина РП','other'),
 ('Arizona RP vs RMRP','arizona'),('НА АРИЗОНЕ','arizona'),('#arizonarp','arizona'),('Фарм 10кк','unknown'),('Родина моей семьи','unknown')]
 for title,state in titles:assert m.video_game_scope(title)==state,(title,m.video_game_scope(title))
 key=m.DATA/'youtube-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_yt_enable(True)
 now=int(time.time());channel=next(iter(m.EXT_YT_CHANNELS));sid='youtube.'+channel;ids=['Abcdef12345','Xbcdef12345','Ybcdef12345'];pub=datetime.datetime.fromtimestamp(now,datetime.timezone.utc).isoformat()
 def get(method,params,key):
  if method=='channels':return [dict(id=channel,contentDetails=dict(relatedPlaylists=dict(uploads='UU'+channel[2:])))]
  if method=='playlistItems':return [dict(contentDetails=dict(videoId=i)) for i in ids]
  return [dict(id=i,snippet=dict(channelId=channel,title=t,publishedAt=pub),status=dict(privacyStatus='public')) for i,t in zip(ids,[titles[0][0],titles[4][0],titles[7][0]])]
 entries,requested=m.external_yt_collect(channel,'fixture',get);assert len(entries)==2 and len(requested)==3
 assert entries[0][0]==ids[1] and entries[1][0]==ids[2]
 # User has old historical metadata showing an unrelated title: hide in view, not mutate by rendering.
 m.external_yt_save(sid,[*entries,(ids[0],titles[0][0],'https://www.youtube.com/watch?v='+ids[0],pub,'Проверить игру')],ids,now)
 assert m.video_rows({})[1]==2 and m.external_yt_counts()[sid]==3
 rr={'results':[dict(author=dict(id=51080761),id=letter*32,title=t,publication_ts=pub) for letter,t in zip('abc',[titles[0][0],titles[4][0],titles[7][0]])]}
 assert len(m.external_parse_rutube(json.dumps(rr).encode(),'51080761'))==2
 assert len(m.EXT_YT_CHANNELS)==70 and len(m.EXT_YT_WAVE3)==6
 with m.external_yt_db() as c:c.executemany("UPDATE channel_discovery SET next_due=? WHERE candidate=?",[(now+86400,n) for n in (*m.EXT_YT_DISCOVERY,*m.EXT_YT_BATCH_CANDIDATES) if n not in m.EXT_YT_WAVE3])
 vids=[v for method,v in m.EXT_YT_WAVE3.values()];calls=[];existing=next(iter(m.EXT_YT_CHANNELS));new='UC'+'z'*22
 def req(method,params,key):
  calls.append(method)
  if method=='videos':
   assert set(params['id'].split(','))==set(vids)
   return [dict(id=vids[0],snippet=dict(channelId=existing,title='ARIZONA RP'),status=dict(privacyStatus='public')),
    dict(id=vids[1],snippet=dict(channelId=new,title='Аризона РП'),status=dict(privacyStatus='public')),
    dict(id=vids[2],snippet=dict(channelId='UC'+'b'*22,title='RMRP'),status=dict(privacyStatus='public'))]
  return [dict(id=i,snippet=dict(title='Fixture Channel'),contentDetails=dict(relatedPlaylists=dict(uploads='UU'+'a'*22))) for i in params['id'].split(',')]
 m.external_yt_request=req
 assert m.external_yt_discovery_tick(now) and calls==['videos','channels']
 states={x[0]:x[1] for x in m.external_yt_discovery_rows()}
 assert states['ROMERO']=='already_monitored' and states['HitOk']=='resolved' and states['Richi']=='topic_unverified'
 with m.db() as c:
  assert c.execute('SELECT count(*) FROM youtube_calls').fetchone()==(2,)
  assert c.execute("SELECT count(*) FROM external_sources WHERE id LIKE 'youtube.%' AND enabled=1").fetchone()==(len(m.EXT_YT_CHANNELS),)
 print('PASS explicit other-game filtering in YouTube and RUTUBE/view, unknown/Arizona comparison retained, wave3 two calls, no auto activation')
