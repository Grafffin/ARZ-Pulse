import importlib.util,sys,types,tempfile,pathlib,shutil,time,json,datetime,base64,threading,urllib.request,urllib.error
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time())
 def date(offset):return datetime.datetime.fromtimestamp(now-offset,datetime.timezone.utc).isoformat()
 auction='forum.3767';complaint=next(k for k,v in m.EXT_FORUM_CONFIG.items() if v['kind']=='complaint' and v['server']=='Drake')
 assert m.forum_detail_exact_band(date(1800),now)=='two_hours'
 assert m.forum_detail_exact_band(date(4*3600),now)=='six_hours'
 assert m.forum_detail_exact_band(date(8*3600),now)=='day'
 assert m.forum_detail_exact_band(date(3*86400),now)=='older'
 for val in (date(1800)[:10],date(1800).split('+')[0],'',date(-1800),'2026-99-99T01:00:00Z'):
  assert m.forum_detail_exact_band(val,now)=='not_exact'
 assert m.forum_detail_priority(date(1800),complaint,now,now)>m.forum_detail_priority(date(8*3600),auction,now,now)
 assert m.forum_detail_priority('',complaint,now-7*3600,now)>m.forum_detail_priority(date(1800),auction,now,now)
 def seed(i,sid,stamp,due,phase='thread',reply='',label=''):
  provider=m.EXTERNAL_SPECS[sid][0]
  with m.db() as c:
   c.execute("INSERT INTO external_entries(provider,remote_id,title,url,first_seen,last_seen,baseline,published_label,flags) VALUES(?,?,?,?,?,?,?,?,?)",(provider,str(i),'Фиктивная тема','https://forum.arizona-rp.com/threads/'+str(i)+'/',now,now,1,stamp,'Drake'))
   c.execute("INSERT INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,reply_url,reply_label) VALUES(?,?,?,?,?,?,?,?,?,?)",(str(i),sid,provider,1,'Фиктивная тема',phase,due,now,reply,label))
 for i,sid,stamp,due,phase,reply,label in [
  (101,complaint,date(1),now,'thread','',''),(102,auction,date(4*3600),now,'thread','',''),
  (103,complaint,'',now-8*3600,'thread','',''),(104,complaint,date(1),now,'posts','',''),
  (105,complaint,date(1),now,'post','',''),(106,complaint,date(1),now+60,'thread','',''),
  (107,complaint,date(1),now,'done','https://forum.arizona-rp.com/threads/107/post-1070','fixture reply'),
  (108,complaint,date(1),now,'done','','Ответов пока нет'),(109,complaint,date(1),now,'done','','unknown'),
  (110,complaint,date(1),now,'manual','','failure'),(111,complaint,date(1),now,'thread','','')]:
  seed(i,sid,stamp,due,phase,reply,label)
 with m.db() as c:c.execute("UPDATE external_entries SET revision=2 WHERE remote_id='111'")
 item=m.forum_queue_dashboard(now=now)
 assert item['states']=={'deferred':1,'done_no_reply':1,'done_reply':1,'done_unknown':1,'manual':1,'post':1,'posts':1,'stale':1,'thread':3},item
 assert item['ready']==5 and item['in_progress']==2 and item['triage']['exact_date_bands']=={'two_hours':1,'six_hours':1,'day':0,'older':0,'not_exact':1}
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id=?",(auction,))
 q=m.forum_queue_dashboard(now=now);assert q['states']['paused']==1 and q['triage']['due_thread_count']==2
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id=?",(auction,))
 # Distinguish direct-result agreement from topic-reply counts.
 m.external_save('forum.results',[('700','Аукцион','https://forum.arizona-rp.com/threads/102/post-700',date(60),'Drake · Аукцион завершён')],{},now)
 with m.db() as c:c.execute("UPDATE auction_checks SET state='agreement' WHERE post_id='700'")
 item=m.forum_queue_dashboard(now=now);assert item['auction_states']['agreement']==1 and item['states']['done_reply']==1
 assert item['completed_hour']==3 and item['replies_hour']==1 and item['auction_without_check']==0
 # Renderer and authenticated live HTTP fixture, no real data.
 from panel_ui import forum_queue_card,header,forum_table
 fragment=forum_queue_card(item);assert 'Очередь проверки ответов' in fragment and 'Найдены ответы' in fragment and 'Совпадение полей не подтверждает' in fragment
 fixture=header('forum',100,15,12,100,0.2,True,{'cgroup_used':512*1024**2,'cgroup_limit':2*1024**3},version=m.APP_VERSION)+forum_table([],0,1,dict(q='',server='',kind='all',state='all'),[],(10,9,5),queue=item)+'</main></body></html>'
 pathlib.Path('forum-queue-fixture.html').write_text(fixture.replace('<details><summary>Свежесть источников','<details open><summary>Свежесть источников'),encoding='utf-8')
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  try:urllib.request.urlopen(base+'/?page=forum');raise AssertionError('auth')
  except urllib.error.HTTPError as e:assert e.code==401
  with urllib.request.urlopen(urllib.request.Request(base+'/?page=forum',headers=auth)) as r:
   html=r.read().decode();assert 'Очередь проверки ответов' in html and 'Прямые итоги аукционов' in html and 'Дозагрузка исходных жалоб' in html
  with urllib.request.urlopen(urllib.request.Request(base+'/healthz',headers={'Host':'127.0.0.1:8788'})) as r:
   j=json.load(r);assert j['forum_queue']['original_recovery']['dispatched']==0;assert j['forum_queue']['states']['done_reply']==1 and j['forum_detail_triage']['method']=='freshness_age_v2'
 finally:server.shutdown();server.server_close();th.join()
 print('PASS exact timestamp priority, no invented time, hard aging, distinguish ready/wait/paused/stale/manual/reply/no reply/auction, HTTP auth and health')
