import importlib.util,sys,types,tempfile,pathlib,shutil,time,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 h='arizona_rpcom';peer=-1001234567890;now=int(time.time())
 item=dict(id='tg:'+h,platform='tg',handle=h,url='https://t.me/'+h,status='active_verified',ingest_mode='public_posts_only')
 def check(c,why):
  r=m.editorial_official_tg_desk(c,now,include_items=False)
  assert r['availability_reason']==why and r['available']==(why=='ok'),r
  assert str(peer) not in repr(r) and 'PRIVATE' not in repr(r)
  return r
 with m.db() as c:
  check(c,'source_missing')
  c.execute("INSERT INTO removed_sources VALUES(?)",(h,));check(c,'removed');c.execute('DELETE FROM removed_sources')
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,NULL,'pending',0)",(h,));check(c,'no_success')
  c.execute('UPDATE sources SET success=?',(now,));check(c,'peer_missing_or_invalid')
  c.execute('UPDATE sources SET peer=?',(peer,));check(c,'not_observed')
  c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'PRIVATE','wrong',1)",(peer,));check(c,'username_mismatch')
  c.execute('UPDATE channel_info SET username=?,public_broadcast=0',(h,));check(c,'not_public_broadcast')
  c.execute('UPDATE channel_info SET public_broadcast=1');check(c,'catalog_missing')
  c.execute("INSERT INTO catalog VALUES(?, 'tg', 'PRIVATE')",('tg:'+h,));check(c,'catalog_invalid')
  c.execute('UPDATE catalog SET payload=?',(json.dumps({**item,'ingest_mode':'private'}),));check(c,'catalog_policy')
  c.execute('UPDATE catalog SET payload=?',(json.dumps(item),));r=check(c,'ok')
  assert r['window_days']==3 and r['hot_retention_days']==3 and not r['window_partial']
  assert m.editorial_official_tg_desk(c,now,7)['window_partial']
  # Legacy candidate remains supported, explicit exclusion wins.
  legacy={k:v for k,v in item.items() if k!='ingest_mode'};legacy['status']='candidate'
  c.execute('UPDATE catalog SET payload=?',(json.dumps(legacy),));check(c,'ok')
  c.execute('UPDATE catalog SET payload=?',(json.dumps({**legacy,'status':'excluded'}),));check(c,'catalog_policy')
  c.execute('UPDATE catalog SET payload=?',(json.dumps(item),));check(c,'ok')
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?, 'OK',?)",(h.upper(),peer,now))
  check(c,'ambiguous_source')
  c.execute('DELETE FROM sources WHERE name=?',(h.upper(),));check(c,'ok')
  c.execute('INSERT INTO removed_sources VALUES(?)',(h,));check(c,'removed')
  from panel_ui import editorial_official_tg_html
  assert 'Источник исключён' in editorial_official_tg_html(m.editorial_official_tg_desk(c,now))
 print('PASS official single-source safe diagnosis, no IDs/payloads, legacy policy, explicit exclusions, truthful hot window')
