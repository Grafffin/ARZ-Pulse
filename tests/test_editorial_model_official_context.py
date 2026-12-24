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

 # Verified public official source, exact lifecycle. Duplicate, unknown, old,
 # deleted and other public channel content do not reach paid candidate queue.
 peer=-1001234567890;h=m.EDITORIAL_OFFICIAL_TG_HANDLE
 item=dict(id='tg:'+h,platform='tg',handle=h,url='https://t.me/'+h,status='active_verified',ingest_mode='public_posts_only')
 e=types.SimpleNamespace(username=h,usernames=[],broadcast=True)
 with m.db() as c:
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(h,peer,now))
  c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'official',?,1)",(peer,h))
  c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)))
  for mid,text,ts,deleted in ((11,'Новый патч: инвентарь и транспорт. Скидка до 10%. PRIVATE_FIXTURE_ACTOR https://example.invalid/',now-200,0),(12,'Новый патч: инвентарь и транспорт. Скидка до 10%. PRIVATE_FIXTURE_ACTOR https://example.invalid/',now-100,0),(13,'Стартует событие: скидки до 25% и подарок. https://example.invalid/скидки99% ',now-80,0),(14,'Удачи всем',now-40,0),(15,'Новый кейс',now-50,1),(16,'Патч',now-4*86400,0)):
   c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer,mid,ts,text));c.execute("INSERT INTO message_lifecycle(chat,id,revision,deleted) VALUES(?,?,1,?)",(peer,mid,deleted))
  assert m._model_official_candidates(c,now,4,False)==[] # fallback legacy isn't enough
  assert m.official_tg_observe(c,h,peer,peer,e,now)
  candidates=m._model_official_candidates(c,now,4,False)
  assert len(candidates)==2 and {p['local_event_id'].split(':')[-1] for p in candidates}=={'11','13'}
  metric=next(p for p in candidates if p['local_event_id'].endswith(':13'))['payload']['announcement'];assert metric['metrics']==[dict(metric='discount_percent',value=25,qualifier='up_to_mentioned')],metric
 selected=m.editorial_model_candidates(now,limit=4)
 assert len(selected)==4 and all(x['local_event_id'].startswith('official_tg:') for x in selected[:2]),selected
 eid=f'official_tg:{-peer}:11';p=m.editorial_model_current(eid,now)
 assert p and p['payload']['topics']==['инвентарь','обновления','транспорт','экономика'],p
 preview_tg=m.editorial_model_preview(eid,1,now)
 assert preview_tg['payload']==p['payload'] and not preview_tg['publication_ready']
 assert all(x not in repr(p['payload']) for x in ('PRIVATE_FIXTURE_ACTOR','example.invalid','1001234567890','arizona_rpcom'))
 with m.db() as c:c.execute("UPDATE message_lifecycle SET revision=2 WHERE chat=? AND id=11",(peer,))
 assert m.editorial_model_current(eid,now)['revision']==2
 try:m.editorial_model_preview(eid,1,now);raise AssertionError('stale official post')
 except RuntimeError:pass
 with m.db() as c:c.execute("UPDATE official_tg_identity SET observed=?",(now-901,))
 assert m.editorial_model_current(eid,now) is None
 # YouTube citation pointer uses current description revision and enabled public
 # source. No video title or identifiers in cloud payload or verification change.
 key=m.DATA/'youtube-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_yt_enable(True)
 channel=next(iter(m.EXT_YT_CHANNELS));sid='youtube.'+channel
 vid='Abcdef12345';url='https://www.youtube.com/watch?v='+vid
 m.external_yt_save(sid,[(vid,'Arizona RP PRIVATE_FIXTURE_BLOGGER',url,stamp(-60),'fixture')],[vid],now,{vid:{('111','10111')}})
 item=preview(111);assert item['payload']['has_video_pointer'],item
 assert item['payload']['verification']=='reply_available' and not item['publication_ready']
 assert len([r for r in item['payload']['sources'] if r['type']=='public_video_pointer'])==1
 assert all(x not in repr(item) for x in (vid,url,'PRIVATE_FIXTURE_BLOGGER'))
 old_digest=item['payload_sha256']
 with m.external_yt_db() as y:y.execute("UPDATE youtube_description_check SET checked=checked-1 WHERE video_id=?",(vid,))
 item=preview(111);assert not item['payload']['has_video_pointer'] and item['payload_sha256']!=old_digest
 # Current alias and model suggestion display without paid requests.
 with m.db() as c:assert m.official_tg_observe(c,h,peer,peer,e,now)
 m.heavy_ok=lambda:True;m.shutil.disk_usage=lambda p:types.SimpleNamespace(free=20*1024**3)
 key=m.DATA/m.MODEL_KEY_NAME;key.write_text('sk-or-v1-'+('a'*64));key.chmod(0o600)
 marker=m.DATA/m.MODEL_MARKER_NAME;marker.write_text('enabled-v1');marker.chmod(0o600)
 calls=[]
 def transport_factory(key):
  def fake(model,p):
   calls.append((model,p))
   result=dict(priority='normal',action=p['required_action'],topic=p['topics'][0] if p['topics'] else 'none',refs=['S1'])
   if 'announcement' in p:result['angle']=semantic.announcement_options(p)[0]
   return result,.00002
  return fake
 stats=m.editorial_model_tick(transport_factory=transport_factory)
 assert stats=={'cheap_saved':4},stats
 assert len(m.editorial_model_suggestions(eid,2))==1
 # A new current YouTube citation can trigger at most one paid follow-up on
 # the same forum revision; previous digest is no longer shown, exact repeat is free.
 with m.external_yt_db() as y:y.execute("UPDATE youtube_description_check SET checked=? WHERE video_id=?",(now,vid))
 assert preview(111)['payload']['has_video_pointer']
 candidates=m.editorial_model_candidates(now,limit=12,ledger=True)
 assert any(x['local_event_id']=='forum:111' for x in candidates),candidates
 m.editorial_model_tick(transport_factory=transport_factory)
 with m.sqlite3.connect(m.DATA/m.MODEL_DB_NAME) as c:
  assert c.execute("SELECT count(*) FROM reservations WHERE event_id='forum:111' AND stage='cheap'").fetchone()[0]==2
 assert all(x['local_event_id']!='forum:111' for x in m.editorial_model_candidates(now,limit=12,ledger=True))
 # The UI only renders valid, revision-bound suggestions, not cloud text.
 from panel_ui import editorial_official_tg_html
 with m.db() as c:desk=m.editorial_official_tg_desk(c,now)
 for it in desk['items']:
  m._model_official_display(peer,it,now)
 assert 'приоритет проверки' in editorial_official_tg_html(desk) and 'первой идентичной публикации' in editorial_official_tg_html(desk) and 'Идея материала' in editorial_official_tg_html(desk)

 # Actual SQLite recommendations, not generated samples in the desk.
 from panel_ui import editorial_model_review_html
 r=m.editorial_model_review_desk(now)
 assert any(x['lane']=='material' and x['href'].endswith('/11') for x in r['items']),r
 assert all(x['lane']=='verify' for x in r['items'] if x['kind']=='complaint')
 assert all(x['source_groups']==1 and not x['publication_ready'] for x in r['items'])
 assert r['stale_or_invalid']>=1 and r['model']['stored_stages']['cheap']>=4
 p=m.editorial_model_current(eid,now); prior=m.editorial_model_suggestions(eid,2)[0]
 v={k:prior[k] for k in semantic.model_fields(p['payload'])};v['priority']='low'
 semantic.ResultStore(m.DATA/m.MODEL_DB_NAME).save(p,'verify',semantic.validate(p['payload'],v),now)
 desk=m.editorial_model_review_desk(now); item=next(x for x in desk['items'] if x['href'].endswith('/11'))
 assert item['lane']=='verify' and item['disagreement'] and item['model_stages']==['cheap','verify']
 assert 'Модели расходятся' in editorial_model_review_html(desk) and 'sk-or-v1' not in editorial_model_review_html(desk)
 n=len(calls)
 with m.db() as c:
  c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=11",(peer,))
 assert m.editorial_model_suggestions(eid,2)==[]
 assert not any(x['href'].endswith('/11') for x in m.editorial_model_review_desk(now)['items']) and len(calls)==n
 print('PASS verified official TG source, exact lifecycle and edit/delete, old/unknown/repost excluded, source expiry, official priority, fresh YouTube pointer with no raw/identity leakage, digest invalidation, bounded fake model integration')
