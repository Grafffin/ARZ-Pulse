import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,json,base64,threading,urllib.request,urllib.error,urllib.parse
from panel_ui import forum_table
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());t=datetime.datetime.fromtimestamp(now-20,datetime.timezone.utc).isoformat();root='https://forum.arizona-rp.com/threads/'
 def ent(i):return (str(i),f'Fixture {i} <script>',root+str(i)+'/',t,'Drake · Жалоба: заявление, не доказанный факт · Закрыта')
 m.external_save('forum.3630',[ent(i) for i in [111,222]],{},now);m.editorial_reconcile(now)
 with m.db() as c:
  for i in (111,222):
   tid=str(i);pid=tid+'2'
   c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,status,reply_date,reply_url,reply_label) VALUES(?,?,?,?,?,'done',?,?,?,?,?,?,?,?)",(tid,'forum.3630','forum_thread',1,'fixture',now,now,tid+'1',pid,'Закрыта',t,root+tid+'/post-'+pid,'Решение не распознано · читать оригинал'))
   m.editorial_mark_post(c,'forum_thread',tid,now)
 m.editorial_reconcile(now)
 b=m.editorial_brief('forum:111',2);assert b['kind']=='complaint' and b['manual_complaint_choices']=={'1112':root+'111/post-1112'} and not b['manual_complaint_observations']
 def review_rows():return m.forum_rows({'kind':['complaint'],'state':['reply_review']})
 rows,n,*_=review_rows();assert n==2,rows
 with m.db() as c:assert m.forum_manual_complaint_counts(c)==dict(current_closed_with_reply=2,current_manual_observations=0,worklist_unrecognized_no_observation=2,publication_ready=False)
 links=m.forum_complaint_editorial_links(rows);assert set(links)=={'111','222'} and links['111']['observation']=='none'
 before=m.editorial_concrete_summary
 def invalid(f):
  try:f();raise AssertionError('expected rejection')
  except ValueError:pass
 invalid(lambda:m.editorial_manual_complaint_set('forum:111',2,'1111','accepted','',True,True))
 invalid(lambda:m.editorial_manual_complaint_set('forum:111',2,'2222','accepted','',True,True))
 invalid(lambda:m.editorial_manual_complaint_set('forum:111',2,'1112','accepted','',True,False))
 invalid(lambda:m.editorial_manual_complaint_set('forum:111',2,'1112','unavailable','2026-12-01',True,False))
 invalid(lambda:m.editorial_manual_complaint_set('forum:111',2,'1112','denied','2099-12-24',True,True))
 invalid(lambda:m.editorial_manual_complaint_set('forum:111',2,'1112','not_final','',False,False))
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 def get(path):return urllib.request.urlopen(urllib.request.Request(base+path,headers=auth)).read().decode()
 def post(f,headers=auth):
  return urllib.request.urlopen(urllib.request.Request(base+'/editorial-manual-complaint',headers=headers,data=urllib.parse.urlencode(f).encode())).read().decode()
 def reject(f,code=400,headers=auth):
  try:post(f,headers);raise AssertionError('accepted invalid')
  except urllib.error.HTTPError as ex:assert ex.code==code,ex
 f=dict(csrf=m.CSRF,id='forum:111',revision=2,post_id='1112',outcome='accepted',authority='1',confirmed='1',source_date='2026-12-24',action='save')
 try:
  assert 'Проверить решение по жалобе' in get('/?page=forum&kind=complaint&state=reply_review')
  reject(f,401,{});reject(dict(f,csrf='bad'));reject(dict(f,game_alias='SECRET_PROFILE'));reject(dict(f,authority='0'));reject(dict(f,post_id='2222'))
  with m.db() as c:machine_before=m.editorial_concrete_summary(c,now)
  body=post(f);assert 'Редактор увидел принятие жалобы' in body and 'не доказанный факт' in body and 'SECRET_PROFILE' not in body
  with m.db() as c:assert machine_before==m.editorial_concrete_summary(c,now)
  j=json.loads(get('/editorial-brief?id=forum%3A111&revision=2&format=json'))
  assert 'manual_complaint_choices' not in j and len(j['manual_complaint_observations'])==1 and not j['publication_ready'] and not j['independent_confirmation']
  assert j['manual_complaint_observations'][0]['outcome']=='accepted' and j['manual_complaint_observations'][0]['authority_checked_manually']
  with m.db() as c:assert m.forum_manual_complaint_counts(c)['worklist_unrecognized_no_observation']==1
  assert review_rows()[1]==1 and 'forum%3A111' not in get('/?page=forum&kind=complaint&state=reply_review')
  # Packet includes only structured current observations, no claims or original free text.
  m.editorial_relation_add('forum:111',2,'forum:222',2,'context',True);packet=m.editorial_packet('forum:111',2,['forum:222@2'])
  assert packet['events'][0]['manual_complaint_observations'][0]['outcome']=='accepted' and not packet['publication_ready']
  with m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
  assert not m.editorial_brief('forum:111',2)['manual_complaint_observations'] and review_rows()[1]==0
  with m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id='forum.3630'")
  # New reply and revision invalidate old observation and reject old token.
  with m.db() as c:
   c.execute("UPDATE forum_details SET post_id='1113',reply_url=? WHERE thread_id='111'",(root+'111/post-1113',))
   m.editorial_mark_post(c,'forum_thread','111',now)
  m.editorial_reconcile(now)
  reject(f)
  b=m.editorial_brief('forum:111',3);assert not b['manual_complaint_observations'] and len(b['manual_complaint_stale'])==1 and b['manual_complaint_choices']=={'1113':root+'111/post-1113'}
  assert review_rows()[1]==2
  post(dict(f,revision=3,action='remove'));assert not m.editorial_brief('forum:111',3)['manual_complaint_stale']
  assert 'Только точный актуальный ответ' in get('/editorial-brief?id=forum%3A111&revision=3')
 finally:server.shutdown();server.server_close();th.join()
 print('PASS manual complaint observed exact current reply, auth/CSRF/no arbitrary fields, final authority/date checks, active-source and revision invalidation, packet export, machine gate unchanged and worklist')
