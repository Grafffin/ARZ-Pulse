import datetime,importlib.util,json,pathlib,shutil,sys,tempfile,time,types
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 k=m.DATA/'forum-api.key';k.write_text('a'*32);k.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());root='https://forum.arizona-rp.com/threads/'
 def stamp(x):return datetime.datetime.fromtimestamp(now+x,datetime.timezone.utc).isoformat()
 cases=[
 ('Здравствуйте. В жалобе отказано. Закрыто.','<p>Здравствуйте.</p><p>В жалобе отказано.</p><p>Закрыто.</p>','deny'),
 ('Добрый день. Ваша жалоба удовлетворена.','<p>Добрый день.</p><p>Ваша жалоба удовлетворена.</p>','accept'),
 ('Добрый день. Жалоба оставлена без удовлетворения.','<p>Добрый день.</p><p>Жалоба оставлена без удовлетворения.</p>','reject'),
 ('Жалоба принята?','<p>Жалоба принята?</p>',None),
 ('Жалоба принята. Ждите ответа.','<p>Жалоба принята.</p><p>Ждите ответа.</p>',None),
 ('Жалоба принята.','<p>Жалоба принята. Ждите ответа.</p>',None),
 ('Жалоба принята к рассмотрению.','<p>Жалоба принята к рассмотрению.</p>',None),
 ('Если жалоба принята.','<p>Если жалоба принята.</p>',None),
 ('Жалоба не принята.','<p>Жалоба не принята.</p>',None),
 ('Жалоба принята.','<blockquote>Жалоба принята.</blockquote><p>Ждите ответа.</p>',None),
 ('Жалоба принята. Жалоба отклонена.','<p>Жалоба принята. Жалоба отклонена.</p>',None),
 ('Жалоба принята.','<p>Жалоба отклонена.</p>',None),
 ('Наказание выдано верно.','<p>Наказание выдано верно.</p>',None),
 ('Бан снят.','<p>Бан снят.</p>',None),
 ('Жалоба удовлетворена частично.','<p>Жалоба удовлетворена частично.</p>',None),
 ('Жалоба принята.',None,None),
 ('Отказано.','<p>Отказано.</p>','deny'),
 ('Аукцион окончен.','<p>Аукцион окончен.</p>','auction')]
 for a,b,want in cases:
  label,shape=m.forum_reply_representation(a,b)
  assert (label==m.FORUM_DISPOSITION_LABELS[want]+m.FORUM_LABEL_SUFFIX if want else label not in m.FORUM_REPLY_LABELS),(a,b,label,shape)
 assert ('administrative_statement_mentioned','penalty_correct') in m.forum_statement_literals('Наказание выдано верно.')
 assert ('administrative_statement_mentioned','penalty_removed') in m.forum_statement_literals('Бан снят.')
 for text in ('Если повторится, получит бан на 30 дней.','Цитата: «Бан на 30 дней.»',
              'Просили бан на 30 дней.','Не назначен бан на 30 дней.',
              'В ответе выше написали: бан на 30 дней.'):
  assert not any(k=='penalty_duration_mentioned' for k,v in m.forum_statement_literals(text)),text
 assert ('outcome_phrase_mentioned','accepted_mentioned') not in m.forum_statement_literals('Жалоба принята. Ждите ответа.')
 facts=m.forum_statement_literals('Бан 3 д., мут 30 мин. Пункт 2.10. Пункт 2.1.')
 assert {'ban:3:days','mute:30:minutes'}=={v for k,v in facts if k=='penalty_duration_mentioned'},facts
 assert {'2.1','2.10'}=={v for k,v in facts if k=='rule_reference_mentioned'},facts

 assert m.forum_listing_closed('Drake · Жалоба: заявление, не доказанный факт · Закрыта')
 assert not m.forum_listing_closed('Drake · Жалоба: заявление, не доказанный факт · Открыта · Закрыта')
 # Newer open complaint must not beat fresh closed complaint.
 m.external_save('forum.3630',[('100','Open',root+'100/',stamp(-10),'Drake · Жалоба: заявление, не доказанный факт · Открыта'),('101','Closed',root+'101/',stamp(-300),'Drake · Жалоба: заявление, не доказанный факт · Закрыта')],{},now)
 with m.db() as c:
  for tid in ('100','101'):
   c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated) VALUES(?,'forum.3630','forum_thread',1,'fixture','thread',?,?)",(tid,now,now))
  row,plan,lane=m.forum_detail_select_policy(c,now);assert row[0]=='101',(row,plan,lane)
  c.execute("UPDATE forum_details SET phase='done' WHERE thread_id='100'")
 calls=[]
 def respond(url,key):
  path=url.split('forum/',1)[-1];calls.append(path)
  if path=='thread/101':
   data=dict(id=101,pages_count=1,is_closed=True,thread_post_id=10,prefix='',text_content='Жалоба игрока',html_content='<p>Жалоба игрока</p>',create_date=now-400)
  elif path=='thread/101/posts?page=1':data=['10','11','12','13']
  elif path.startswith('post/'):
   pid=int(path.split('/')[-1]);body='Спасибо.' if pid==13 else 'Здравствуйте. В жалобе отказано.' if pid==12 else 'Не нужно проверять'
   data=dict(id=pid,url=root+'101/post-'+str(pid),thread=dict(id=101,is_closed=True),create_date=now-50+pid,text_content=body,html_content='<p>'+body+'</p>',author=dict(id=99999,name='PRIVATE_NAME_FIXTURE',role='PRIVATE_ROLE_FIXTURE',user_group_ids=[9,10],server_id=31),unlisted='PRIVATE_UNLISTED')
  else:raise AssertionError(path)
  return 200,{},json.dumps(dict(status='success',data=data))
 m.external_forum_reserve=lambda t:('ok',t)
 m.external_forum_request=respond
 for _ in range(4):
  assert m.external_forum_detail_tick(int(time.time()))
  with m.db() as c:c.execute("UPDATE forum_details SET due=0 WHERE thread_id='101'")
 assert calls==['thread/101','thread/101/posts?page=1','post/13','post/12'],calls
 with m.db() as c:
  row=c.execute("SELECT phase,post_id,reply_label FROM forum_details WHERE thread_id='101'").fetchone();assert row==('done','12',m.FORUM_DISPOSITION_LABELS['deny']+m.FORUM_LABEL_SUFFIX),row
  assert dict(c.execute('SELECT post_id,state FROM forum_reply_alternates'))=={'12':'recognized','11':'not_needed'}
  assert c.execute("SELECT count(*) FROM knowledge_forum_observations WHERE role='reply_statement'").fetchone()[0]==2
  assert not m.forum_requeue_closed_unrecognized(c,now)
  summary=m.forum_case_reply_summary(c)
  assert summary['observed_current_replies']==2 and summary['authority_verified']==0
  assert summary['field_shapes']=={'author:dict':2,'author.role:str':2,'author.server_id:int':2,'author.user_group_ids:list':2,'author.id:int':2,'author.name:str':2},summary
  assert all(x not in repr(list(c.execute('SELECT * FROM forum_case_reply_observation'))) for x in ['PRIVATE_NAME_FIXTURE','PRIVATE_ROLE_FIXTURE','PRIVATE_UNLISTED','99999'])
  case=m.forum_case_timeline(c,'forum:101',now)
  assert case['thread_closed'] and not case['publication_ready'] and not case['authority_verified']
  assert [x['url'].split('-')[-1] for x in case['posts']]==['10','12','13'],case
  assert case['posts'][1]['selected_reply'] and not case['posts'][2]['selected_reply']
  assert any(x['value']=='denied_mentioned' for x in case['posts'][1]['facts']),case
  assert not case['posts'][2]['facts']
  packet=m.forum_case_editorial_packet(case,now)
  assert packet and packet['thread_closed'] and not packet['authority_verified'] and not packet['publication_ready']
  assert 'authority_unverified' in packet['missing'] and 'original_specific_context_missing' in packet['missing']
  refset={x['ref'] for x in packet['claims']}
  assert all(r in refset for sec in packet['plan'] for r in sec['refs'])
  assert all(x['role']=='reply_statement' for x in packet['claims'])
  assert not m.forum_case_editorial_packet(dict(case,thread_closed=False),now)
  assert not m.forum_case_editorial_packet(dict(case,phase='post'),now)
  import copy
  no_evidence=copy.deepcopy(case)
  for post in no_evidence['posts']:post['facts']=[]
  assert m.forum_case_editorial_packet(no_evidence,now) is None
  uncertain=copy.deepcopy(case)
  uncertain['posts'][1]['status_crosscheck']='changed'
  assert m.forum_case_editorial_packet(uncertain,now) is None
  conflict=copy.deepcopy(case);conflict['outcome_conflict']=True
  assert m.forum_case_editorial_packet(conflict,now)['interest']<packet['interest']
  assert 'inconsistent_reply_statements' in m.forum_case_editorial_packet(conflict,now)['missing']
  assert ('outcome_phrase_mentioned','accepted_mentioned') not in m.forum_statement_literals('Жалоба принята?')
  assert ('outcome_phrase_mentioned','accepted_mentioned') not in m.forum_statement_literals('Если жалоба принята.')
  assert ('outcome_phrase_mentioned','accepted_mentioned') not in m.forum_statement_literals('Жалоба принята. Жалоба отклонена.')
  assert ('outcome_phrase_mentioned','accepted_mentioned') in m.forum_statement_literals('Ваша жалоба удовлетворена.')
 m.editorial_reconcile(now)
 from cases.brief.observed import read_event_card,validate_selection
 with m.db() as c:
  row=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:101'").fetchone()
  assert row
  rev=row[0]
  c.execute('PRAGMA query_only=ON');c.execute('BEGIN')
  card=read_event_card(m,c,'forum:101',rev,now)
  from quality.sample_plan import export
  sample=export(c,now=now,limit=60)
  assert sample['selected']<=60
  item=next(x for x in sample['items'] if x['kind']=='complaint' and any('101' in r['url'] for r in x['links']))
  assert any(z['kind']=='outcome_phrase_mentioned' for o in item['observations'] for z in o['facts']),item
  assert not item['publication_ready'] and not item['authority_verified']
  assert 'Example_Player' not in repr(sample) and 'PRIVATE_NAME_FIXTURE' not in repr(sample) and 'PRIVATE_FIXTURE_BODY' not in repr(sample)

  assert card and card['kind']=='complaint',card
  assert not card['authority_verified'] and 'original_specific_context_missing' in card['missing']
  assert all('PRIVATE_NAME_FIXTURE' not in x['attributed_text'] for x in card['facts'])
  assert validate_selection(card,dict(refs=[x['ref'] for x in card['facts']],missing=card['missing']))
 with m.db() as c:
  c.execute("UPDATE external_entries SET revision=2 WHERE remote_id='101' AND provider='forum_thread'")
  assert m.forum_case_timeline(c,'forum:101',now) is None
  assert m.forum_case_reply_summary(c)['observed_current_replies']==0
 print('Forum reply resolution PASS: 15 linguistic/negation/quote cases, closed prioritization, bounded earlier actual post IDs, stop after match, same request budget; $0')
