"""Official-source historical snapshot and literal fact extraction, zero API."""
import datetime, hashlib, importlib.util, json, pathlib, shutil, sys, tempfile, time, types
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(time.time());peer=-1001234567890;h=m.EDITORIAL_OFFICIAL_TG_HANDLE
 item=dict(id='tg:'+h,platform='tg',handle=h,url='https://t.me/'+h,status='active_verified',ingest_mode='public_posts_only')
 e=types.SimpleNamespace(username=h,usernames=[],broadcast=True)
 body='Стартует акция. x3, до x4, до 31 декабря. 7 дней. Уровень 10+. Аккаунт старше недели. https://youtu.be/AbCdEf12345 SECRET_FIXTURE_NOT_STORED'
 with m.db() as c:
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(h,peer,now))
  c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,1)",(peer,h))
  c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)))
  for mid,text,ts,rev in ((11,body,now-100,1),(12,'Напоминаем: до x5, 21 день',now-50,None),(13,'анонс',now-40,None),(14,'x99',now-4*86400,1)):
   c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer,mid,ts,text))
   if rev:c.execute("INSERT INTO message_lifecycle(chat,id,revision) VALUES(?,?,?)",(peer,mid,rev))
  c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer-1,15,now-10,'x98'))
  assert m.knowledge_official_sync(c,now)==0
  assert m.official_tg_observe(c,h,peer,peer,e,now)
  assert m.knowledge_official_sync(c,now)==3
  assert m.knowledge_official_sync(c,now)==0
  assert m.knowledge_official_summary(c)['documents']=={'legacy_snapshot':2,'observed_current':1}
  doc=f'official_tg:{-peer}:11'
  rows=c.execute("SELECT kind,value,qualifier,start_offset,end_offset,locator_sha256 FROM knowledge_claims WHERE doc_id=?",(doc,)).fetchall()
  values={(k,v,q) for k,v,q,*_ in rows}
  for val in [('multiplier','3','mentioned'),('multiplier','4','up_to_mentioned'),('date_mentioned','--12-31','year_unspecified'),('duration_mentioned','7:days','mentioned'),('level_threshold_mentioned','10','minimum_mentioned'),('account_age_days_mentioned','7','strictly_older_mentioned'),('video_pointer','https://www.youtube.com/watch?v=AbCdEf12345','direct_link_only')]:assert val in values,(val,values)
  for _,_,_,a,b,sha in rows:assert hashlib.sha256(body[a:b].encode()).hexdigest()==sha
  assert not any('SECRET_FIXTURE_NOT_STORED' in repr(list(c.execute('SELECT * FROM '+table))) for table in ('knowledge_documents','knowledge_revisions','knowledge_claims'))
  assert not m.knowledge_official_extract('https://evil.invalid/?q=https://youtu.be/AbCdEf12345')
  desk=m.editorial_official_tg_desk(c,now)
  assert len(desk['items'])==3 and sum(x['revision'] is None for x in desk['items'])==2
  from panel_ui import editorial_official_tg_html
  rendered=editorial_official_tg_html(desk)
  assert 'локальный снимок · не перепроверен' in rendered and 'Видео, указанное в объявлении' in rendered
  assert all(not p['local_event_id'].endswith(':12') for p in m._model_official_candidates(c,now,4,False))
  c.execute("UPDATE messages SET text='редакция x6' WHERE chat=? AND id=11",(peer,));c.execute("UPDATE message_lifecycle SET revision=2 WHERE chat=? AND id=11",(peer,))
  assert m.knowledge_official_sync(c,now)==1
  assert c.execute("SELECT count(*) FROM knowledge_revisions WHERE doc_id=?",(doc,)).fetchone()[0]==2
  assert c.execute("SELECT value FROM knowledge_claims k JOIN knowledge_documents d ON k.doc_id=d.doc_id AND k.token=d.token WHERE d.doc_id=? AND k.kind='multiplier'",(doc,)).fetchall()==[('6',)]
  c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=11",(peer,));m.knowledge_official_sync(c,now)
  assert c.execute("SELECT state FROM knowledge_documents WHERE doc_id=?",(doc,)).fetchone()==('withdrawn',)
  assert m.knowledge_official_summary(c)['current_claims']==0
  c.execute("DELETE FROM official_tg_identity");m.knowledge_official_sync(c,now)
  assert m.knowledge_official_summary(c)['documents']=={'proof_unavailable':2,'withdrawn':1}
  assert c.execute('PRAGMA integrity_check').fetchone()==('ok',)
  m.knowledge_official_sync(c,now+31*86400)
  assert m.knowledge_official_summary(c)==dict(documents={},revisions=0,claims={},current_claims=0,legacy_claims=0)
 print('T5/T8 pilot PASS: 3 snapshots, 2 explicitly unversioned, immutable evidence locators, literal values, exact link, edit/withdrawal, proof/private/retention guards; zero API')
