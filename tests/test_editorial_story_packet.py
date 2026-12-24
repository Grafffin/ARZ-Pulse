import base64,importlib.util,json,pathlib,shutil,sys,tempfile,threading,time,types,urllib.request,urllib.error
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 now=int(time.time());peer=-1001234567890;h=m.EDITORIAL_OFFICIAL_TG_HANDLE
 item=dict(id='tg:'+h,platform='tg',handle=h,url='https://t.me/'+h,status='active_verified',ingest_mode='public_posts_only');e=types.SimpleNamespace(username=h,usernames=[],broadcast=True)
 def insert(c,mid,ts,body,current=True):
  c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer,mid,ts,body))
  if current:c.execute("INSERT INTO message_lifecycle(chat,id,revision) VALUES(?,?,1)",(peer,mid))
 def get(c):
  return m.editorial_story_packet(c,sid,now)
 with m.db() as c:
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(h,peer,now));c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,1)",(peer,h));c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)));assert m.official_tg_observe(c,h,peer,peer,e,now)
  insert(c,11,now-300,'Зимняя лихорадка стартует 23 декабря 2026. x9 для аккаунта старше недели.',False)
  insert(c,12,now-200,'Зимняя лихорадка стартует 24 декабря 2026. x3 для аккаунта старше недели.')
  insert(c,13,now-100,'Зимняя лихорадка. x4 для аккаунта старше недели.')
  insert(c,14,now-50,'Зимняя лихорадка. x4 для аккаунта старше недели.')
  m.knowledge_official_sync(c,now);m.knowledge_story_sync(c,now);sid=m.knowledge_story_desk(c,now)[0]['story_id']
  packet=get(c);assert len(packet['timeline'])==3,packet
  assert len(packet['conflicts'])==1 and packet['conflicts'][0]['kind']=='same_condition_different_multiplier'
  refs={f['ref']:f for f in packet['claims']};assert len(refs)==len(packet['claims']);assert all(refs[r]['current'] for r in packet['current_refs'])
  assert all(refs[r]['current'] for x in packet['conflicts'] for r in x['refs'])
  assert not packet['model_eligible'] and not packet['publication_ready'];assert packet==get(c)
  desk=m.editorial_newsdesk_read(c,now)
  assert not desk['primary'] and desk['research'][0]['reason']=='conflicting_official_statements',desk
  assert packet['timeline'][0]['status']=='legacy_snapshot' and packet['timeline'][0]['source_date']<packet['timeline'][1]['source_date']
  doc=next(doc for doc in m.knowledge_story_review_context(c,sid,now)['members'] if doc.endswith(':13'))
  # Two identical publications are deduped; excluding one leaves the other.
  context=m.knowledge_story_review_context(c,sid,now)
 with m.db() as c:
  pass
 from cases.brief.observed import read_story_card,validate_selection
 with m.db() as c:
  
  if 'yt' not in {r[1] for r in c.execute('PRAGMA database_list')}:m.external_yt_attach(c)
  c.execute('PRAGMA query_only=ON');c.execute('BEGIN')
  card=read_story_card(m,c,sid,context['review_token'],now)
  assert card and card['state']=='conflict_review' and card['conflicts'],card
  assert not validate_selection(card,dict(refs=[x['ref'] for x in card['facts']],missing=card['missing']))
 m.knowledge_story_review_change(sid,context['review_token'],'exclude',doc)
 with m.db() as c:
  packet=get(c);assert packet['conflicts']
  context=m.knowledge_story_review_context(c,sid,now)
  doc=next(doc for doc in context['members'] if doc.endswith(':14'))
 m.knowledge_story_review_change(sid,context['review_token'],'exclude',doc)
 with m.db() as c:
  packet=get(c);assert packet['model_eligible'] and not packet['conflicts'] and not packet['publication_ready']
  assert len(packet['timeline'])==2 and all('source_token' in f for f in packet['claims'])
  plan=m.editorial_packet_local_plan(packet);assert plan and m.editorial_packet_plan_validate(packet,plan)
  assert not m.editorial_packet_plan_validate(packet,dict(plan,missing=[]))
  assert not m.editorial_packet_plan_validate(packet,dict(plan,refs=['unknown']))
  assert not m.editorial_packet_plan_validate(packet,dict(plan,refs=[packet['timeline'][0]['refs'][0]]))
  assert not m.editorial_packet_plan_validate(packet,dict(plan,angle='announced_reward'))
  assert not m.editorial_packet_plan_validate(packet,dict(plan,narration='invented fact'))
  assert not m.editorial_packet_plan_validate(packet,dict(plan,refs=plan['refs']*2))
  assert not m.editorial_packet_plan_validate(dict(packet,conflicts=[{'kind':'unresolved'}]),plan)
  assert any(x['kind']=='announced_start_date' and x['value']=='2026-12-24' and x['current'] for x in packet['claims'])
  from cases.brief.observed import read_story_card,validate_selection
  
  if 'yt' not in {r[1] for r in c.execute('PRAGMA database_list')}:m.external_yt_attach(c)
  c.execute('PRAGMA query_only=ON');c.execute('BEGIN')
  card=read_story_card(m,c,sid,packet['review_token'],now)
  assert card and card['kind']=='official_story' and all('×9' not in x['attributed_text'] for x in card['facts']),card
  assert any('2026-12-24' in x['attributed_text'] for x in card['facts'])
  assert validate_selection(card,dict(refs=[x['ref'] for x in card['facts']],missing=card['missing']))
  assert not validate_selection(card,dict(refs=['unknown'],missing=card['missing']))
  assert read_story_card(m,c,sid,'0'*64,now) is None
  from panel_ui import editorial_story_packet_html
  assert 'Хронология источников' in editorial_story_packet_html(packet)
  assert '/editorial-story?id='+sid in [x['href'] for x in m.editorial_newsdesk_read(c,now)['primary']]
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();base=f'http://127.0.0.1:{server.server_port}/editorial-story?id='+sid
 try:
  try:urllib.request.urlopen(base);assert False
  except urllib.error.HTTPError as ex:assert ex.code==401
  auth='Basic '+base64.b64encode(b'admin:fixture-password').decode()
  with urllib.request.urlopen(urllib.request.Request(base+'&format=json',headers={'Authorization':auth})) as res:assert json.load(res)['local_plan']
  with m.db() as c:
   c.execute("UPDATE messages SET text='Другая тема' WHERE chat=? AND id=12",(peer,));assert get(c) is None
  with m.db() as c:
   m.external_yt_attach(c);c.execute('PRAGMA query_only=ON');c.execute('BEGIN');assert read_story_card(m,c,sid,packet['review_token'],now) is None
  try:urllib.request.urlopen(urllib.request.Request(base,headers={'Authorization':auth}));assert False
  except urllib.error.HTTPError as ex:assert ex.code==409
 finally:server.shutdown();server.server_close();t.join()
 print('Story packet PASS: source chronology, stable refs and exact offsets, dedupe, historical separation, conflicting rule abstention, exclusions, stale edit rejection, authenticated UI/API; $0')
