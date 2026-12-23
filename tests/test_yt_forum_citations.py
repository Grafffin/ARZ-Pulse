import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse,json,sqlite3
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 for fname in ('forum-api.key','youtube-api.key'):
  key=m.DATA/fname;key.write_text('a'*32);key.chmod(0o600)
 m.external_forum_enable(True);m.external_yt_enable(True)
 now=int(time.time());root='https://forum.arizona-rp.com/threads/'
 m.external_save('forum.3767',[('111','Фиктивная тема без тегов',root+'111/','2026-12-23','Drake · Аукционная тема · Открыта')],{},now)
 m.external_save('forum.results',[('700','Фиктивная тема без тегов',root+'111/post-700','2026-12-23','Drake · Аукцион завершён')],{},now);m.editorial_reconcile(now)
 channel=next(iter(m.EXT_YT_CHANNELS));sid='youtube.'+channel;vids=['Abcdef12345','Bbcdef12345','Cbcdef12345','Dbcdef12345','Ebcdef12345','Fbcdef12345','Gbcdef12345']
 secret='FIXTURE_RAW_DESCRIPTION_NOT_STORED'
 values=[('Видео о событии',root+'111/post-700 '+secret,'public'),('Видео без тегов',root+'slug.111/page-2#post-888','public'),('Аризона новости',root+'111/post-700','private'),('Аризона новости',root+'112/post-700','public'),('GTA 5 RP Majestic',root+'111/post-700','public'),('Аризона новости',None,'public'),('Аризона новости','https://evil.example/?url='+root+'111/post-700','public')]
 calls=[]
 def req(method,params,key):
  calls.append((method,params))
  if method=='channels':return [dict(id=channel,contentDetails=dict(relatedPlaylists=dict(uploads='UU'+channel[2:])))]
  if method=='playlistItems':return [dict(contentDetails=dict(videoId=i)) for i in vids]
  assert 'description' in params['fields']
  rows=[]
  for ident,(title,desc,privacy) in zip(vids,values):
   sn=dict(channelId=channel,title=title,publishedAt='2026-12-23T12:00:00Z')
   if desc is not None:sn['description']=desc
   rows.append(dict(id=ident,snippet=sn,status=dict(privacyStatus=privacy)))
  return rows
 # Added description field allows only a bounded larger response; other requests stay at 1 MiB.
 original_opener=m.urllib.request.build_opener
 class FakeResponse:
  def __init__(self,length):self.length=length
  def __enter__(self):return self
  def __exit__(self,*_):return False
  def read(self,n):return (b'{"items":[]}'+b' '*(self.length-12))[:n]
 class FakeOpener:
  def __init__(self,length):self.length=length
  def open(self,*_,**kwargs):return FakeResponse(self.length)
 m.urllib.request.build_opener=lambda *_:FakeOpener(m.EXT_LIMIT+5000)
 assert m.external_yt_request('videos',{'fields':'items(snippet(title,description))'},'a'*32)==[]
 try:m.external_yt_request('videos',{'fields':'items(id)'},'a'*32);raise AssertionError('cap')
 except ValueError as exc:assert str(exc)=='yt_response_size'
 m.urllib.request.build_opener=lambda *_:FakeOpener(2*m.EXT_LIMIT+5000)
 try:m.external_yt_request('videos',{'fields':'items(snippet(title,description))'},'a'*32);raise AssertionError('cap')
 except ValueError as exc:assert str(exc)=='yt_response_size'
 m.urllib.request.build_opener=original_opener
 m.external_yt_request=req
 assert m.external_yt_tick(sid,now) and [x[0] for x in calls]==['channels','playlistItems','videos']
 with m.db() as c:assert c.execute('SELECT count(*) FROM youtube_calls').fetchone()==(3,)
 with m.external_yt_db() as c:
  refs=c.execute('SELECT video_id,thread_id,post_id FROM youtube_forum_citations ORDER BY video_id').fetchall()
  assert refs==[(vids[0],'111','700'),(vids[1],'111','888'),(vids[3],'112','700')],refs
  assert dict(c.execute('SELECT state,count(*) FROM youtube_description_check GROUP BY state'))=={'absent':1,'ok':4}
  assert secret not in '\n'.join(c.iterdump())
 res=m.editorial_context_video('forum:111',1,now+1)
 assert [x['id'] for x in res['exact_references']]==vids[:2],res
 assert res['exact_references'][0]['known_post_ids']==['700'] and res['exact_references'][1]['known_post_ids']==[]
 assert m.youtube_citation_stats(now+1)==dict(checked=4,description_absent=1,videos=5,citations=3,with_links=3)
 assert secret not in repr(res) and not res['independent_confirmation']
 from panel_ui import editorial_video_context_html
 h=editorial_video_context_html(res);assert 'Прямые ссылки в описаниях YouTube' in h and secret not in h
 pathlib.Path('yt-forum-citation-fixture.html').write_text(h,encoding='utf-8')
 # Removing an exact reference from description clears it, metadata unchanged.
 values[0]=(values[0][0],'Изменённое описание', 'public');calls.clear();m.external_yt_tick(sid,now+2)
 assert [x[0] for x in calls]==['playlistItems','videos']
 assert [x['id'] for x in m.editorial_context_video('forum:111',1,now+3)['exact_references']]==[vids[1]]
 # Pausing a channel hides its evidence and privacy flip removes it physically.
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id=?",(sid,))
 assert not m.editorial_context_video('forum:111',1,now+3)['exact_references']
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id=?",(sid,))
 values[1]=(values[1][0],values[1][1],'private');m.external_yt_tick(sid,now+4)
 with m.external_yt_db() as c:assert not c.execute("SELECT 1 FROM youtube_forum_citations WHERE video_id=?",(vids[1],)).fetchone()
 with m.external_yt_db() as c:
  c.execute("UPDATE youtube_forum_citations SET checked=?",(now-m.EXT_YT_TTL-10,))
 m.external_yt_purge(now+5)
 with m.external_yt_db() as c:assert c.execute("SELECT count(*) FROM youtube_forum_citations").fetchone()==(0,)
 # Authorized route and health only aggregate counts, no body.
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  try:urllib.request.urlopen(base+'/editorial-video-context?id=forum%3A111&revision=1');raise AssertionError('auth')
  except urllib.error.HTTPError as e:assert e.code==401
  with urllib.request.urlopen(urllib.request.Request(base+'/editorial-video-context?id=forum%3A111&revision=1&format=json',headers=auth)) as r:assert secret not in r.read().decode()
  with urllib.request.urlopen(urllib.request.Request(base+'/?page=video',headers=auth)) as r:assert 'YouTube · ссылки на форум из публичных описаний' in r.read().decode()
  with urllib.request.urlopen(urllib.request.Request(base+'/healthz',headers={'Host':'127.0.0.1:8788'})) as r:
   j=json.load(r);assert j['youtube_forum_citations']==0 and 'ok' in j['youtube_description_checks']
 finally:server.shutdown();server.server_close();th.join()
 print('PASS same 3/2 quota calls, public-only extraction, wrong game/domain, known post vs thread, edit/paused/private/TTL, no raw description export or persistence, auth and health')
