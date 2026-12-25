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
 lease=dict(start=now-1,end=now+3600,sources=['forum.3630'],max_rows=128)
 os.environ['ARZPULSE_FORUM_SHADOW_V8_LEASE']=json.dumps(lease)
 assert not m.forum_shadow_v8_enabled(now) # old switch must not activate
 os.environ['ARZPULSE_FORUM_SHADOW_V8']='local-shadow-v8-leased-v1'
 assert m.forum_shadow_v8_enabled(now)
 assert m.forum_shadow_v8_lease_summary(now)['source_count']==1
 for invalid in (dict(lease,end=now),dict(lease,start=now+1),dict(lease,end=now+21600),dict(lease,max_rows=129),dict(lease,max_rows=True),dict(lease,sources=[]),dict(lease,sources=['forum.3767']),dict(lease,sources=['forum.3630','forum.3630']),dict(lease,sources=['unknown']),dict(lease,sources=[x for x,v in m.EXT_FORUM_CONFIG.items() if v['kind']=='complaint'][:9]),dict(lease,extra=1)):
  os.environ['ARZPULSE_FORUM_SHADOW_V8_LEASE']=json.dumps(invalid)
  assert not m.forum_shadow_v8_enabled(now),invalid
 os.environ['ARZPULSE_FORUM_SHADOW_V8_LEASE']='{"start":1,"start":2}'
 assert not m.forum_shadow_v8_enabled(now)
 os.environ['ARZPULSE_FORUM_SHADOW_V8_LEASE']=json.dumps(lease)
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
  assert summary['totals']['paired_legacy_observations']==1 and summary['totals']['paired_disposition_v8_only']==1,summary
  assert 'Здравствуйте' not in repr(c.execute('SELECT * FROM knowledge_forum_shadow_v8_candidates').fetchall())
  assert m.knowledge_forum_ingest(c,'forum_thread','901','11',1,'reply_statement',src,now+1)==token
  assert c.execute('SELECT count(*) FROM knowledge_forum_shadow_v8').fetchone()[0]==1
  m.FORUM_SHADOW_V8_MAX_ROWS=1
  capped=m.knowledge_forum_ingest(c,'forum_thread','901','12',1,'reply_statement',src,now)
  assert not c.execute('SELECT 1 FROM knowledge_forum_shadow_v8 WHERE token=?',(capped,)).fetchone()
  m.FORUM_SHADOW_V8_MAX_ROWS=128
  def absent(pid,role='reply_statement'):
   tok=m.knowledge_forum_ingest(c,'forum_thread','901',pid,1,role,src,now)
   assert not c.execute('SELECT 1 FROM knowledge_forum_shadow_v8 WHERE token=?',(tok,)).fetchone()
  absent('21','original_statement')
  os.environ['ARZPULSE_FORUM_SHADOW_V8_LEASE']=json.dumps(dict(lease,sources=['forum.1202']))
  absent('22') # outside scope
  os.environ['ARZPULSE_FORUM_SHADOW_V8_LEASE']=json.dumps(lease)
  c.execute("INSERT INTO external_refs VALUES('forum.1202','forum_thread','901',?)",(now,))
  absent('23') # mixed scope is not admissible
  c.execute("DELETE FROM external_refs WHERE source_id='forum.1202' AND remote_id='901'")
  flags=c.execute("SELECT flags FROM external_entries WHERE provider='forum_thread' AND remote_id='901'").fetchone()[0]
  c.execute("UPDATE external_entries SET flags=? WHERE provider='forum_thread' AND remote_id='901'",(flags.replace('Закрыта','Открыта'),))
  absent('24')
  c.execute("UPDATE external_entries SET flags=? WHERE provider='forum_thread' AND remote_id='901'",(flags,))
  c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
  absent('26')
  c.execute("UPDATE external_sources SET enabled=1 WHERE id='forum.3630'")
  os.environ['ARZPULSE_FORUM_SHADOW_V8_LEASE']=json.dumps(dict(lease,end=now))
  absent('25')
  os.environ['ARZPULSE_FORUM_SHADOW_V8_LEASE']=json.dumps(dict(lease,end=now+3599))
  absent('27') # cannot mix an independently activated/renewed cohort
  os.environ['ARZPULSE_FORUM_SHADOW_V8_LEASE']=json.dumps(lease)
  assert m.forum_shadow_v8_summary(c,now)['recorded_cohort']['policy_sha256']==m.forum_shadow_v8_lease_summary(now)['policy_sha256']
  from unittest.mock import patch
  with patch.object(m,'_forum_v8_embedded',side_effect=RuntimeError('synthetic')):
   fail=m.knowledge_forum_ingest(c,'forum_thread','901','13',1,'reply_statement',src,now)
  assert c.execute('SELECT 1 FROM knowledge_forum_observations WHERE token=?',(fail,)).fetchone()
  assert not c.execute('SELECT 1 FROM knowledge_forum_shadow_v8 WHERE token=?',(fail,)).fetchone()
  def expires(raw,visible,role):
   os.environ['ARZPULSE_FORUM_SHADOW_V8_LEASE']=json.dumps(dict(lease,end=now))
   return compare(raw,visible,role)
  with patch.object(m,'_forum_v8_embedded',return_value=(expires,version)):
   absent('28')
  os.environ['ARZPULSE_FORUM_SHADOW_V8_LEASE']=json.dumps(lease)
  mismatch= m.knowledge_forum_ingest(c,'forum_thread','901','14',1,'reply_statement',dict(src,html_content='<p>Жалоба отклонена.</p>'),now)
  assert c.execute('SELECT candidate_count FROM knowledge_forum_shadow_v8 WHERE token=?',(mismatch,)).fetchone()[0]==0
  c.execute("UPDATE external_entries SET revision=2 WHERE remote_id='901' AND provider='forum_thread'")
  assert m.forum_shadow_v8_summary(c,now)['current_observations']==0
 os.environ.pop('ARZPULSE_FORUM_SHADOW_V7',None);os.environ.pop('ARZPULSE_FORUM_SHADOW_V8',None);os.environ.pop('ARZPULSE_FORUM_SHADOW_V8_LEASE',None)
 print('V8 paired shadow PASS: off, capacity, exact embed parity, candidate not fact, idempotent, stale, isolation, cap, representation disagreement; $0')
