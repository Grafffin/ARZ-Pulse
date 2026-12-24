import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,json,base64,threading,urllib.request,urllib.error
from panel_ui import forum_queue_card
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());t=datetime.datetime.fromtimestamp(now-20,datetime.timezone.utc).isoformat();root='https://forum.arizona-rp.com/threads/'
 def entry(i):return (str(i),'Fixture '+str(i),root+str(i)+'/',t,'Drake · Жалоба: заявление, не доказанный факт · Закрыта')
 m.external_save('forum.3630',[entry(i) for i in range(101,109)],{},now);m.editorial_reconcile(now)
 # Real phases in isolated fixture, exactly one request per slot.
 with m.db() as c:
  c.execute("DELETE FROM forum_details")
  for i in range(101,108):
   c.execute("INSERT INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,pages,original_id,status) VALUES(?,?,?,?,?,'posts',?,?,?,?,?)",(str(i),'forum.3630','forum_thread',1,'fixture',now,now,1 if i!=104 else 2,str(i)+'0','Закрыта'))
  c.execute("INSERT INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,reply_label) VALUES(?,?,?,?,?,'done',?,?,'Ответов пока нет')",('108','forum.3630','forum_thread',1,'fixture',now,now))
 bodies={101:'Жалоба принята. Review required',102:'Not a decision. SECRET_FIXTURE_BODY',103:None,105:'Жалоба отклонена. Review required'}
 pages={101:['1010','1011','1012'],102:['1020','1021','1022'],103:['1030','1031'],104:['1041','1040'],105:['1050','1051'],106:['1060'],107:['1070','1071','1071']}
 calls=[]
 def req(url,key):
  calls.append(url)
  if '/posts?' in url:
   i=int(url.split('/thread/')[1].split('/')[0]);return 200,{},json.dumps(dict(status='success',data=pages[i])).encode()
  pid=url.split('/post/')[1];i=int(pid[:3]);assert i in bodies
  thread={'id':i,'is_closed':i!=105}
  return 200,{},json.dumps(dict(status='success',data=dict(id=pid,url=root+str(i)+'/post-'+pid,thread=thread,text_content=bodies[i],create_date=now-20 if i!=103 else None))).encode()
 m.external_forum_request=req;m.external_forum_reserve=lambda now:('ok',now)
 # Each first/continuation processed once; force only next fixture due time, never network.
 for _ in range(11):
  with m.db() as c:c.execute("UPDATE forum_details SET due=? WHERE phase IN ('posts','post') AND failures=0",(now-100,))
  assert m.external_forum_detail_tick(now)
 assert len(calls)==11 and all('/posts/all' not in x for x in calls)
 with m.db() as c:
  q=m.forum_detail_quality(c,now+1)
  assert q['total']==7 and q['observed_reply']==4,q
  assert q['classification']=={'recognized':2,'unrecognized':1,'body_unavailable':1,'unknown':1,'no_reply_observed':1,'no_reply_legacy':1},q
  assert q['reply_date']=={'exact':3,'missing_or_invalid':1} and q['closed_observed_unrecognized']==2 and q['candidate_pages_for_review']==1
  assert q['status_crosscheck']['changed']==1 and q['status_crosscheck']['same']==3
  assert c.execute("SELECT status FROM forum_details WHERE thread_id='105'").fetchone()[0]=='Статус изменился · открыть оригинал'
  assert c.execute("SELECT phase,failures FROM forum_details WHERE thread_id='107'").fetchone()==('posts',1)
  assert 'SECRET_FIXTURE_BODY' not in '\n'.join(c.iterdump())
  assert c.execute("SELECT count(*) FROM forum_detail_observation").fetchone()[0]==6
  # Page shape contains only counters (not candidate ID).
  assert {n for _,n,*_ in c.execute('PRAGMA table_info(forum_detail_observation)')}=={'thread_id','provider','revision','page_size','page_order','other_candidates','status_crosscheck','body_comparison','checked'}
  c.execute("UPDATE external_entries SET revision=revision+1 WHERE remote_id='102' AND provider='forum_thread'")
  assert m.forum_detail_quality(c,now+1)['candidate_pages_for_review']==0
  c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
  assert m.forum_detail_quality(c,now+1)['total']==0
  c.execute("UPDATE external_sources SET enabled=1 WHERE id='forum.3630'")
 assert m.forum_page_observation(['100','101'],'100',1)[1]==(2,'ascending_unique',0)
 assert m.forum_page_observation(['101','100'],'100',1)[0]['reply_label'].startswith('Список ответов неоднозначен')
 assert m.forum_page_observation(['100'],'100',2)[0]['reply_label'].startswith('Список ответов неоднозначен')
 assert m.forum_reply_representation('Жалоба принята.','<div>Жалоба принята.</div>')[1]=='same_label'
 assert m.forum_reply_representation('Жалоба принята.','<div>Жалоба отклонена.</div>')[1]=='conflicting_labels'
 assert m.forum_reply_representation('Жалоба принята.','<blockquote>Жалоба принята.</blockquote><div>Обычный комментарий</div>')[1]=='quoted_or_hidden'
 assert m.forum_reply_representation('Жалоба принята.','<div class="bbCodeBlock--quote">Жалоба принята.</div><div>Обычный комментарий</div>')[1]=='quoted_or_hidden'
 assert m.forum_reply_representation('Not a ruling','<div class="signature">Жалоба отклонена.</div><div>Жалоба принята.</div>')[1]=='html_only_signal'
 assert m.forum_reply_representation(None,'<div style="display: none">Жалоба принята.</div><div>Обычный комментарий</div>')[1]=='no_recognized_signal'
 assert m.forum_reply_status_crosscheck('Закрыта',None,False)==('missing',None)
 assert m.forum_reply_status_crosscheck('Закрыта','true',True)[0]=='invalid'
 assert 'Качество проверки ответов' in forum_queue_card(m.forum_queue_dashboard(now=now+1))
 s=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=s.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(s.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  with urllib.request.urlopen(urllib.request.Request(base+'/healthz',headers={'Host':'127.0.0.1:8788'})) as r:
   j=json.load(r);assert j['forum_queue']['reply_quality']['observed_reply']==3 and 'SECRET_FIXTURE_BODY' not in repr(j['forum_queue']['reply_quality'])
  with urllib.request.urlopen(urllib.request.Request(base+'/?page=forum',headers=auth)) as r:assert 'Качество проверки ответов' in r.read().decode()
 finally:s.shutdown();s.server_close();th.join()
 print('PASS 11 existing-stage calls, recognized vs body vs unknown, exact dates, no-reply shape, duplicate refusal, status changed, stale/paused exclusion, no raw body or guessed post, health and UI')
