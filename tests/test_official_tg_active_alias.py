import importlib.util,sys,types,tempfile,pathlib,shutil,time,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 h='arizona_rpcom';peer=-1001234567890;now=int(time.time())
 item=dict(id='tg:'+h,platform='tg',handle=h,url='https://t.me/'+h,status='active_verified',ingest_mode='public_posts_only')
 def alias(name,active=True):return types.SimpleNamespace(username=name,active=active,editable=True)
 def entity(main=None,aliases=None,broadcast=True):return types.SimpleNamespace(username=main,usernames=aliases,broadcast=broadcast)
 valid=entity(None,[alias(h),alias('other')])
 assert m.official_tg_entity_proof(h,valid)=='active_alias'
 assert m.official_tg_entity_proof(h,entity(h))=='primary'
 assert m.official_tg_entity_proof(h,entity('another',[alias(h.upper())]))=='active_alias'
 assert m.official_tg_entity_proof(h,entity(None,[alias(h,False)]))=='unmatched'
 assert m.official_tg_entity_proof(h,entity(None,[alias('not_'+h)]))=='unmatched'
 assert m.official_tg_entity_proof(h,entity(h,[alias(h)],False))=='not_broadcast'
 assert m.official_tg_entity_proof('another',valid)=='unmatched'
 with m.db() as c:
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(h,peer,now-1))
  c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',NULL,0)",(peer,))
  c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)))
  c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer,5,now-20,'Новый игровой патч'))
  assert m.editorial_official_tg_availability(c)==(None,'username_mismatch')
  assert m.official_tg_observe(c,h,peer,peer,valid,now)
  assert m.editorial_official_tg_availability(c)==(None,'no_success')
  c.execute('UPDATE sources SET success=?',(now,))
  r=m.editorial_official_tg_desk(c,now)
  assert r['available'] and r['proof_kind']=='active_alias' and r['unique']==1 and r['items'][0]['url']=='https://t.me/arizona_rpcom/5'
  assert m.editorial_public_tg_peers(c)=={peer}
  assert h in m.editorial_observed_tg_handles(c)
  # No trust of older positive observations after proof expires or changes.
  c.execute("UPDATE official_tg_identity SET observed=?",(now-901,))
  assert m.editorial_official_tg_availability(c)==(None,'observation_expired')
  assert m.official_tg_observe(c,h,peer,peer,valid,now)
  c.execute('UPDATE catalog SET payload=?',(json.dumps({**item,'ingest_mode':'private'}),))
  assert m.editorial_official_tg_availability(c)==(None,'catalog_policy')
  c.execute('UPDATE catalog SET payload=?',(json.dumps(item),))
  c.execute("INSERT INTO removed_sources VALUES(?)",(h,))
  assert m.editorial_official_tg_availability(c)==(None,'removed')
  c.execute('DELETE FROM removed_sources')
  assert not m.official_tg_observe(c,h,peer,peer-1,valid,now)
  assert m.editorial_official_tg_availability(c)==(None,'peer_changed')
  assert not m.official_tg_observe(c,h,peer,peer,entity(None,[alias(h,False)]),now)
  assert m.editorial_official_tg_availability(c)==(None,'username_mismatch')
  assert m.official_tg_observe(c,h,peer,peer,valid,now)
  m.official_tg_observation_failed(c,h,now)
  assert m.editorial_official_tg_availability(c)==(None,'resolution_failed')
  assert m.editorial_public_tg_peers(c)==set()
 print('PASS observed active alias, never inactive or private aliases; success fence, expiry, catalog/policy/exclusion, stable peer, failure invalidation')
