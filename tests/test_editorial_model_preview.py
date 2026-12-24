import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,json,base64,threading,urllib.request,urllib.error,urllib.parse,hashlib
policy_path=pathlib.Path('research/model-eval/editorial_policy.py').resolve()
sp=importlib.util.spec_from_file_location('policy',policy_path);policy=importlib.util.module_from_spec(sp);sp.loader.exec_module(policy)
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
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
 # An active thread with an old or undated initial claim is not fresh context.
 with m.db() as c:c.execute("UPDATE forum_primary_observation SET source_date=? WHERE thread_id='114'",(stamp(-8*86400),))
 assert preview(114)['status']=='local_only'
 with m.db() as c:c.execute("UPDATE forum_primary_observation SET source_date=?,topics=? WHERE thread_id='114'",(stamp(-200),'["FIXTURE_SECRET_NICK"]'))
 assert preview(114)['status']=='local_only'
 with m.db() as c:c.execute("UPDATE forum_primary_observation SET topics=? WHERE thread_id='114'",('["торги"]',))
 # Source pause invalidates even if cached event remains visible.
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
 assert preview(111)['status']=='needs_source_review'
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id='forum.3630'")
 # Exact ref mismatch: no packet, despite same event revision.
 with m.db() as c:c.execute("UPDATE forum_details SET post_id='99999' WHERE thread_id='117'")
 assert preview(117)['status']=='needs_source_review'
 # Source revision changed without event reconciliation.
 with m.db() as c:c.execute("UPDATE external_entries SET revision=revision+1 WHERE remote_id='111'")
 try:
  r=preview(111);assert r['status']=='needs_source_review'
 except RuntimeError:pass
 with m.db() as c:c.execute("INSERT OR REPLACE INTO editorial_dirty VALUES('forum:113',?)",(now,))
 try:preview(113);raise AssertionError('dirty')
 except RuntimeError:pass
 # API auth, strict fields, no provider calls.
 srv=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=srv.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(srv.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 path='/editorial-model-preview?'+urllib.parse.urlencode(dict(id='forum:114',revision=rev('forum:114')))
 def get(path,headers,code):
  try:
   with urllib.request.urlopen(urllib.request.Request(base+path,headers=headers)) as r:assert r.status==code;return r.read()
  except urllib.error.HTTPError as ex:assert ex.code==code,(path,ex.code);return None
 try:
  get(path,{},401);data=json.loads(get(path,auth,200))
  assert data['payload']==preview(114)['payload'] and not data['model_enabled']
  get(path+'&key=unexpected',auth,400)
  get('/editorial-model-preview?id=forum:999999&revision=1',auth,404)
  get('/editorial-model-preview?id=forum:113&revision='+str(rev('forum:113')),auth,409)
 finally:srv.shutdown();srv.server_close();th.join()
 # Cross-check every supported enum combination against policy, even unreachable
 # states. No drift if policy is later refined.
 for k in policy.KINDS:
  for reason in policy.REASONS:
   for v in policy.VERIFICATION:assert m.editorial_model_action(k,reason,v)==policy.required_action(k,reason,v)
 print('PASS 4 current opaque previews, gate policy parity, local-only skip, exact revision/source/reply guards, no raw data or network, auth/400/404/409')
