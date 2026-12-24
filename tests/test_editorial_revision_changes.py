import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,json,base64,threading,urllib.request,urllib.error,urllib.parse
from panel_ui import editorial_revision_changes_html
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());t=datetime.datetime.fromtimestamp(now-20,datetime.timezone.utc).isoformat();root='https://forum.arizona-rp.com/threads/'
 e=('111','Fixture',root+'111/',t,'Drake · Жалоба: заявление, не доказанный факт · Открыта')
 m.external_save('forum.3630',[e],{},now-10);m.editorial_reconcile(now-10)
 # Actual ledger creates a new revision on direct evidence arrival, not a new game fact.
 label='В тексте: жалоба принята · требует проверки полномочий автора'
 with m.db() as c:
  c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,status,reply_date,reply_url,reply_label) VALUES(?,?,?,?,?,'done',?,?,?,?,?,?,?,?)",('111','forum.3630','forum_thread',1,'fixture',now-5,now-5,'901','902','Закрыта',t,root+'111/post-902',label))
  m.editorial_mark_post(c,'forum_thread','111',now-5)
 m.editorial_reconcile(now-5)
 b=m.editorial_brief('forum:111',2);history=b['revision_changes'];x=history['transitions'][0]
 assert history['current_snapshot_matches'] and history['history_complete'] and x['observed_at']==now-5
 assert x['verification_before']=='needs_review' and x['verification_after']=='reply_available'
 fields=x['changes'][0]['fields'];assert fields['reply_post_id']==dict(before=None,after='902') and fields['reply_status']['after']==label
 assert fields['reply_date']['after']['precision']=='second' and not b['publication_ready']
 from panel_ui import editorial_brief_html
 pathlib.Path('editorial-revision-fixture.html').write_text(editorial_brief_html(b),encoding='utf-8')
 h=editorial_revision_changes_html(history);assert 'Что изменилось в основаниях' in h and 'ID ответа' in h and 'исторический' in h
 # Different reply reference from same thread updates exact structural pointer.
 with m.db() as c:
  c.execute("UPDATE forum_details SET post_id='903',reply_url=? WHERE thread_id='111'",(root+'111/post-903',))
  m.editorial_mark_post(c,'forum_thread','111',now-2)
 m.editorial_reconcile(now-2);history=m.editorial_brief('forum:111',3)['revision_changes']
 assert history['transitions'][0]['changes'][0]['fields']['reply_post_id']==dict(before='902',after='903')
 with m.db() as c:c.execute("UPDATE editorial_history SET verification='conflict' WHERE event_id='forum:111' AND revision=3")
 assert not m.editorial_brief('forum:111',3)['revision_changes']['current_snapshot_matches']
 with m.db() as c:c.execute("UPDATE editorial_history SET verification='reply_available' WHERE event_id='forum:111' AND revision=3")
 # Unknown text in historical JSON never exported; no inferred transition across missing revision.
 with m.db() as c:
  raw=c.execute("SELECT evidence FROM editorial_history WHERE event_id='forum:111' AND revision=2").fetchone()[0]
  obj=json.loads(raw);obj[0]['reply_label']='SECRET_RAW_HISTORY';obj[0]['extra']='SECRET_RAW_HISTORY'
  c.execute("UPDATE editorial_history SET evidence=? WHERE event_id='forum:111' AND revision=2",(json.dumps(obj),))
 history=m.editorial_brief('forum:111',3)['revision_changes'];assert 'SECRET_RAW_HISTORY' not in repr(history)
 with m.db() as c:c.execute("DELETE FROM editorial_history WHERE event_id='forum:111' AND revision=2")
 history=m.editorial_brief('forum:111',3)['revision_changes'];assert not history['history_complete'] and not history['transitions']
 # Invalid source or wrong event has no comparable snapshot, even if a historical row exists.
 assert m.editorial_history_snapshot(json.dumps([dict(provider='forum_thread',id='111',revision=1,url=root+'222/')]),'forum:111',now) is None
 # Separate named patch date is actually present in source chronology and not conflated with publication.
 timeline=m.editorial_packet_timeline([dict(id=1,evidence=[dict(provider='official_help',event_id='official:123456',source_date=None,official_title_date='2026-12-01')])],[],now)
 assert timeline['dated'][0]['date_kinds']==['official_named_update_date'] and timeline['undated'][0]['date_kinds']==['official_source_date']
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port)+'/editorial-brief?'+urllib.parse.urlencode(dict(id='forum:111',revision=3))
 try:
  try:urllib.request.urlopen(base);raise AssertionError('auth')
  except urllib.error.HTTPError as ex:assert ex.code==401
  auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
  with urllib.request.urlopen(urllib.request.Request(base,headers=auth)) as r:h=r.read().decode()
  assert 'История частичная' in h and 'SECRET_RAW_HISTORY' not in h
 finally:server.shutdown();server.server_close();th.join()
 print('PASS actual ledger synthetic transition, exact reply ID changes, current guard, missing history gap, no raw source, named patch date distinct, HTTP auth')
