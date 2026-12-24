import importlib.util,json,pathlib,shutil,sys,tempfile,time,types,os,hashlib
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(time.time());key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 rows=m.external_forum_list(json.dumps({'status':'success','data':[dict(thread_id=901,thread_title='fixture case',is_closed=True,last_message_date=now-10)]}),server='Drake')
 assert m.external_save('forum.3630',rows,{},now)
 body='Меня забанили на 7 дней за использование читов по пункту 3.1.'
 reply='Блокировка аккаунта отменена.'
 src=dict(text_content=body,html_content='<p>'+body+'</p>',create_date=now-500)
 rsp=dict(text_content=reply,html_content='<p>'+reply+'</p>',create_date=now-10)
 os.environ.pop('ARZPULSE_FORUM_SHADOW_V7',None)
 with m.db() as c:
  old=m.knowledge_forum_ingest(c,'forum_thread','901','11',1,'original_statement',src,now)
  oldfacts=c.execute('SELECT kind,value FROM knowledge_forum_facts WHERE token=?',(old,)).fetchall()
  assert not m.forum_shadow_v7_summary(c,now)['available']
  assert not c.execute("SELECT 1 FROM sqlite_master WHERE name='knowledge_forum_shadow_v7'").fetchone()
 os.environ['ARZPULSE_FORUM_SHADOW_V7']='local-shadow-v7'
 with m.db() as c:
  m.forum_shadow_v7_capacity=lambda:False
  m.knowledge_forum_ingest(c,'forum_thread','901','11',1,'original_statement',src,now)
  assert not m.forum_shadow_v7_summary(c,now)['available']
 m.forum_shadow_v7_capacity=lambda:True
 from cases.decisions.collector_adapter import compare
 embedded,version=m._forum_v7_embedded();assert version=='forum_k1_shadow_v7'
 for t in (body,reply,'Жалоба принята. Жалоба отклонена.','Если жалоба принята.','Бан навсегда.'):
  for role in ('reply_statement','original_statement'):assert embedded(t,t,role)==compare(t,t,role)
 with m.db() as c:
  same=m.knowledge_forum_ingest(c,'forum_thread','901','11',1,'original_statement',src,now)
  assert same==old and c.execute('SELECT kind,value FROM knowledge_forum_facts WHERE token=?',(old,)).fetchall()==oldfacts
  token=m.knowledge_forum_ingest(c,'forum_thread','901','12',1,'reply_statement',rsp,now)
  assert c.execute("SELECT count(*) FROM knowledge_forum_shadow_v7").fetchone()[0]==2
  facts=set(c.execute('SELECT kind,value FROM knowledge_forum_shadow_v7_facts WHERE token=?',(old,)))
  assert ('penalty_game_reason_mentioned','использование читов') in facts and ('penalty_duration_mentioned','ban:7:days') in facts
  assert ('reply_decision_mentioned','sanction:revoked') in set(c.execute('SELECT kind,value FROM knowledge_forum_shadow_v7_facts WHERE token=?',(token,)))
  assert m.knowledge_forum_ingest(c,'forum_thread','901','12',1,'reply_statement',rsp,now+1)==token
  assert c.execute("SELECT count(*) FROM knowledge_forum_shadow_v7").fetchone()[0]==2
  summary=m.forum_shadow_v7_summary(c,now);assert summary['current_observations']==2 and summary['totals']['with_additional']==2 and not summary['publication_ready'],summary
  assert 'Меня забанили' not in repr(c.execute('SELECT * FROM knowledge_forum_shadow_v7_facts').fetchall())
  m.FORUM_SHADOW_V7_MAX_ROWS=2
  capped=m.knowledge_forum_ingest(c,'forum_thread','901','14',1,'reply_statement',dict(rsp,text_content='Жалоба принята.',html_content='<p>Жалоба принята.</p>'),now)
  assert not c.execute('SELECT 1 FROM knowledge_forum_shadow_v7 WHERE token=?',(capped,)).fetchone()
  m.FORUM_SHADOW_V7_MAX_ROWS=512
  # A shadow failure cannot roll back the existing source row or promote a claim.
  from unittest.mock import patch
  with patch.object(m,'_forum_v7_embedded',side_effect=RuntimeError('synthetic')):
   fail=m.knowledge_forum_ingest(c,'forum_thread','901','13',1,'reply_statement',dict(rsp,text_content='Наказание снято.',html_content='<p>Наказание снято.</p>'),now)
  assert c.execute('SELECT 1 FROM knowledge_forum_observations WHERE token=?',(fail,)).fetchone()
  assert not c.execute('SELECT 1 FROM knowledge_forum_shadow_v7 WHERE token=?',(fail,)).fetchone()
  assert c.execute("SELECT value FROM counters WHERE name='forum_shadow_v7_error'").fetchone()[0]==1
  c.execute("UPDATE external_entries SET revision=2 WHERE remote_id='901' AND provider='forum_thread'")
  assert m.forum_shadow_v7_summary(c,now)['current_observations']==0
 os.environ.pop('ARZPULSE_FORUM_SHADOW_V7',None)
 print('V7 shadow PASS: default off, existing token replay, added typed mentions, no raw content, isolated failure, stale exclusion; $0')
