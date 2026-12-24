import importlib.util, json, pathlib, shutil, sys, tempfile, time, types
sys.path.insert(0,str(pathlib.Path.cwd()))
gold=json.loads(pathlib.Path('tests/gold/official_events_v1.json').read_text())
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(time.time());peer=-1001234567890;h=m.EDITORIAL_OFFICIAL_TG_HANDLE
 item=dict(id='tg:'+h,platform='tg',handle=h,url='https://t.me/'+h,status='active_verified',ingest_mode='public_posts_only')
 e=types.SimpleNamespace(username=h,usernames=[],broadcast=True)
 for fixture in gold['holdout_synthetic']:
  claims=m.knowledge_official_extract(fixture['text'])
  if 'bonus_rules' in fixture:assert sum(x[0]=='bonus_rule' for x in claims)==fixture['bonus_rules'],(fixture,claims)
  if 'expected_group' in fixture:
   names={x[1].casefold() for x in claims if x[0]=='game_event_name'}
   assert (next(iter(names)) if len(names)==1 else None)==fixture['expected_group'],(fixture,claims)
 with m.db() as c:
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(h,peer,now))
  c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,1)",(peer,h))
  c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)))
  assert m.official_tg_observe(c,h,peer,peer,e,now)
  for i,f in enumerate(gold['sources']):
   c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer,f['id'],now-300+i*60,f['text']))
   if f['id'] in (1619,1620):c.execute("INSERT INTO message_lifecycle(chat,id,revision) VALUES(?,?,1)",(peer,f['id']))
  assert m.knowledge_official_sync(c,now)==4
  assert m.knowledge_story_sync(c,now)==1
  desk=m.knowledge_story_desk(c,now);assert len(desk)==1
  story=desk[0];sid=story['story_id'];assert story['title']=='Зимняя лихорадка'
  assert [x['url'].rsplit('/',1)[-1] for x in story['members']]==['1619','1621','1622'],story
  assert story['historical_sources']==2 and story['current_sources']==1 and story['independent_origins']==1 and not story['publication_ready']
  rules=[json.loads(f['value']) for f in story['members'][-1]['facts'] if f['kind']=='bonus_rule']
  assert rules==[{'multiplier':3,'conditions':{'account_older_than_days':7}},{'multiplier':4,'conditions':{'inactive_days_mentioned':21,'level_at_least':10}}],rules
  assert m.knowledge_story_sync(c,now)==1
  assert c.execute('SELECT count(*) FROM knowledge_story_journal').fetchone()[0]==1
  desk_res=m.editorial_official_tg_desk(c,now);desk_res['stories']=desk
  from panel_ui import editorial_official_tg_html
  html=editorial_official_tg_html(desk_res)
  assert 'Связные истории' in html and 'аккаунт старше' in html and 'не заходил' in html
  # Edit before sync: never show outdated facts as current.
  c.execute("UPDATE messages SET text='Другое событие' WHERE chat=? AND id=1619",(peer,))
  c.execute("UPDATE message_lifecycle SET revision=2 WHERE chat=? AND id=1619",(peer,))
  assert m.knowledge_story_desk(c,now)[0]['current_sources']==0
  m.knowledge_official_sync(c,now);m.knowledge_story_sync(c,now)
  assert m.knowledge_story_desk(c,now)[0]['story_id']==sid
  assert c.execute('SELECT count(*) FROM knowledge_story_journal').fetchone()[0]==2
  assert c.execute('SELECT count(*) FROM knowledge_story_history').fetchone()[0]==5
  c.execute("INSERT INTO message_lifecycle(chat,id,revision,deleted) VALUES(?,?,1,1),(?,?,1,1)",(peer,1621,peer,1622))
  m.knowledge_official_sync(c,now);m.knowledge_story_sync(c,now)
  assert m.knowledge_story_desk(c,now)==[]
  assert c.execute("SELECT state FROM knowledge_story_candidates WHERE story_id=?",(sid,)).fetchone()==('stale',)
  assert c.execute('SELECT count(*) FROM knowledge_story_journal').fetchone()[0]==3
 print('T9/T10/T11 pilot PASS: 3 related of 4 named source fixtures, 2 condition-specific bonuses, 6 adversarial holdouts, immutable proposal membership and journal; no independent confirmation or publication; $0')
