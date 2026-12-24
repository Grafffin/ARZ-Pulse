"""Exercise the real scheduler and SQLite. No external requests."""
import datetime,importlib.util,json,pathlib,shutil,sys,tempfile,time,types
if sys.platform=='win32':sys.modules['resource']=types.ModuleType('resource')
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600)
 if sys.platform=='win32':m.external_forum_key=lambda:'a'*32
 m.external_forum_enable(True)
 now=int(time.time());root='https://forum.arizona-rp.com/threads/'
 def stamp(delta):return datetime.datetime.fromtimestamp(now+delta,datetime.timezone.utc).isoformat()
 def seed(c,tid,old=True):
  tid=str(tid);pid=str(int(tid)+1000);orig=str(int(tid)+2000)
  c.execute("INSERT INTO external_entries(provider,remote_id,title,url,first_seen,last_seen,revision,published_label,flags) VALUES('forum_thread',?,'Fixture',?,?,?,1,?,'Drake · Жалоба: заявление, не доказанный факт · Закрыта')",(tid,root+tid+'/',now-500,now,stamp(-100)))
  c.execute("INSERT INTO external_refs VALUES('forum.3630','forum_thread',?,?)",(tid,now))
  c.execute("INSERT INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,status,reply_date,reply_url,reply_label) VALUES(?,'forum.3630','forum_thread',1,'Fixture','done',?,?,?,?, 'Закрыта',?,?,?)",(tid,now,now,orig,pid,stamp(-int(tid)),root+tid+'/post-'+pid,'Решение не распознано · читать оригинал'))
  if not old:c.execute("INSERT INTO forum_reply_review_attempt VALUES(?,'forum_thread',1,?)",(tid,now))
 with m.db() as c:
  seed(c,100,False)
  snapshot=c.execute('SELECT * FROM forum_details').fetchone()
  assert m.forum_missing_original(c,now)[0]=='100'
  # Exact timestamps, ID and manual-review exclusion are independent.
  c.execute("UPDATE forum_details SET reply_date=? WHERE thread_id='100'",(stamp(-100)[:10],))
  assert not m.forum_missing_original(c,now)
  c.execute("UPDATE forum_details SET reply_date=? WHERE thread_id='100'",(stamp(-100),))
  c.execute("UPDATE forum_details SET original_id=post_id WHERE thread_id='100'")
  assert not m.forum_missing_original(c,now)
  c.execute("UPDATE forum_details SET original_id='2100' WHERE thread_id='100'")
  c.execute("INSERT INTO editorial_manual_complaint VALUES('forum:100','1100',1,'fixture',?,0,?)",(stamp(-100),now))
  assert not m.forum_missing_original(c,now)
  c.execute("DELETE FROM editorial_manual_complaint WHERE event_id='forum:100'")
  c.execute("INSERT INTO forum_listing_versions VALUES('forum_thread','100',1,'',1,?)",(now,))
  assert not m.forum_missing_original(c,now)
  c.execute('DELETE FROM forum_listing_versions')
  c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
  assert not m.forum_missing_original(c,now)
  c.execute("UPDATE external_sources SET enabled=1 WHERE id='forum.3630'")
 with m.db() as c:c.execute('UPDATE forum_budget SET cooldown=? WHERE id=1',(now+15,))
 m.external_forum_request=lambda *a:(_ for _ in ()).throw(AssertionError('network during cooldown'))
 assert not m.external_forum_detail_primary_tick(now)
 with m.db() as c:c.execute('UPDATE forum_budget SET cooldown=0 WHERE id=1')
 m.external_forum_request=lambda *a:(429,{'Retry-After':'600'},'')
 assert m.external_forum_detail_primary_tick(now)
 with m.db() as c:
  assert m.forum_missing_original(c,now)
  assert c.execute('SELECT cooldown FROM forum_budget WHERE id=1').fetchone()[0]>=now+600
 assert not m.external_forum_detail_primary_tick(now)
 # A fresh connection/reopened DB must respect the persisted provider deadline.
 with m.db() as reopened:
  deadline=reopened.execute('SELECT cooldown FROM forum_budget WHERE id=1').fetchone()[0]
 assert m.external_forum_reserve(now+30)==('wait',deadline)
 restarted=importlib.util.module_from_spec(spec);spec.loader.exec_module(restarted)
 assert restarted.external_forum_reserve(now+30)==('wait',deadline)
 restarted.c.close()

 # Subsequent cases use a simulated reservation after exercising real pacing.
 m.external_forum_reserve=lambda t:('fetch',0)
 calls=[]
 def request(url,key):
  calls.append(url)
  pid=int(url.rsplit('/',1)[1]);tid=pid-2000
  data=dict(id=pid,url=root+str(tid)+'/post-'+str(pid),thread=dict(id=tid,is_closed=True),
            create_date=now-500,text_content='Бан на 30 дней.',html_content='<p>Бан на 30 дней.</p>')
  if tid==101:data['thread']['id']=999
  if tid==102:data['create_date']=now-1
  if tid==103:
   with m.db() as other:other.execute("UPDATE external_entries SET revision=2 WHERE remote_id='103'")
   other.close()
  if tid==104:data['thread']['is_closed']=False
  if tid==105:data.update(text_content='',html_content='')
  return 200,{},json.dumps(dict(status='success',data=data))
 m.external_forum_request=request
 assert m.external_forum_detail_primary_tick(now)
 assert len(calls)==1 and calls[0].endswith('/forum/post/2100'),calls
 with m.db() as c:
  assert c.execute('SELECT * FROM forum_details').fetchone()==snapshot
  assert not m.forum_missing_original(c,now)
  assert c.execute('SELECT post_id,role,shape FROM knowledge_forum_observations').fetchall()==[('2100','original_statement','both')]
  assert c.execute("SELECT value FROM knowledge_forum_facts WHERE kind='penalty_duration_mentioned'").fetchone()==('ban:30:days',)
  c.execute('DELETE FROM forum_original_review_attempt')
  assert not m.forum_missing_original(c,now)
 for tid in (101,102,104,105,103):
  with m.db() as c:seed(c,tid,False)
  assert m.external_forum_detail_primary_tick(now)
  with m.db() as c:
   assert not m.forum_missing_original(c,now)
   assert c.execute('SELECT count(*) FROM knowledge_forum_observations').fetchone()==(1,)
   assert c.execute('SELECT phase,post_id FROM forum_details WHERE thread_id=?',(str(tid),)).fetchone()==('done',str(tid+1000))
 assert len(calls)==6
 assert m.forum_original_metrics(c)==dict(dispatched=7,rate_limited=1,auth=0,failed=4,stale=1,both=1,partial=0)
 # T04: auth failure is access loss, not an external tombstone or decision.
 with m.db() as auth:
  # Clear previous fixture queue entries, not production data.
  auth.execute("DELETE FROM forum_details")
  auth.execute("DELETE FROM external_entries")
  auth.execute("DELETE FROM external_refs")
  seed(auth,106,False)
  original_row=auth.execute("SELECT * FROM external_entries WHERE remote_id='106'").fetchone()
 m.external_forum_request=lambda *a:(403,{},'')
 assert m.external_forum_detail_primary_tick(now)
 with m.db() as auth:
  assert auth.execute("SELECT * FROM external_entries WHERE remote_id='106'").fetchone()==original_row
  assert auth.execute("SELECT enabled,status FROM external_sources WHERE id='forum.3630'").fetchone()==(0,'HTTP 403 — проверьте доступ')
  assert auth.execute("SELECT count(*) FROM knowledge_forum_observations WHERE thread_id='106'").fetchone()==(0,)
  assert not m.forum_missing_original(auth,now)
  assert m.forum_original_metrics(auth)['auth']==1,m.forum_original_metrics(auth)
 # Re-enable only the disposable fixture, then T08: two forms with different
 # durations must produce one observation and an explicit open review signal.
 with m.db() as z:
  z.execute("UPDATE external_sources SET enabled=1 WHERE id='forum.3630'")
  z.execute("INSERT INTO forum_original_review_attempt VALUES('106','forum_thread',1,?)",(now,))
  seed(z,107,False)
 def divergent(url,key):
  pid=int(url.rsplit('/',1)[1]);tid=pid-2000
  assert tid==107
  return 200,{},json.dumps(dict(status='success',data=dict(id=pid,url=root+str(tid)+'/post-'+str(pid),
      thread=dict(id=tid,is_closed=True),create_date=now-500,text_content='Бан на 30 дней.',
      html_content='<p>Бан на 7 дней.</p>')))
 m.external_forum_request=divergent
 assert m.external_forum_detail_primary_tick(now)
 with m.db() as z:
  token=z.execute("SELECT token FROM knowledge_forum_observations WHERE thread_id='107' AND role='original_statement'").fetchone()[0]
  assert z.execute("SELECT count(*) FROM knowledge_forum_observations WHERE thread_id='107' AND role='original_statement'").fetchone()==(1,)
  assert not z.execute("SELECT 1 FROM knowledge_forum_facts WHERE token=? AND kind='penalty_duration_mentioned'",(token,)).fetchone()
  assert z.execute("SELECT kind FROM knowledge_forum_pair_conflicts WHERE token=?",(token,)).fetchone()==('duration_conflict_v1',)
  case=m.forum_case_timeline(z,'forum:107',now)
  assert case['review_checks']==[dict(reason='duration_representation_mismatch',source_tokens=[token])]
  assert case['outcome_conflict'] and not case['authority_verified']
  # Actual persisted conflict must appear in the human HTML, and prevent draft.
  reply=dict(create_date=now-107,text_content='Жалоба принята.',html_content='<p>Жалоба принята.</p>')
  chosen=m.knowledge_forum_ingest(z,'forum_thread','107','1107',1,'reply_statement',reply,now)
  m.forum_case_reply_store(z,chosen,reply,'same','same_label',now)
  z.commit()
  m.editorial_reconcile(now)
  rev=z.execute("SELECT revision FROM editorial_events WHERE event_id='forum:107'").fetchone()[0]
  brief=m.editorial_brief('forum:107',rev)
  assert brief['local_editorial_outline'] is None
  from panel_ui import editorial_brief_html
  html=editorial_brief_html(brief)
  assert 'разные сроки наказания' in html and 'Исходное заявление от' in html
  desk=m.editorial_newsdesk_read(z,now)
  assert any(r.get('reason')=='complaint_review_required' and 'forum%3A107' in r['href'] for r in desk['research']),desk
  assert not any('forum%3A107' in r.get('href','') for r in desk['primary'])

  # A second identical observation doesn't add a second conflict or source.
  data=dict(create_date=now-500,text_content='Бан на 30 дней.',html_content='<p>Бан на 7 дней.</p>')
  assert m.knowledge_forum_ingest(z,'forum_thread','107','2107',1,'original_statement',data,now)==token
  assert z.execute("SELECT count(*) FROM knowledge_forum_pair_conflicts WHERE token=?",(token,)).fetchone()==(1,)
  # An explicitly coherent new revision of the same post clears the current
  # conflict while retaining the historical marker.
  corrected=dict(data,html_content='<p>Бан на 30 дней.</p>')
  token2=m.knowledge_forum_ingest(z,'forum_thread','107','2107',1,'original_statement',corrected,now)
  assert token2!=token and not m.forum_case_timeline(z,'forum:107',now)['outcome_conflict']
  assert z.execute("SELECT count(*) FROM knowledge_forum_pair_conflicts WHERE token=?",(token,)).fetchone()==(1,)
 assert not m.forum_pair_duration_conflict(m.forum_statement_literals('Бан на 1 час.'),m.forum_statement_literals('Бан на 60 минут.'))
 assert not m.forum_pair_duration_conflict(m.forum_statement_literals('Бан на 30 дней.'),m.forum_statement_literals('Пункт 2.3.'))
 c.close()
 m.c.close()
 import gc
 gc.collect()
