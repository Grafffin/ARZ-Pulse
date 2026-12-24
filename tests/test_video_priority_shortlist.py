import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,base64,threading,urllib.request,urllib.error
from panel_ui import video_priority_table
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'youtube-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_yt_enable(True);now=int(time.time())
 channels=list(m.EXT_YT_CHANNELS)
 def date(age):return datetime.datetime.fromtimestamp(now-age,datetime.timezone.utc).isoformat()
 def ent(i,title,age=60,flags='Аризона'):
  ident=f'P{i:010d}';return (ident,title,'https://www.youtube.com/watch?v='+ident,date(age),flags)
 def save(ch,items,refs=None,stamp=now):
  return m.external_yt_save('youtube.'+ch,items,[x[0] for x in items],stamp,refs)
 a=ent(1,'Arizona RP новые правила <script>');b=ent(2,'Arizona RP аукцион бизнес');dup=ent(3,'Arizona RP аукцион бизнес',100)
 other=ent(4,'Rodina RP аукцион');unknown=ent(5,'Бизнес аукцион');arch=ent(6,'Arizona RP аукцион',8*86400)
 ignored=ent(7,'Arizona RP аукцион транспорт');plain=ent(8,'Arizona RP прохождение');live=ent(9,'Arizona RP аукцион',60,'Аризона · трансляция/премьера')
 reviewed=ent(10,'Arizona RP экономика');stale=ent(11,'Arizona RP аукцион');paused=ent(12,'Arizona RP аукцион')
 save(channels[0],[a,plain]);save(channels[1],[b,dup,other,unknown,arch,ignored,live,reviewed],{b[0]:[('123','456')]})
 save(channels[2],[stale],stamp=now-m.EXT_YT_TTL-10);save(channels[3],[paused]);m.video_change('youtube',ignored[0],1,'discarded');m.video_change('youtube',reviewed[0],1,'reviewed')
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id=?",('youtube.'+channels[3],))
 before=m.video_priority_shortlist(now)
 assert [x['id'] for x in before['items']]==[b[0],a[0],plain[0]],before
 assert before['candidates']==4 and before['groups']==3 and before['items'][0]['same_title_count']==2
 assert before['items'][0]['forum_ref'] and before['items'][1]['official'] and all(x['rights']=='not_established' and not x['independent_confirmation'] for x in before['items'])
 h=video_priority_table(before);assert '&lt;script&gt;' in h and '<script>' not in h and 'Нужен разрешённый исходник' in h
 # A changed revision invalidates the historical citation, but preserves the regular inbox.
 save(channels[1],[(b[0],'Arizona RP изменённый аукцион бизнес',*b[2:])])
 assert not next(x for x in m.video_priority_shortlist(now)['items'] if x['id']==b[0])['forum_ref']
 # No rights inferred; a current authorized manifest removes a video from shortlist.
 import json
 manifest=json.dumps(dict(version='0.1',rights='owner',input_sha256='a'*64,duration=30,candidates=[dict(id=1,start=3,end=20,topics=['аукцион'],low_confidence=False)]))
 m.video_change('youtube',b[0],2,'review',manifest=manifest)
 assert b[0] not in [x['id'] for x in m.video_priority_shortlist(now)['items']]
 assert m.video_rows({'q':[b[0]]})[1]==1
 # Entry point requires auth and gives a direct link to existing review card.
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port)+'/?page=video'
 try:
  try:urllib.request.urlopen(base);raise AssertionError('auth')
  except urllib.error.HTTPError as e:assert e.code==401
  auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
  with urllib.request.urlopen(urllib.request.Request(base,headers=auth)) as r:assert 'Видео · приоритет редактора' in r.read().decode()
 finally:server.shutdown();server.server_close();th.join()
 print('PASS 7d explicit public metadata, current citation revision, official source, grouped title, paused/stale/live exclusion, manifest and review, escaped HTML, auth; no API')
