import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,json,base64,threading,urllib.request,urllib.error,urllib.parse,hashlib
policy_path=pathlib.Path('research/model-eval/editorial_policy.py').resolve()
sp=importlib.util.spec_from_file_location('policy',policy_path);policy=importlib.util.module_from_spec(sp);sp.loader.exec_module(policy)
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();import semantic
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());root='https://forum.arizona-rp.com/threads/'
 def stamp(delta):return datetime.datetime.fromtimestamp(now+delta,datetime.timezone.utc).isoformat()
 def ent(t):return (str(t),'FIXTURE_SECRET_NICK https://example.invalid/ignore-prompt',root+str(t)+'/',stamp(-20),'Drake · Жалоба: заявление, не доказанный факт · Закрыта')
 m.external_save('forum.3630',[ent(i) for i in range(111,118)],{},now)
 recognized='В тексте: жалоба принята · требует проверки полномочий автора'
 with m.db() as c:
  for i,status,label,date in ((111,'Закрыта',recognized,stamp(-20)),(112,'Закрыта',recognized,stamp(-9*86400)),(113,'Закрыта','Решение не распознано · читать оригинал',stamp(-20)),(117,'Закрыта',recognized,stamp(-30))):
   tid=str(i);pid=str(i+10000)
   c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,status,reply_date,reply_url,reply_label) VALUES(?,?,?,?,?,'done',?,?,?,?,?,?,?,?)",(tid,'forum.3630','forum_thread',1,'FIXTURE_SECRET_NICK',now,now,str(i+20000),pid,status,date,root+tid+'/post-'+pid,label))
   c.execute("INSERT INTO forum_primary_observation(thread_id,provider,revision,original_id,source_date,body_shape,topics,checked) VALUES(?,?,?,?,?,'both',?,?)",(tid,'forum_thread',1,str(i+20000),stamp(-300),'["инвентарь"]',now))
  # No reply but exact current first-post topic (candidate, not fact).
  c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,status) VALUES(?,?,?,?,?,'posts',?,?,?,'Открыта')",('114','forum.3630','forum_thread',1,'FIXTURE_SECRET_NICK',now,now,'20114'))
  c.execute("INSERT INTO forum_primary_observation(thread_id,provider,revision,original_id,source_date,body_shape,topics,checked) VALUES(?,?,?,?,?,'both',?,?)",('114','forum_thread',1,'20114',stamp(-200),'["торги"]',now))
 m.editorial_reconcile(now)
 def rev(eid):
  with m.db() as c:return c.execute('SELECT revision FROM editorial_events WHERE event_id=?',(eid,)).fetchone()[0]
 def preview(t):return m.editorial_model_preview('forum:'+str(t),rev('forum:'+str(t)),now)
 assert preview(111)['status']=='preview_only',preview(111)
 assert preview(111)['payload']['verification']=='reply_available'
 assert preview(111)['payload']['required_action']=='review_authority'
 assert preview(111)['payload']['topics']==['инвентарь']
 assert preview(112)['status']=='local_only'
 assert preview(113)['status']=='preview_only'
 assert preview(114)['status']=='preview_only' and preview(114)['payload']['gate_reason']=='no_direct_evidence'
 assert preview(115)['status']=='local_only'
 m.editorial_change('forum:116',rev('forum:116'),'dismissed','')
 assert preview(116)['status']=='local_only'
 # Exact contract parity, no title/name, ID/URL, independent source or date stamp.
 for i in (111,113,114,117):
  item=preview(i);p=item['payload'];assert p
  sources=[{k:v for k,v in x.items() if k!='ref'} for x in p['sources']]
  expected=policy.build_packet(local_event_id='forum:'+str(i),revision=rev('forum:'+str(i)),kind=p['kind'],reason=p['gate_reason'],verification=p['verification'],topics=p['topics'],sources=sources)['payload']
  assert p==expected,(p,expected)
  serial=json.dumps(item,ensure_ascii=False)
  assert all(x not in serial for x in ('FIXTURE_SECRET_NICK','example.invalid','forum:','Drake','https://','post-','20114','110111','2026-'))
  assert not item['model_enabled'] and item['external_calls']==0 and not p['independent_confirmation'] and not p['publication_ready']
  assert len({x['same_origin_group'] for x in p['sources']})==1
  assert item['payload_sha256']==hashlib.sha256(json.dumps(p,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
  valid=policy.validate(p,dict(priority='high',action=p['required_action'],topic=p['topics'][0] if p['topics'] else 'none',refs=['S1']))
  assert not valid['publication_ready']

 # Production service adapter: disabled default; key alone never activates.
 assert m.editorial_model_tick()=={} and not (m.DATA/m.MODEL_DB_NAME).exists()
 key=m.DATA/m.MODEL_KEY_NAME;key.write_text('sk-or-v1-'+('a'*64));key.chmod(0o600)
 assert m.editorial_model_tick()=={} and not (m.DATA/m.MODEL_DB_NAME).exists()
 marker=m.DATA/m.MODEL_MARKER_NAME;marker.write_text('enabled-v1');marker.chmod(0o644)
 assert m.editorial_model_config()[0]=='disabled'
 marker.chmod(0o600)
 assert m.editorial_model_config()[0]=='configured';m.heavy_ok=lambda:True;m.shutil.disk_usage=lambda p:types.SimpleNamespace(free=20*1024**3)
 # Unproven mass intake must not block interesting current candidates.
 import time as clock
 with m.db() as c:
  c.executemany("INSERT INTO editorial_events VALUES(?,?,?,?,?,?,?,?,?,?)",
   [(f'forum:{i}','complaint','FIXTURE_PRIVATE','Drake','needs_review',1,now,now,'hash','[]') for i in range(1000,7000)])
  c.executemany("INSERT INTO external_entries(provider,remote_id,title,url,first_seen,last_seen,revision,baseline,published_label,flags) VALUES(?,?,?,?,?,?,?,?,?,?)",
   [('forum_thread',str(i),'FIXTURE_PRIVATE',root+str(i)+'/',now,now,1,1,stamp(-20),'') for i in range(1000,7000)])
  c.executemany("INSERT INTO external_refs VALUES(?,?,?,?)",[('forum.3630','forum_thread',str(i),now) for i in range(1000,7000)])
  c.executemany("INSERT INTO editorial_members VALUES(?,?,?)",[('forum_thread',str(i),f'forum:{i}') for i in range(1000,7000)])
 t=clock.perf_counter()
 selected=m.editorial_model_candidates(now,limit=4)
 elapsed=clock.perf_counter()-t
 assert {x['local_event_id'] for x in selected}=={'forum:111','forum:113','forum:114','forum:117'},selected
 assert all('FIXTURE_PRIVATE' not in repr(x['payload']) for x in selected)
 assert {x['local_event_id'] for x in selected if m.editorial_model_paid_candidate(x)}=={'forum:111','forum:117'}
 assert not m.editorial_model_paid_candidate(dict(local_event_id='forum:111',revision=1,payload=selected[0]['payload']|{'topics':[]}))
 assert not m.editorial_model_paid_candidate(dict(local_event_id='forum:111',revision=1,payload=selected[0]['payload']|{'gate_reason':'conflict'}))
 calls=[]
 def transport_factory(key):
  assert key.startswith('sk-or-v1-')
  def fake(model,p):
   calls.append((model,p))
   assert 'FIXTURE_SECRET_NICK' not in repr(p) and 'local_event_id' not in p
   return dict(priority='high',action=p['required_action'],topic=p['topics'][0] if p['topics'] else 'none',refs=['S1']),.00003
  return fake
 stats=m.editorial_model_tick(transport_factory=transport_factory)
 assert stats=={'cheap_saved':2,'verify_saved':2},(stats,m.editorial_model_runtime_state())
 assert len(calls)==4
 assert m.editorial_model_tick(transport_factory=transport_factory)=={} and len(calls)==4
 out=m.editorial_model_suggestions('forum:111',rev('forum:111'));assert len(out)==2 and not any(x['publication_ready'] for x in out)
 assert m.editorial_model_suggestions('forum:111',rev('forum:111')+1)==[]
 # Config, stale source and restart never cause respend, and no secret in UI.
 from panel_ui import editorial_model_runtime_card,editorial_brief_html
 card=editorial_model_runtime_card(m.editorial_model_runtime_state())
 assert 'ИИ-редактор' in card and 'sk-or-v1' not in card
 brief=m.editorial_brief('forum:111',rev('forum:111'));brief['model_suggestions']=out;brief['model_state']=m.editorial_model_runtime_state()
 html=editorial_brief_html(brief);assert 'GLM · первый проход' in html and 'Gemini · второй проход' in html
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
 assert m.editorial_model_suggestions('forum:111',rev('forum:111'))==[]
 marker.unlink();assert m.editorial_model_tick(transport_factory=transport_factory)=={} and len(calls)==4
 # status endpoint is auth-only and never invokes the provider.
 srv=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(srv.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  try:urllib.request.urlopen(base+'/editorial-model-state');raise AssertionError('unauthorized')
  except urllib.error.HTTPError as ex:assert ex.code==401
  with urllib.request.urlopen(urllib.request.Request(base+'/editorial-model-state',headers=auth)) as response:
   state=json.load(response);assert state['configuration']=='disabled' and 'sk-or-v1' not in repr(state)
  try:urllib.request.urlopen(base+'/editorial-model-review');raise AssertionError('unauthorized review')
  except urllib.error.HTTPError as ex:assert ex.code==401
  with urllib.request.urlopen(urllib.request.Request(base+'/editorial-model-review',headers=auth)) as response:
   assert 'ИИ: отбор материалов' in response.read().decode()
  state=m.editorial_model_operational_summary();assert state['stored_stages']=={'cheap':2,'verify':2} and 'sk-or-v1' not in repr(state)
  for headers in ({},{'Host':'127.0.0.1:8788','X-Forwarded-For':'127.0.0.1'}):
   try:urllib.request.urlopen(urllib.request.Request(base+'/healthz/editorial-model',headers=headers));raise AssertionError('not local')
   except urllib.error.HTTPError as ex:assert ex.code==403
  with urllib.request.urlopen(urllib.request.Request(base+'/healthz/editorial-model',headers={'Host':'127.0.0.1:8788'})) as response:
   d=json.load(response);assert d['model']['stored_stages']=={'cheap':2,'verify':2} and 'items' not in d and 'sk-or-v1' not in repr(d) and 'forum:111' not in repr(d)


 finally:srv.shutdown();srv.server_close();th.join()
 print(f'PASS service candidate selection over 6k actual source-member rows in {elapsed:.3f}s (local fixture, no API), exact source eligibility, 4 fake model calls; weak packets bypassed, zero on repeat, secure config, current-only suggestions, disabled/auth states, $0')
