import importlib.util,sys,types,tempfile,pathlib,shutil,time,json,datetime,base64,threading,urllib.request,urllib.error,urllib.parse
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());date=datetime.datetime.fromtimestamp(now-86400,datetime.timezone.utc).date().isoformat()
 def forum(i,title):return (str(i),title,'https://forum.arizona-rp.com/threads/'+str(i)+'/',date,'Drake · Аукционная тема · Открыта')
 def post(i,tid,title):return (str(i),title,'https://forum.arizona-rp.com/threads/'+str(tid)+'/post-'+str(i),date,'Drake · Непроверенный поисковый фрагмент · Аукцион завершён')
 m.external_save('forum.3767',[forum(111,'Аукцион отеля'),forum(222,'Другой аукцион')],{},now)
 m.external_save('forum.results',[post(700,111,'Аукцион отеля'),post(701,222,'Другой аукцион'),post(702,111,'Аукцион отеля')],{},now)
 m.editorial_reconcile(now)
 b=m.editorial_brief('forum:111',1);assert set(b['manual_auction_choices'])=={'700','702'},b
 base_args=['forum:111',1,'700','result','Fixture_Player','29000000000','SA$',date,True,True]
 def fail(args):
  try:m.editorial_manual_auction_set(*args);raise AssertionError(args)
  except ValueError:pass
 for idx,val in ((0,'forum:222'),(1,2),(2,'701'),(2,'https://forum/700'),(3,'verified'),(4,'contact@example.com'),(5,'29,000'),(5,'0'),(6,'USD'),(7,'2099-01-01'),(8,False),(9,False)):
  args=base_args.copy();args[idx]=val;fail(args)
 m.editorial_manual_auction_set(*base_args)
 m.editorial_manual_auction_set(*base_args)
 b=m.editorial_brief('forum:111',1);assert len(b['manual_auction_observations'])==1 and b['manual_auction_observations'][0]['public_game_alias']=='Fixture_Player' and b['manual_auction_observations'][0]['authority_checked_manually']
 assert not b['publication_ready'] and not b['independent_confirmation'] and b['verification'] not in ('manual_verified','verified')
 bad=base_args.copy();bad[3]='not_final';fail(bad)
 m.editorial_manual_auction_set('forum:111',1,'702','unavailable','','','','',True,False)
 m.editorial_relation_add('forum:111',1,'forum:222',1,'context',True)
 packet=m.editorial_packet('forum:111',1,['forum:222@1']);assert packet['events'][0]['manual_auction_observations'][0]['outcome'] in ('result','unavailable') and not packet['publication_ready']
 assert 'manual_auction_choices' not in repr(packet) and 'manual_auction_stale' not in repr(packet)
 from panel_ui import editorial_brief_html,editorial_packet_html
 html=editorial_brief_html(b,'fixture');assert 'Проверка итогового поста вручную' in html and 'Fixture_Player' in html and '29 000 000 000' in html
 out=editorial_packet_html(packet,['forum:222@1']);assert 'Ручные наблюдения' in out and 'Fixture_Player' in out
 pathlib.Path('manual-auction-fixture.html').write_text(html.replace('<details><summary>Записать наблюдение','<details open><summary>Записать наблюдение'),encoding='utf-8')
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 def request(path,headers,code,form=None):
  data=urllib.parse.urlencode(form).encode() if form is not None else None
  try:
   with urllib.request.urlopen(urllib.request.Request(base+path,headers=headers,data=data)) as r:assert r.status==code;return r.read().decode()
  except urllib.error.HTTPError as e:assert e.code==code,(e.code,code);return ''
 try:
  form=dict(id='forum:111',revision=1,post_id='700',outcome='result',game_alias='Fixture_Player',amount='29000000000',currency='SA$',source_date=date,confirmed=1,authority=1,action='save',csrf=m.CSRF)
  request('/editorial-manual-auction',{},401,form);request('/editorial-manual-auction',auth,400,{**form,'csrf':'wrong'})
  request('/editorial-manual-auction',auth,400,{**form,'authority':0})
  assert 'Fixture_Player' in request('/editorial-manual-auction',auth,200,form)
  # A later revision never inherits an observation automatically.
  m.external_save('forum.results',[post(700,111,'Изменённый аукцион отеля')],{},now+1);m.editorial_reconcile(now+1)
  row=m.editorial_brief('forum:111',2);assert row['manual_auction_observations']==[] and len(row['manual_auction_stale'])==2
  path='/editorial-brief?id=forum%3A111&revision=2&format=json'
  j=json.loads(request(path,auth,200));assert 'Fixture_Player' not in repr(j) and 'manual_auction_stale' not in j
  request('/editorial-manual-auction',auth,400,form)
  request('/editorial-manual-auction',auth,200,{**form,'revision':2,'action':'remove'})
  assert len(m.editorial_brief('forum:111',2)['manual_auction_stale'])==1
 finally:server.shutdown();server.server_close();th.join()
 print('PASS exact event/post, explicit human authority, only structured game fields, invalid inputs, auth/CSRF, no verification or publish state, stale hidden/remove')
