import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['semantic']=types.SimpleNamespace(status='fixture',vectors=lambda *args:{})
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 import radar
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(time.time());text='Обновление патч экономики рынок цены аукцион отеля изменился Drake'
 p=-1001234567890
 def seed(peer,handle,policy,broadcast=1):
  item=dict(id='tg:'+handle,platform='tg',handle=handle,url='https://t.me/'+handle,status='active_verified',ingest_mode=policy)
  with m.db() as c:
   c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(handle,peer,now))
   c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,?)",(peer,handle,broadcast))
   c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)))
 seed(p,'public_channel','public_posts_only')
 seed(p-1,'second_channel','public_posts_only')
 seed(p-2,'other_channel','public_posts_only')
 seed(p-3,'private_channel','public_posts_only',0)
 seed(p-4,'manual_channel','manual')
 with m.db() as c:
  c.execute('CREATE TABLE image_ocr(path TEXT PRIMARY KEY,text TEXT)')
  c.executemany("INSERT INTO messages VALUES(?,?,?,?,0)",[(p,1,now,text),(p-1,2,now-1,'  '+text.upper()+'  '),(p-2,3,now-2,text.replace('Drake','Phoenix')),(p,4,now-8*3600,text+' другая дата'),(p-3,5,now,'PRIVATE_FIXTURE_SECRET '+text),(p-4,6,now,'MANUAL_FIXTURE_SECRET '+text),(p,7,now-2,text+' удалено')])
  c.execute("INSERT INTO message_lifecycle(chat,id,deleted) VALUES(?,7,1)",(p,))
 radar.run(m.db,m.editorial_public_tg_peers,['Drake','Phoenix'])
 with m.db() as c:
  rows=c.execute("SELECT score,summary,members,distinct_texts,copy_count,channel_count FROM radar_events").fetchall()
  assert len(rows)==3,rows
  group=next(r for r in rows if r[4]==1)
  assert group[0]==radar.classify(text,0)[0] and group[3:]==(1,1,2),group
  assert 'PRIVATE_FIXTURE_SECRET' not in repr(rows) and 'MANUAL_FIXTURE_SECRET' not in repr(rows)
  assert all([p,7] not in json.loads(r[2]) for r in rows)
 # A group with a removed channel must not appear even before background rebuild.
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  try:urllib.request.urlopen(base+'/?page=radar');raise AssertionError('auth')
  except urllib.error.HTTPError as e:assert e.code==401
  with urllib.request.urlopen(urllib.request.Request(base+'/?page=radar',headers=auth)) as r:
   html=r.read().decode();assert 'совпадающих копий 1' in html and 'PRIVATE_FIXTURE_SECRET' not in html and 'MANUAL_FIXTURE_SECRET' not in html
  pathlib.Path('radar-copy-quality-fixture.html').write_text(html,encoding='utf-8')
  with urllib.request.urlopen(urllib.request.Request(base+'/healthz',headers={'Host':'127.0.0.1:8788'})) as r:
   h=json.load(r);assert h['radar_copy_stats']['copy_groups']==1 and h['radar_copy_stats']['copies']==1 and h['radar_copy_stats']['groups']==3
  with m.db() as c:c.execute("INSERT INTO removed_sources VALUES('second_channel')")
  with urllib.request.urlopen(urllib.request.Request(base+'/?page=radar',headers=auth)) as r:assert 'совпадающих копий 1' not in r.read().decode()
 finally:server.shutdown();server.server_close();th.join()
 # Policy race during inference: no stale group including the removed peer.
 def race(candidates,db):
  with db() as c:c.execute("INSERT INTO removed_sources VALUES('public_channel')")
  return {}
 radar.semantic.vectors=race;radar.run(m.db,m.editorial_public_tg_peers,['Drake','Phoenix'])
 with m.db() as c:
  assert all(all(x[0]!=p for x in json.loads(r[0])) for r in c.execute('SELECT members FROM radar_events'))
 # Mixed server wording never merges via initially unspecified lead.
 common='Новый патч и обновление экономики, рынок цены и крафт, аукцион отеля'
 rows=[(1,1,now,common,60,'Обновления, Экономика'),(2,2,now-1,common+' Drake',60,'Обновления, Экономика'),(3,3,now-2,common+' Phoenix',60,'Обновления, Экономика')]
 assert len(radar.group_candidates(rows,{},['Drake','Phoenix']))==2
 print('PASS copy score unchanged, distinct sources not proof, conflicting server and age separation, private/removed/deleted gates, race and HTTP auth')
