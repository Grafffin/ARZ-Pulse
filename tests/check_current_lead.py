import datetime,importlib.util,pathlib,shutil,sys,tempfile,time,types
if sys.platform == 'win32':
 # RSS monitoring is outside this SQLite fixture.
 sys.modules['resource']=types.ModuleType('resource')
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['semantic']=types.SimpleNamespace(status='fixture');sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600)
 if sys.platform == 'win32':
  # NTFS does not implement the production POSIX mode check.
  m.external_forum_key=lambda: 'a'*32
 m.external_forum_enable(True)
 now=int(time.time());root='https://forum.arizona-rp.com/threads/'
 def stamp(delta):return datetime.datetime.fromtimestamp(now+delta,datetime.timezone.utc).isoformat()
 m.external_save('forum.3630',[(str(i),f'weak title {i}',root+str(i)+'/',stamp(-50),'Drake · Жалоба: заявление, не доказанный факт · Открыта') for i in range(100,101)],{},now)
 m.editorial_reconcile(now)
 with m.db() as c:
  c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,status,reply_date,reply_url,reply_label) VALUES('100','forum.3630','forum_thread',1,'fixture','done',?,?,'10','11','Закрыта',?,?,?)",(now,now,stamp(-10),root+'100/post-11','В тексте: жалоба принята · требует проверки полномочий автора'))
  for pid,role,body in [('10','original_statement','Бан на 30 дней. Пункт 2.3.'),('11','reply_statement','Жалоба принята.')]:
   data=dict(text_content=body,html_content='<p>'+body+'</p>',create_date=now-int(50 if pid=='10' else 10))
   token=m.knowledge_forum_ingest(c,'forum_thread','100',pid,1,role,data,now)
   if pid=='11':m.forum_case_reply_store(c,token,data,'same','same_label',now)
  m.editorial_mark_post(c,'forum_thread','100',now)
 m.editorial_reconcile(now)
 with m.db() as c:rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:100'").fetchone()[0]
 # Re-evaluate exactly the two representations hashed by the real ingest.
 import runpy
 replay=runpy.run_path('research/forum-replay/replay.py')
 with m.db() as c:
  picked,total=replay['selected'](c,now)
  assert total==1 and picked[0][5]==token and replay['current'](c,picked[0],now)
  post=dict(data,id=11,url=root+'100/post-11',thread={'id':100,'is_closed':True})
  result,stats=replay['evaluate'](picked[0],dict(status='success',data=post),now)
  assert result=='paired' and stats['v8_count']==1
  post['text_content']='Жалоба отклонена.'
  assert replay['evaluate'](picked[0],dict(status='success',data=post),now)[0]=='content_changed_or_unknown'
 brief=m.editorial_brief('forum:100',rev)
 from quality.current_lead import current_lead
 from panel_ui import editorial_brief_html
 card=current_lead(brief,now)
 html=editorial_brief_html(brief)
 assert card['next_check']=='authority'
 assert 'блокировка на 30 дн.' in html and 'Пункт правил 2.3' in html and 'жалоба принята' in html
 assert html.count('<details')==html.count('</details>')
 # Regression at the real read/render boundary: a single selected reply is
 # edited in place A -> B -> A. The current lead must not reuse old facts.
 def edit_selected(body):
  with m.db() as c:
   payload=dict(text_content=body,html_content='<p>'+body+'</p>',create_date=now-10)
   new_token=m.knowledge_forum_ingest(c,'forum_thread','100','11',1,'reply_statement',payload,now)
   m.forum_case_reply_store(c,new_token,payload,'same',m.forum_reply_representation(body,payload['html_content'])[1],now)
   c.execute("UPDATE forum_details SET reply_label=? WHERE thread_id='100'",('В тексте: '+body.lower()+' · требует проверки полномочий автора',))
   m.editorial_mark_post(c,'forum_thread','100',now)
  m.editorial_reconcile(now)
  with m.db() as c:
   current_rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:100'").fetchone()[0]
  packet=m.editorial_brief('forum:100',current_rev)
  projection=current_lead(packet,now)
  rendered=editorial_brief_html(packet)
  fragment=rendered.split('<section class="complaint-lead">',1)[1].split('</section>',1)[0]
  assert 'post-11' in fragment and projection['next_check']=='authority'
  assert not projection['publication_ready'] and not projection['authority_verified']
  selected=[p for p in packet['forum_case_timeline']['posts'] if p['selected_reply']]
  assert len(selected)==1 and selected[0]['source_token']==new_token
  return new_token,packet,fragment
 original_token=token
 changed,changed_brief,fragment=edit_selected('Жалоба отклонена.')
 change=changed_brief['forum_case_timeline']['selected_reply_change']
 assert change['current_token']==changed and change['previous_token']==original_token
 assert change['before']==[dict(kind='outcome_phrase_mentioned',value='accepted_mentioned')]
 assert change['after']==[dict(kind='outcome_phrase_mentioned',value='rejected_mentioned')]
 assert change['authority_verified'] is False
 assert 'Ответ изменился' in editorial_brief_html(changed_brief)

 assert changed!=original_token and 'жалоба отклонена' in fragment and 'жалоба принята' not in fragment
 token,brief,fragment=edit_selected('Жалоба принята.')
 assert token not in (original_token,changed) and 'жалоба принята' in fragment and 'жалоба отклонена' not in fragment
 change=brief['forum_case_timeline']['selected_reply_change']
 assert change['previous_token']==changed and change['current_token']==token
 assert change['after']==[dict(kind='outcome_phrase_mentioned',value='accepted_mentioned')]

 repeated,brief,fragment=edit_selected('Жалоба принята.')
 assert repeated==token and 'жалоба принята' in fragment
 for patch in [dict(forum_recheck_pending=True),dict(verification='conflict'),dict(truncated_sources=True)]:
  assert current_lead(dict(brief,**patch),now)['timeline']==[]
 assert current_lead(brief,now+604801)['timeline']==[]
 case=brief['forum_case_timeline']
 for change in [dict(outcome_conflict=True),dict(source_revision=2),dict(thread_closed=False)]:
  assert not current_lead(dict(brief,forum_case_timeline=dict(case,**change)),now)['timeline']
 case['posts'][1]['selected_reply']=False
 assert current_lead(brief,now)['next_check']=='extract'
 case['posts'][1]['url']=root+'101/post-11'
 assert current_lead(brief,now)['next_check']=='scope'

 # The original can allege any outcome. Only direct replies participate.
 for quoted in ('Цитата:\nЖалоба принята.', 'Администратор написал:\nБан снят.',
                '[QUOTE]\nЖалоба отклонена.\n[/QUOTE]', 'Пример:\nЖалоба принята.'):
  assert not m.forum_reply_parse(quoted),quoted
  assert not m.forum_statement_literals(quoted),quoted
 dual='Жалоба принята. Жалоба отклонена.'
 assert m.forum_reply_representation(dual,'<p>'+dual+'</p>')[1]=='conflicting_labels'
 def observe(c,pid,body,delta):
  data=dict(text_content=body,html_content='<p>'+body+'</p>',create_date=now+delta)
  token=m.knowledge_forum_ingest(c,'forum_thread','100',pid,1,'reply_statement',data,now)
  m.forum_case_reply_store(c,token,data,'same',m.forum_reply_representation(body,data['html_content'])[1],now)
  return token
 with m.db() as c:
  c.execute("UPDATE forum_details SET status='Закрыта · Отказано' WHERE thread_id='100'")
  conflict=m.forum_case_timeline(c,'forum:100',now)
  assert conflict['review_checks']==[dict(reason='prefix_mismatch',source_tokens=[token])]
  c.execute("UPDATE forum_details SET status='Закрыта · Одобрено' WHERE thread_id='100'")
  assert not m.forum_case_timeline(c,'forum:100',now)['outcome_conflict']
  earlier=observe(c,'12','Жалоба отклонена.',-25)
  conflict=m.forum_case_timeline(c,'forum:100',now)
  assert conflict['review_checks'][0]==dict(reason='opposing_replies',source_tokens=[earlier,token])
  assert m.editorial_source_draft(dict(brief,forum_case_timeline=conflict),now) is None
  c.execute("UPDATE forum_details SET status='Закрыта' WHERE thread_id='100'")
  older=observe(c,'12','Наказание выдано верно.',-25)
  newer=observe(c,'11','Бан снят.',-10)
  conflict=m.forum_case_timeline(c,'forum:100',now)
  assert conflict['review_checks']==[dict(reason='possible_reversal',source_tokens=[older,newer])]
  packet=m.forum_case_editorial_packet(conflict,now)
  assert 'inconsistent_reply_statements' in packet['missing']
  view=dict(brief,forum_case_timeline=conflict,forum_editorial_packet=packet,local_editorial_outline=None)
  assert current_lead(view,now)['timeline']==[]
  rendered=editorial_brief_html(view)
  assert 'был ли пересмотр' in rendered and 'Ответ от ' in rendered
  desk=m.editorial_newsdesk_read(c,now)
  disputed=[r for r in desk['research'] if r['reason']=='complaint_review_required']
  assert len(disputed)==1 and not disputed[0]['facts'] and not disputed[0]['publication_ready'],desk
  assert not any(r['kind']=='complaint' for r in desk['primary'])
  observe(c,'11','Наказание выдано ошибочно.',-10)
  assert m.forum_case_timeline(c,'forum:100',now)['review_checks'][0]['reason']=='penalty_assessment'
  observe(c,'12','Бан снят.',-25)
  assert not m.forum_case_timeline(c,'forum:100',now)['outcome_conflict']

  # A -> B -> A is a new observation, A -> A is a retry.
  returned=observe(c,'12','Наказание выдано верно.',-25)
  assert returned!=older, 'a restored answer reused the historical token'
  assert m.forum_case_timeline(c,'forum:100',now)['review_checks'][0]['reason']=='penalty_assessment'
  count=c.execute('SELECT count(*) FROM knowledge_forum_observations').fetchone()
  assert observe(c,'12','Наказание выдано верно.',-25)==returned
  assert c.execute('SELECT count(*) FROM knowledge_forum_observations').fetchone()==count
  assert observe(c,'12','Наказание выдано верно.',-26)!=returned
  assert c.execute('SELECT count(*) FROM knowledge_forum_observations WHERE token=?',(older,)).fetchone()==(1,)

 # SQLite context managers commit but keep file handles open on Windows.
 c.close()
 m.c.close()
 import gc
 gc.collect()
