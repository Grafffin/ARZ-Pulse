"""Bounded alternate replies: prefer a substantive statement to boilerplate."""
import datetime,importlib.util,json,pathlib,shutil,sys,tempfile,time,types
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(time.time());root='https://forum.arizona-rp.com/threads/'
 def stamp(delta):return datetime.datetime.fromtimestamp(now+delta,datetime.timezone.utc).isoformat()
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 m.external_forum_reserve=lambda now:('ok',now)
 scenarios=[
  ('101',{13:'Благодарю.',12:'Блокировка аккаунта снята.',11:'Закрыто.'},12,False),
  ('102',{13:'Наказание выдано ошибочно.',12:'Благодарю.',11:'Закрыто.'},13,False),
  ('103',{13:'Благодарю.',12:'Наказание снято.',11:'Жалоба принята.'},11,True),
 ]
 for tid,bodies,selected,conflict in scenarios:
  assert m.external_save('forum.3630',[(tid,'fixture',root+tid+'/',stamp(-10),'Drake · Жалоба: заявление, не доказанный факт · Закрыта')],{},now)
  with m.db() as c:c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated) VALUES(?,'forum.3630','forum_thread',1,'fixture','thread',?,?)",(tid,now,now))
  calls=[]
  def respond(url,key):
   path=url.split('forum/',1)[-1];calls.append(path)
   if path=='thread/'+tid:data=dict(id=int(tid),pages_count=1,is_closed=True,thread_post_id=10,prefix='',text_content='Блокировка на 7 дней.',html_content='<p>Блокировка на 7 дней.</p>',create_date=now-300)
   elif path=='thread/'+tid+'/posts?page=1':data=['10','11','12','13']
   else:
    pid=int(path.split('/')[-1]);body=bodies[pid]
    data=dict(id=pid,url=root+tid+'/post-'+str(pid),thread=dict(id=int(tid),is_closed=True),create_date=now-100+pid,text_content=body,html_content='<p>'+('Жалоба отклонена.' if conflict and pid==11 else body)+'</p>')
   return 200,{},json.dumps(dict(status='success',data=data))
  m.external_forum_request=respond
  for _ in range(5):
   assert m.external_forum_detail_tick(now)
   with m.db() as c:c.execute("UPDATE forum_details SET due=0 WHERE thread_id=?",(tid,))
  assert calls==['thread/'+tid,'thread/'+tid+'/posts?page=1','post/13','post/12','post/11'],calls
  with m.db() as c:
   row=c.execute("SELECT phase,post_id,reply_url,reply_label FROM forum_details WHERE thread_id=?",(tid,)).fetchone()
   assert row[0]=='done' and row[1]==str(selected) and row[2]==root+tid+'/post-'+str(selected),row
   assert row[3] not in m.FORUM_REPLY_LABELS
   case=m.forum_case_timeline(c,'forum:'+tid,now)
   assert next(x for x in case['posts'] if x['selected_reply'])['url']==row[2]
   if conflict:
    assert m.forum_best_observed_reply(c,tid,'forum_thread',1,'10',now) is None
   else:
    p=m.forum_case_editorial_packet(case,now);assert p and not p['authority_verified'] and not p['publication_ready']
    assert any(x['source_url']==row[2] for x in p['claims'])
 with m.db() as c:
  cov=m.forum_closed_reply_content_summary(c,now)
  assert cov['ranked_reply_selections']==2 and cov['authority_verified']==0,cov
 print('Reply rank selection PASS: 3 exact bounded observations, substantive earlier/latest over formal closure, conflict does not get masked, five calls unchanged; $0')
