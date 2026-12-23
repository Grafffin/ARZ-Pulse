import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,base64,threading,urllib.request,urllib.error
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());date=datetime.datetime.fromtimestamp(now-86400,datetime.timezone.utc).date().isoformat()
 def post(i,tid,title='Аукцион отеля'):return (str(i),title,'https://forum.arizona-rp.com/threads/'+str(tid)+'/post-'+str(i),date,'Drake · Непроверенный поисковый фрагмент · Аукцион завершён')
 m.external_save('forum.results',[post(701,101),post(702,102),post(703,103),post(704,104),post(705,105),post(706,106),post(707,107)],{},now)
 with m.db() as c:
  c.execute("DELETE FROM auction_checks WHERE post_id='701'")
  for pid,state in [('702','partial'),('703','body_missing'),('704','conflict'),('705','manual'),('706','agreement')]:c.execute("INSERT OR REPLACE INTO auction_checks(post_id,thread_id,source_id,revision,state,due,updated) VALUES(?,?,?,?,?,?,?)",(pid,str(int(pid)-600),"forum.results",1,state,now,now))
  # Old checks cannot masquerade as current.
  c.execute("INSERT OR REPLACE INTO auction_checks(post_id,thread_id,source_id,revision,state,due,updated) VALUES(?,?,?,?,?,?,?)",("707","107","forum.results",0,"agreement",now,now))
 m.editorial_reconcile(now)
 def query(state):
  rows,total,page,filters,servers,cov=m.forum_rows({'kind':['result'],'state':[state]})
  return rows,{r[1] for r in rows},total,filters,servers,cov
 assert query('unchecked_result')[1]=={'701','707'},query('unchecked_result')
 assert query('review_result')[1]=={'702','703','704','705'}
 assert query('partial')[1]=={'702'}
 assert query('agreement')[1]=={'706'}
 allrows,ids,total,filters,servers,cov=query('all');assert len(ids)==total==7
 links=m.forum_result_editorial_links(allrows);assert len(links)==7 and links['702']['href']=='/editorial-brief?id=forum%3A102&revision=1#manual-auction' and links['702']['observation']=='none',links
 m.editorial_manual_auction_set('forum:102',1,'702','not_final','','','','',True,False)
 assert m.forum_result_editorial_links(allrows)['702']['observation']=='current'
 # Dirty event link removed until rebuilt; wrong URL and changed source revision rejected.
 m.external_save('forum.results',[post(702,102,'Изменённый аукцион')],{},now+1)
 assert '702' not in m.forum_result_editorial_links(allrows)
 m.editorial_reconcile(now+1)
 assert m.forum_result_editorial_links(allrows)['702']['observation']=='stale'
 spoof=[tuple([r[0],r[1],r[2],'https://forum.arizona-rp.com/threads/999/post-702',*r[4:]]) for r in allrows if r[1]=='702']
 assert m.forum_result_editorial_links(spoof)=={}
 with m.db() as c:c.execute("UPDATE external_entries SET revision=99 WHERE provider='forum_result' AND remote_id='702'")
 assert '702' not in m.forum_result_editorial_links(allrows)
 from panel_ui import forum_table,header
 rows,ids,total,filters,servers,cov=query('review_result')
 page=header('forum',100,15,12,100,0.2,True,{'cgroup_used':512*1024**2,'cgroup_limit':2*1024**3},version=m.APP_VERSION)+forum_table(rows,total,1,filters,servers,cov,queue=m.forum_queue_dashboard(),result_links=m.forum_result_editorial_links(rows))+'</main></body></html>'
 assert 'Нужен оригинал' in page and 'Открыть редакционную проверку' in page and 'Ручного наблюдения нет' in page and 'Итог: нужна сверка оригинала' in page
 pathlib.Path('forum-result-review-fixture.html').write_text(page,encoding='utf-8')
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  try:urllib.request.urlopen(base+'/?page=forum&kind=result&state=review_result');raise AssertionError('auth')
  except urllib.error.HTTPError as e:assert e.code==401
  with urllib.request.urlopen(urllib.request.Request(base+'/?page=forum&kind=result&state=review_result',headers=auth)) as r:
   html=r.read().decode();assert 'Открыть редакционную проверку' in html and 'Нужен оригинал' in html and 'forum%3A104' in html
 finally:server.shutdown();server.server_close();th.join()
 print('PASS result-only filters; absent/stale/current checks; exact editorial link; observed/stale flags; rejected dirty source changes and wrong thread; HTTP auth')
