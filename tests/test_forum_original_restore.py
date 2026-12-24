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
 c.close()
 m.c.close()
 import gc
 gc.collect()
