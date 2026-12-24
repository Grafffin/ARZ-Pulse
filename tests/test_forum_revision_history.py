import datetime, importlib.util, json, pathlib, shutil, sys, tempfile, time, types
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py')
 (d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 m.capacity=lambda:True;m.heavy_ok=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());root='https://forum.arizona-rp.com/threads/';title='Fixture'
 def stamp(delta):return datetime.datetime.fromtimestamp(now+delta,datetime.timezone.utc).isoformat()
 def save(t,delta,closed=False,title=title):
  entries=m.external_forum_list(json.dumps({'status':'success','data':[dict(thread_id=t,thread_title=title,is_closed=closed,last_message_date=now+delta,prefix='')]}),server='Drake')
  assert m.external_save('forum.3630',entries,{},now)
 def finish(t,rev,post):
  with m.db() as c:
   c.execute("UPDATE forum_details SET phase='done',original_id='10',post_id=?,reply_url=?,status='Закрыта',reply_label=?,reply_date=?,updated=? WHERE thread_id=? AND revision=?",(post,root+str(t)+'/post-'+post,'В тексте: жалоба принята · требует проверки полномочий автора',stamp(-50),now,str(t),rev))
   c.execute("INSERT OR REPLACE INTO forum_primary_observation(thread_id,provider,revision,original_id,source_date,body_shape,topics,checked) VALUES(?,'forum_thread',?,'10',?,'both','[\"инвентарь\"]',?)",(str(t),rev,stamp(-300),now))
 save(111,-300);finish(111,1,'11');m.editorial_reconcile(now)
 save(111,-100)
 with m.db() as c:
  assert c.execute("SELECT listing_generation,last_activity_at,source_token,pending_since FROM forum_listing_versions WHERE thread_id='111'").fetchone()==(1,stamp(-100),2,now)
  assert c.execute("SELECT source_token,post_id,reply_url,primary_shape FROM forum_detail_history WHERE thread_id='111'").fetchone()==(1,'11',root+'111/post-11','both')
  assert c.execute("SELECT revision,phase,reply_url FROM forum_details WHERE thread_id='111'").fetchone()==(2,'thread','')
 m.editorial_reconcile(now)
 with m.db() as c:
  assert c.execute("SELECT verification FROM editorial_events WHERE event_id='forum:111'").fetchone()[0]=='needs_review'
  assert m.editorial_concrete_counts(c,now)=={}
  er=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:111'").fetchone()[0]
  assert 'prior_forum_observations' not in m.editorial_brief_read(c,'forum:111',er)
 brief=m.editorial_brief('forum:111',er)
 assert brief['forum_recheck_pending'] and not brief['prior_forum_observations'][0]['current']
 from panel_ui import editorial_brief_html
 rendered=editorial_brief_html(brief)
 assert 'Предыдущие наблюдения форума' in rendered and 'Ожидает повторной проверки' in rendered
 save(111,-100) # duplicate
 finish(111,2,'12');save(111,-100,True);save(111,-100,True,'New title')
 with m.db() as c:
  assert c.execute("SELECT listing_generation,source_token FROM forum_listing_versions WHERE thread_id='111'").fetchone()==(3,4)
  assert c.execute("SELECT source_token,post_id FROM forum_detail_history WHERE thread_id='111' ORDER BY source_token").fetchall()==[(1,'11'),(2,'12')]
  for rev,data in [(1,dict(text_content='fixture private string',html_content='<p>fixture private string</p>')),(2,dict(text_content='fixture private string',html_content='<p>fixture private string</p>')),(3,dict(text_content='changed',html_content='<p>changed</p>')),(4,dict(text_content=None,html_content=None))]:
   m.forum_observe_primary_hash(c,'forum_thread','111',rev,data,now)
  assert c.execute("SELECT generation,source_token FROM forum_primary_hash WHERE thread_id='111'").fetchone()==(2,3)
  assert 'fixture private string' not in repr(list(c.execute('SELECT * FROM forum_primary_hash')))
  # Explicit legitimate cap deferral: old completed data still present, no current evidence.
  c.execute("UPDATE forum_details SET phase='done',revision=3 WHERE thread_id='111'")
  assert m.external_forum_detail_backfill(c,now)
  assert c.execute("SELECT revision,phase,reply_url FROM forum_details WHERE thread_id='111'").fetchone()==(4,'thread','')
  assert m.forum_listing_versions_summary(c)['pending']==1
 # Mock the real thread/posts/post sequence, no API call. Completion clears only matching token.
 m.external_forum_reserve=lambda now:('ok',now)
 responses=[dict(id=111,pages_count=1,is_closed=True,thread_post_id=10,text_content='changed',html_content='<p>changed</p>',create_date=now-300),
            [{'id':10},{'id':13}],
            dict(id=13,thread=dict(id=111,is_closed=True),url=root+'111/post-13',create_date=now-10,text_content='Жалоба принята',html_content='<p>Жалоба принята</p>')]
 # Test the actual completion path using the known phase/post response directly.
 with m.db() as c:c.execute("UPDATE forum_details SET phase='post',due=?,original_id='10',post_id='13',status='Закрыта' WHERE thread_id='111'",(now,))
 m.external_forum_request=lambda *a:(200,{},json.dumps(dict(status='success',data=responses[2])))
 assert m.external_forum_detail_tick(now)
 with m.db() as c:
  assert c.execute("SELECT phase,reply_url FROM forum_details WHERE thread_id='111'").fetchone()==('done',root+'111/post-13')
  assert m.forum_listing_versions_summary(c)['pending']==0
  assert m.forum_listing_versions_summary(c)['historical_observations']==2
  m.forum_observe_primary_hash(c,'forum_thread','111',4,dict(text_content='new one',html_content='<p>new one</p>'),now)
  m.editorial_mark_post(c,'forum_thread','111',now)
 m.editorial_reconcile(now)
 with m.db() as c:rev_before=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:111'").fetchone()[0]
 with m.db() as c:
  m.forum_observe_primary_hash(c,'forum_thread','111',4,dict(text_content='changed again',html_content='<p>changed again</p>'),now)
  m.editorial_mark_post(c,'forum_thread','111',now)
 m.editorial_reconcile(now)
 with m.db() as c:assert c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:111'").fetchone()[0]==rev_before+1
 print('T2 PASS: activity-only, closed/title state revisions, historical evidence, stale gate, cap defer recovery, primary-body hashes, matched completion; zero API')
