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
 body='Здравствуйте, ваша жалоба принята, ознакомьтесь с ответом.'
 src=dict(text_content=body,html_content='<p>'+body+'</p>',create_date=now-10)
 os.environ.pop('ARZPULSE_FORUM_SHADOW_V7',None);os.environ.pop('ARZPULSE_FORUM_SHADOW_V8',None)
 with m.db() as c:
  token=m.knowledge_forum_ingest(c,'forum_thread','901','11',1,'reply_statement',src,now)
  oldfacts=c.execute('SELECT kind,value FROM knowledge_forum_facts WHERE token=?',(token,)).fetchall()
  assert not m.forum_shadow_v8_summary(c,now)['available']
  assert not c.execute("SELECT 1 FROM sqlite_master WHERE name='knowledge_forum_shadow_v8'").fetchone()
 os.environ['ARZPULSE_FORUM_SHADOW_V7']='local-shadow-v7';os.environ['ARZPULSE_FORUM_SHADOW_V8']='local-shadow-v8'
 m.forum_shadow_v7_capacity=lambda:True;m.forum_shadow_v8_capacity=lambda:False
 with m.db() as c:
  assert m.knowledge_forum_ingest(c,'forum_thread','901','11',1,'reply_statement',src,now)==token
  assert not m.forum_shadow_v8_summary(c,now)['available']
 m.forum_shadow_v8_capacity=lambda:True
 from cases.decisions.candidate_v8 import compare
 embedded,version=m._forum_v8_embedded();assert version=='forum_candidate_v8'
 for t in (body,'Блокировка аккаунта отменена.','Жалоба принята. Жалоба отклонена.','Если жалоба принята.','Меня забанили на 7 дней.'):
  for role in ('reply_statement','original_statement'):assert embedded(t,t,role)==compare(t,t,role)
 with m.db() as c:
  assert m.knowledge_forum_ingest(c,'forum_thread','901','11',1,'reply_statement',src,now)==token
  assert c.execute('SELECT kind,value FROM knowledge_forum_facts WHERE token=?',(token,)).fetchall()==oldfacts
  assert ('candidate_clause','complaint_accepted') in set(c.execute('SELECT kind,value FROM knowledge_forum_shadow_v8_candidates WHERE token=?',(token,)))
  summary=m.forum_shadow_v8_summary(c,now)
  assert summary['current_observations']==1 and summary['totals']['paired_observations']==1 and summary['totals']['paired_v8_only']==1 and not summary['publication_ready'],summary
  assert 'Здравствуйте' not in repr(c.execute('SELECT * FROM knowledge_forum_shadow_v8_candidates').fetchall())
  assert m.knowledge_forum_ingest(c,'forum_thread','901','11',1,'reply_statement',src,now+1)==token
  assert c.execute('SELECT count(*) FROM knowledge_forum_shadow_v8').fetchone()[0]==1
  m.FORUM_SHADOW_V8_MAX_ROWS=1
  capped=m.knowledge_forum_ingest(c,'forum_thread','901','12',1,'reply_statement',src,now)
  assert not c.execute('SELECT 1 FROM knowledge_forum_shadow_v8 WHERE token=?',(capped,)).fetchone()
  m.FORUM_SHADOW_V8_MAX_ROWS=512
  from unittest.mock import patch
  with patch.object(m,'_forum_v8_embedded',side_effect=RuntimeError('synthetic')):
   fail=m.knowledge_forum_ingest(c,'forum_thread','901','13',1,'reply_statement',src,now)
  assert c.execute('SELECT 1 FROM knowledge_forum_observations WHERE token=?',(fail,)).fetchone()
  assert not c.execute('SELECT 1 FROM knowledge_forum_shadow_v8 WHERE token=?',(fail,)).fetchone()
  mismatch= m.knowledge_forum_ingest(c,'forum_thread','901','14',1,'reply_statement',dict(src,html_content='<p>Жалоба отклонена.</p>'),now)
  assert c.execute('SELECT candidate_count FROM knowledge_forum_shadow_v8 WHERE token=?',(mismatch,)).fetchone()[0]==0
  c.execute("UPDATE external_entries SET revision=2 WHERE remote_id='901' AND provider='forum_thread'")
  assert m.forum_shadow_v8_summary(c,now)['current_observations']==0
 os.environ.pop('ARZPULSE_FORUM_SHADOW_V7',None);os.environ.pop('ARZPULSE_FORUM_SHADOW_V8',None)
 print('V8 paired shadow PASS: off, capacity, exact embed parity, candidate not fact, idempotent, stale, isolation, cap, representation disagreement; $0')
