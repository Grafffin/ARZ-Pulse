import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse,json,sqlite3,datetime
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time())
 date=datetime.datetime.fromtimestamp(now-86400,datetime.timezone.utc).strftime('%Y-%m-%d')
 def entry(t,title,when=date):return (t,title,'https://forum.arizona-rp.com/threads/'+t+'/',when,'Drake · Аукционная тема · Открыта')
 m.external_save('forum.3767',[entry('111','Аукцион отеля Drake'),entry('222','Событие без темы'),entry('333','Аукцион отеля Drake','')],{},now);m.editorial_reconcile(now)
 ykey=m.DATA/'youtube-api.key';ykey.write_text('a'*32);ykey.chmod(0o600);m.external_yt_enable(True);channel=next(iter(m.EXT_YT_CHANNELS))
 def v(i,title,stamp=date):
  ident='V'+str(i).zfill(10);return (ident,title,'https://www.youtube.com/watch?v='+ident,stamp,'Аризона')
 entries=[v(1,'Arizona RP Drake: аукцион отеля <script>X</script>'),v(2,'Arizona RP: аукцион отеля'),v(3,'Arizona RP Tucson: аукцион отеля'),v(4,'Black Russia: аукцион отеля'),v(5,'Arizona RP: дом'),v(6,'Arizona RP Drake: аукцион отеля','2020-01-01'),v(7,'Arizona RP Drake: аукцион отеля'),v(8,'Arizona RP Drake: аукцион отеля'),v(9,'Arizona RP Drake: аукцион отеля'),v(10,'Arizona RP Drake: аукцион отеля',''),v(11,'Arizona RP Drake: аукцион бизнеса')]
 m.external_yt_save('youtube.'+channel,entries,[x[0] for x in entries],now)
 m.video_change('youtube',entries[6][0],1,'discarded')
 with m.external_yt_db() as y:
  y.execute('UPDATE external_entries SET url=? WHERE remote_id=?',('https://bad.example/x',entries[7][0]));y.execute('UPDATE external_entries SET last_seen=? WHERE remote_id=?',(now-m.EXT_YT_TTL-10,entries[8][0]))
 vid='a'*32;rurl='https://rutube.ru/video/'+vid+'/'
 m.external_save('rutube.51080761',[(vid,'Arizona RP Drake: аукцион отеля',rurl,date,'Аризона')],{},now)
 # Reject all raw content, notes, manifest access; allow evidence metadata.
 realdb=m.db
 def guarded():
  c=realdb()
  # ATTACH can use different database names, deny restricted columns across schemas.
  c.set_authorizer(lambda action,table,col,*_:sqlite3.SQLITE_DENY if action==sqlite3.SQLITE_READ and (table=='attachments' or table=='messages' or (table=='video_review' and col in ('note','manifest'))) else sqlite3.SQLITE_OK)
  return c
 m.db=guarded
 context=m.editorial_context_video('forum:111',1)
 assert {x['id'] for x in context['candidates']}=={entries[0][0],entries[1][0],vid},context
 assert context['candidates'][0]['id']==entries[0][0]
 assert context['candidates'][0]['server_label_match'] and not context['independent_confirmation']
 assert m.editorial_context_video('forum:222',1)['reason']=='no_gameplay_topic'
 assert m.editorial_context_video('forum:333',1)['reason']=='event_date_unknown'
 from panel_ui import editorial_video_context_html
 page=editorial_video_context_html(context);assert '&lt;script&gt;' in page and '<script>X</script>' not in page and 'В очередь видео' in page
 pathlib.Path('video-context-fixture.html').write_text(page,encoding='utf-8')
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 path='/editorial-video-context?id=forum%3A111&revision=1'
 def req(path,headers,code):
  try:
   with urllib.request.urlopen(urllib.request.Request(base+path,headers=headers)) as r:assert r.status==code;return r.read().decode()
  except urllib.error.HTTPError as e:assert e.code==code,(e.code,code);return ''
 try:
  req(path,{},401);assert 'Кандидаты, не подтверждение' in req(path,auth,200)
  assert len(json.loads(req(path+'&format=json',auth,200))['candidates'])==3
  # Add 2500 synthetic unrelated current video titles to measure bounded local query.
  with m.external_yt_db() as y:
   cols=[r[1] for r in y.execute('PRAGMA table_info(external_entries)')]
   template=dict(zip(cols,y.execute('SELECT * FROM external_entries WHERE remote_id=?',(entries[0][0],)).fetchone()))
   rows=[]
   for i in range(2500):
    remote='B'+str(i).zfill(10)
    r={**template,'remote_id':remote,'url':'https://www.youtube.com/watch?v='+remote,'title':'Arizona RP: обычный фарм транспорта '+str(i),'published_label':date,'last_seen':now}
    rows.append([r[k] for k in cols])
   y.executemany('INSERT INTO external_entries('+','.join(cols)+') VALUES('+','.join('?'*len(cols))+')',rows)
  start=time.perf_counter();p2=m.editorial_context_video('forum:111',1);elapsed=(time.perf_counter()-start)*1000
  assert p2['scanned']>=2500 and {x['id'] for x in p2['candidates']}=={entries[0][0],entries[1][0],vid}
  print('SYNTHETIC bounded video scan:',p2['scanned'],'rows,',round(elapsed,2),'ms, same 3 candidates')
  req(path+'&revision=1',auth,400)
  req('/editorial-video-context?id=forum%3A111&revision=2',auth,409)
  with m.db() as c:c.execute("INSERT OR REPLACE INTO editorial_dirty VALUES('forum:111',?)",(now,))
  req(path,auth,409)
 finally:server.shutdown();server.server_close();th.join()
 print('PASS video context strict topic/server/date, other game, invalid URL, stale, discarded, no raw reads, GET auth, no automatic linking')
