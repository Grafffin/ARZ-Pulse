"""Recheck a cached exact reply once, not three separate API calls."""
import datetime,importlib.util,json,pathlib,shutil,sys,tempfile,time,types
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());root='https://forum.arizona-rp.com/threads/'
 def stamp(delta):return datetime.datetime.fromtimestamp(now+delta,datetime.timezone.utc).isoformat()
 def seed(c,tid,old=True):
  tid=str(tid);pid=str(int(tid)+1000);orig=str(int(tid)+2000)
  c.execute("INSERT INTO external_entries(provider,remote_id,title,url,first_seen,last_seen,revision,published_label,flags) VALUES('forum_thread',?,'Fixture',?,?,?,1,?,'Drake · Жалоба: заявление, не доказанный факт · Закрыта')",(tid,root+tid+'/',now-500,now,stamp(-100)))
  c.execute("INSERT INTO external_refs VALUES('forum.3630','forum_thread',?,?)",(tid,now))
  c.execute("INSERT INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,status,reply_date,reply_url,reply_label) VALUES(?,'forum.3630','forum_thread',1,'Fixture','done',?,?,?,?, 'Закрыта',?,?,?)",(tid,now,now,orig,pid,stamp(-int(tid)),root+tid+'/post-'+pid,'Решение не распознано · читать оригинал'))
  if not old:c.execute("INSERT INTO forum_reply_review_attempt VALUES(?,'forum_thread',1,?)",(tid,now))
 with m.db() as c:
  seed(c,100);seed(c,101,False);seed(c,102)
  before=list(c.iterdump());row=m.forum_requeue_closed_unrecognized(c,now);assert row[0]=='100' and row[4]=='done'
  assert list(c.iterdump())==before
  c.execute("INSERT INTO counters VALUES('forum_fair_start_seq',1)")
  # Fresh competitor: wheel reserves one existing slot for cached recheck.
  c.execute("INSERT INTO external_entries(provider,remote_id,title,url,first_seen,last_seen,revision,published_label,flags) VALUES('forum_thread','200','Fresh',?,?,?,1,?,'Drake · Жалоба: заявление, не доказанный факт · Открыта')",(root+'200/',now,now,stamp(-20)))
  c.execute("INSERT INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated) VALUES('200','forum.3630','forum_thread',1,'Fresh','thread',?,?)",(now,now))
  before=list(c.iterdump())
 m.external_forum_reserve=lambda t:('wait',t+15)
 m.external_forum_request=lambda *args:(_ for _ in ()).throw(AssertionError('request during wait'))
 assert not m.external_forum_detail_tick(now)
 with m.db() as c:assert before==list(c.iterdump())
 calls=[]
 def request(url,key):
  calls.append(url)
  pid=int(url.rsplit('/',1)[-1]);tid=pid-1000
  data=dict(id=pid,url=root+str(tid)+'/post-'+str(pid),thread=dict(id=tid,is_closed=True),create_date=now-tid,text_content='Блокировка аккаунта снята.',html_content='<p>Блокировка аккаунта снята.</p>')
  return 200,{},json.dumps(dict(status='success',data=data))
 m.external_forum_reserve=lambda t:('fetch',0);m.external_forum_request=request
 assert m.external_forum_detail_tick(now)
 assert len(calls)==1 and calls[0].endswith('/forum/post/1100'),calls
 with m.db() as c:
  case=m.forum_case_timeline(c,'forum:100',now);packet=m.forum_case_editorial_packet(case,now)
  assert packet and any(x['value']=='penalty_removed' for x in packet['claims']) and 'explicit_disposition_missing' in packet['missing'],packet
  assert c.execute("SELECT phase,original_id,post_id FROM forum_details WHERE thread_id='100'").fetchone()==('done','2100','1100')
  assert m.forum_requeue_closed_unrecognized(c,now)[0]=='102' # skips already attempted
  c.execute("UPDATE counters SET value=1 WHERE name='forum_fair_start_seq'")
 # A transient error never destroys the cached source. A 429 never marks a recheck complete.
 m.external_forum_request=lambda *a:(429,{'Retry-After':'60'},'')
 assert m.external_forum_detail_tick(now)
 with m.db() as c:
  assert m.forum_requeue_closed_unrecognized(c,now)[0]=='102'
  assert not c.execute("SELECT 1 FROM forum_reply_review_attempt WHERE thread_id='102'").fetchone()
  c.execute("UPDATE counters SET value=1 WHERE name='forum_fair_start_seq'")
 m.external_forum_request=lambda *a:(500,{},'')
 assert m.external_forum_detail_tick(now)
 with m.db() as c:
  assert m.forum_requeue_closed_unrecognized(c,now) is None
  assert c.execute("SELECT phase,reply_label FROM forum_details WHERE thread_id='102'").fetchone()==('done','Решение не распознано · читать оригинал')
 # Same ID but inconsistent source date cannot become a current disposition.
 with m.db() as c:
  seed(c,103)
  c.execute("UPDATE counters SET value=1 WHERE name='forum_fair_start_seq'")
 def wrong_date(url,key):
  data=dict(id=1103,url=root+'103/post-1103',thread=dict(id=103,is_closed=True),create_date=now-999,text_content='Жалоба принята.',html_content='<p>Жалоба принята.</p>')
  return 200,{},json.dumps(dict(status='success',data=data))
 m.external_forum_request=wrong_date
 assert m.external_forum_detail_tick(now)
 with m.db() as c:
  assert c.execute("SELECT reply_label FROM forum_details WHERE thread_id='103'").fetchone()[0].startswith('Дата ответа расходится')
  assert not c.execute("SELECT 1 FROM knowledge_forum_observations WHERE thread_id='103'").fetchone()
  seed(c,104)
  c.execute("UPDATE counters SET value=1 WHERE name='forum_fair_start_seq'")
 def missing_status(url,key):
  data=dict(id=1104,url=root+'104/post-1104',thread=dict(id=104),create_date=now-104,text_content='Жалоба принята.',html_content='<p>Жалоба принята.</p>')
  return 200,{},json.dumps(dict(status='success',data=data))
 m.external_forum_request=missing_status
 assert m.external_forum_detail_tick(now)
 with m.db() as c:
  assert c.execute("SELECT reply_label FROM forum_details WHERE thread_id='104'").fetchone()[0] not in m.FORUM_REPLY_LABELS
  assert m.forum_case_editorial_packet(m.forum_case_timeline(c,'forum:104',now),now) is None
 # Exact paired statements are facts of what was written, never verdicts.
 for body,expected in [('Наказание выдано ошибочно.','penalty_error'),('Аккаунт разблокирован.','penalty_removed'),('Нарушений не обнаружено.','review_no_violation'),('Блокировка выдана согласно правилам.','penalty_correct')]:
  assert ('administrative_statement_mentioned',expected) in m.forum_statement_literals(body),(body,m.forum_statement_literals(body))
  assert m.external_forum_detail_label(body) not in m.FORUM_REPLY_LABELS
 for body in ('Наказание выдано ошибочно?','Если аккаунт разблокирован.','Сказали, что наказание выдано ошибочно.','Наказание не выдано ошибочно.'):
  assert not any(x[0]=='administrative_statement_mentioned' for x in m.forum_statement_literals(body)),body
 # "Closed" is not a substantive story; "no violations" is an attributed statement.
 import copy
 formal=copy.deepcopy(case);formal['posts'][0]['facts'][0]['value']='review_closed'
 assert not m.forum_case_editorial_packet(formal,now)
 print('Legacy direct recheck PASS: one call, read-only selection and reserve wait, 429/retry protection, old snapshot intact, substantive vs formal closure; $0')
