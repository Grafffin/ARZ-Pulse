import base64,datetime,importlib.util,json,pathlib,shutil,sys,tempfile,threading,time,types,urllib.request,urllib.error
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 # More than ten high-interest cards in one category cannot crowd out
 # other verified categories; duplicate hrefs are never rendered twice.
 cards=[dict(kind='official_story',interest=99-i,href='story'+str(i)) for i in range(25)]
 cards += [dict(kind='complaint',interest=55,href='complaint'),dict(kind='auction',interest=60,href='auction'),cards[0]]
 ranked=m.editorial_rank_lane(cards)
 assert len(ranked)==10 and len({x['href'] for x in ranked})==10
 assert {x['kind'] for x in ranked}=={'official_story','complaint','auction'}
 now=int(time.time());peer=-1001234567890;h=m.EDITORIAL_OFFICIAL_TG_HANDLE;root='https://forum.arizona-rp.com/threads/'
 item=dict(id='tg:'+h,platform='tg',handle=h,url='https://t.me/'+h,status='active_verified',ingest_mode='public_posts_only');e=types.SimpleNamespace(username=h,usernames=[],broadcast=True)
 def stamp(delta):return datetime.datetime.fromtimestamp(now+delta,datetime.timezone.utc).isoformat()
 m.external_save('forum.3630',[(str(i),f'weak title {i}',root+str(i)+'/',stamp(-50),'Drake · Жалоба: заявление, не доказанный факт · Открыта') for i in range(100,120)],{},now)
 with m.db() as c:
  c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,'Опрос OK',?)",(h,peer,now));c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,'fixture',?,1)",(peer,h));c.execute("INSERT INTO catalog VALUES(?,?,?)",(item['id'],'tg',json.dumps(item)));assert m.official_tg_observe(c,h,peer,peer,e,now)
  c.execute("INSERT INTO messages VALUES(?,?,?,?,0)",(peer,11,now-100,'Зимняя лихорадка стартует 23 декабря 2026 года. x3. 7 дней.'))
  m.knowledge_official_sync(c,now);m.knowledge_story_sync(c,now)
  result=m.editorial_newsdesk_read(c,now)
  assert result['primary']==[] and len(result['research'])==1 and result['research'][0]['legacy_sources']==1
  assert len(result['history'])==1 and not result['publication_ready']
  assert m.knowledge_history_desk(c,'лихорадка',now) and not m.knowledge_history_desk(c,'Opel',now)
  c.execute("INSERT INTO message_lifecycle(chat,id,revision) VALUES(?,?,1)",(peer,11));m.knowledge_official_sync(c,now);m.knowledge_story_sync(c,now)
  result=m.editorial_newsdesk_read(c,now)
  assert len(result['primary'])==1 and result['primary'][0]['current_facts']>=2
  assert not result['primary'][0]['publication_ready']
 m.editorial_reconcile(now)
 with m.db() as c:
  from radar_v1.rules.observed_readiness import read_official_readiness
  m.external_yt_attach(c);c.execute('PRAGMA query_only=ON');c.execute('BEGIN')
  sid=c.execute("SELECT story_id FROM knowledge_story_candidates LIMIT 1").fetchone()[0]
  packet=m.editorial_story_packet(c,sid,now)
  readiness=read_official_readiness(m,c,sid,packet['review_token'],now)
  assert readiness and next(r for r in readiness['rules'] if r['rule']=='F03')['state']=='observed_partial',readiness
  assert all(not r['publication_ready'] for r in readiness['rules'])
  assert len(readiness['rules'])==14
  assert next(x for x in readiness['rules'] if x['rule']=='F02')['state']=='observed_partial'
  assert next(x for x in readiness['rules'] if x['rule']=='F08')['state']=='blocked'
  assert 'actual_event_execution_unverified' in next(r for r in readiness['rules'] if r['rule']=='F03')['missing']
  assert read_official_readiness(m,c,sid,'0'*64,now) is None
  c.rollback()
 # Actual authenticated workspace story selection, exact review token.
 from unittest.mock import patch
 from urllib.parse import urlencode
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
 try:
  with patch.dict(__import__('os').environ,{'ARZPULSE_EDITORIAL_WORKSPACE':'local-db-fixture-v1'}):
   url=f'http://127.0.0.1:{server.server_port}/editorial-workspace-v1'
   auth='Basic '+base64.b64encode(b'admin:fixture-password').decode()
   q='?'+urlencode(dict(id='story:'+sid,revision=packet['review_token'],kind='official_story',lane='all'))
   def get(q):
    with urllib.request.urlopen(urllib.request.Request(url+q,headers={'Authorization':auth})) as res:return res.read().decode()
   result=json.loads(get(q+'&format=json'));assert result['card']['kind']=='official_story' and next(x for x in result['readiness']['rules'] if x['rule']=='F03')['state']=='observed_partial',result
   d0=result['draft'];assert result['draft_error'] is None and d0['state']=='research_summary',result
   assert any(s['modality']=='announced_calendar_date_not_execution' for s in d0['sentences']),d0
   assert 'event_execution_not_verified' in d0['missing'] and not d0['publication_ready']
   assert result['plan_error'] is None and 'verify_effective_execution' in {t['operation'] for t in result['research_plan']['tasks']}
   from cases.brief.dependencies import digest
   assert result['card']['digest']==digest({k:v for k,v in result['card'].items() if k!='digest'})
   h=get(q);assert 'Главное из источников' in h and 'Проверки по делу' in h and 'Фактический запуск не подтверждён' in h and 'actual_event_execution_unverified' not in h
   rank=json.loads(get('?section=selection&format=json'))['selection']
   selected=next(r for r in rank['top'] if r['event_id']=='story:'+sid)
   assert selected['revision']==packet['review_token'] and selected['C_lower_bound']==25 and selected['H'] is None
   assert not selected['confirmed_event'] and not selected['publication_ready'],selected
   assert any(r['event_id']=='story:'+sid and r['revision']==packet['review_token'] for r in rank['legacy_visible'])
   from editorial_ui.review import ReviewJournal
   review_key='story:'+sid;review_revision=packet['review_token'];review_token=result['dependencies']['projection_token']
   assert 'Сохранить заметку' in h
   def review_post(action,text,seq,expected=review_token,revision=review_revision,status=200,**extra):
    body=urlencode(dict(csrf=m.CSRF,id=review_key,revision=revision,projection=expected,seq=seq,action=action,text=text,kind='official_story',lane='all',entry='radar',**extra)).encode()
    try:
     with urllib.request.urlopen(urllib.request.Request(url.replace('-v1','-review'),data=body,headers={'Authorization':auth})) as response:
      assert response.status==status and 'entry=radar' in response.url
      return response.read().decode()
    except urllib.error.HTTPError as error:
     assert error.code==status,(error.code,error.read())
   assert 'fixture note multigenre' in review_post('note','fixture note multigenre',0)
   journal=ReviewJournal(m.DATA/'workspace-review-fixture.db',initialize=False)
   rows=journal.actions(review_key);assert len(rows)==1 and rows[0]['action']=='note' and rows[0]['projection']==review_token
   review_post('note','fixture stale note',rows[-1]['seq'],expected='1'*64,status=409)
   rows=journal.actions(review_key);assert len(rows)==2 and rows[-1]['action']=='stale_draft'
   review_post('undo','fixture undo',rows[-1]['seq'],action_seq=rows[0]['seq'])
   assert journal.actions(review_key)[-1]['action']=='undo'

   filtered=dict(id='story:'+sid,revision=review_revision,kind='official_story',q='__missing_fixture_filter__',format='json')
   assert json.loads(get('?'+urlencode(filtered)))['card'] is None
   opened=json.loads(get('?'+urlencode(dict(filtered,entry='radar'))))
   assert opened['card']['kind']=='official_story' and opened['dependencies']['projection_token']==review_token
   assert json.loads(get('?'+urlencode(dict(filtered,revision='0'*64,entry='radar'))))['card'] is None
   from cases.research.observed_basis import read_current_basis
   from cases.research.observed_queue import ObservedQueue,work_one,refresh_cases
   qwork=ObservedQueue(m.DATA/'workspace-observed-queue-fixture.db')
   def read_job(key,stamp):
    with m.db() as c:
     m.external_yt_attach(c);c.execute('PRAGMA query_only=ON');c.execute('BEGIN')
     return read_current_basis(m,c,key,stamp)
   sb=read_job(review_key,now);assert sb and sb['revision']==review_revision
   assert qwork.sync(sb,now,0)['state']=='queued'
   assert work_one(qwork,read_job,lambda:now)['state']=='done'
   assert work_one(qwork,read_job,lambda:now)['state']=='idle'
   # The official event is independent of the optional local video cache.
   # Simulate missing cache only in this disposable fixture.
   cache=m.DATA/'youtube-cache.db';backup=m.DATA/'youtube-cache.fixture-backup.db'
   cache.rename(backup)
   try:
    without=json.loads(get(q+'&format=json'))
    assert without['card']['kind']=='official_story' and 'video_cache_not_attached' in without['card']['missing']
    assert without['card']['video_pointers']==[] and without['draft']['sentences'] and not without['publication_ready']
    assert without['dependencies']['projection_token']!=review_token
    selection=json.loads(get('?section=selection&format=json'))['selection']
    assert not selection['video_cache_available'] and any(r['event_id']==review_key for r in selection['top'])
    assert not cache.exists(),'read created absent video cache'
    cache.write_bytes(b'not a fixture sqlite database')
    damaged=json.loads(get(q+'&format=json'))
    assert damaged['card']['kind']=='official_story' and 'video_cache_not_attached' in damaged['card']['missing']
    assert cache.read_bytes()==b'not a fixture sqlite database'
    cache.unlink()
   finally:
    if cache.exists():cache.unlink()
    backup.rename(cache)
   with m.workspace_read_db() as ro:
    assert m.workspace_read_yt_attach(ro)
    for sql in ('CREATE TABLE fixture_should_not_write(id INTEGER)','CREATE TABLE yt.fixture_should_not_write(id INTEGER)'):
     try:ro.execute(sql);assert False,'read-only snapshot accepted a write'
     except __import__('sqlite3').OperationalError:pass
   # Direct review-link access must never reopen a dismissed current story.
   with m.db() as c:
    c.execute("INSERT INTO knowledge_story_review(story_id,review_token,state,updated) VALUES(?,?,'dismissed',?)",(sid,review_revision,now))
   try:
    assert json.loads(get('?'+urlencode(dict(filtered,entry='radar'))))['card'] is None
    assert refresh_cases(qwork,read_job,lambda:now)['counts']=={'source_unavailable':1}
    assert all(r['state']=='superseded' for r in qwork.rows(review_key))
   finally:
    with m.db() as c:c.execute("DELETE FROM knowledge_story_review WHERE story_id=? AND review_token=?",(sid,review_revision))
   stale=json.loads(get('?'+urlencode(dict(id='story:'+sid,revision='0'*64,kind='official_story',format='json'))))
   assert stale['card'] is None and stale['draft'] is None
 finally:server.shutdown();server.server_close();t.join()
 with m.db() as c:
  result=m.editorial_newsdesk_read(c,now);assert all('weak title' not in x['title'] for x in result['primary']+result['research'])
  assert result['legacy_gate_reasons']['no_direct_evidence']==20
  # Archive removes hot body without explicit deletion: retain prior history.
  c.execute("DELETE FROM messages WHERE chat=? AND id=11",(peer,))
  c.execute("UPDATE knowledge_documents SET state='archived_unverified'");m.knowledge_story_sync(c,now)
  result=m.editorial_newsdesk_read(c,now);assert not result['primary'] and len(result['history'])==1
  c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=11",(peer,))
  assert m.knowledge_history_desk(c,'',now)==[]
 assert m.official_recheck_error_band(TimeoutError('secret fixture'),now)=='timeout'
 with m.db() as c:assert 'secret fixture' not in repr(list(c.execute('SELECT * FROM official_recheck_error_bands')))
 with m.db() as c:
  c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,status,reply_date,reply_url,reply_label) VALUES('100','forum.3630','forum_thread',1,'fixture','done',?,?,'10','11','Закрыта',?,?,?)",(now,now,stamp(-10),root+'100/post-11','В тексте: жалоба принята · требует проверки полномочий автора'))
  c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,status) VALUES('101','forum.3630','forum_thread',1,'fixture','posts',?,?,'12','Открыта')",(now,now))
  m.knowledge_forum_ingest(c,'forum_thread','101','12',1,'original_statement',dict(text_content='Упомянуто 3.500.000 SA$',html_content='<p>Упомянуто 3.500.000 SA$</p>',create_date=now-50),now)
  m.editorial_mark_post(c,'forum_thread','100',now);m.editorial_mark_post(c,'forum_thread','101',now)
 m.editorial_reconcile(now)
 with m.db() as c:
  feed=m.editorial_newsdesk_read(c,now)
  assert any('forum%3A100' in x['href'] and x['reason']=='dated_direct_evidence_review_authority' for x in feed['primary']),feed
  assert any('forum%3A101' in x['href'] and x['reason']=='literal_statement_no_authority' for x in feed['research']),feed
  assert not any(x['publication_ready'] for x in feed['primary']+feed['research'])
 # Saturate primary capacity; research must remain visible independently.
 m.external_save('forum.3630',[(str(tid),'fixture dated',root+str(tid)+'/',stamp(-50),'Drake · Жалоба: заявление, не доказанный факт · Закрыта') for tid in range(200,215)]+[(str(i),f'weak title {i}',root+str(i)+'/',stamp(-50),'Drake · Жалоба: заявление, не доказанный факт · Открыта') for i in range(100,120)],{},now)
 with m.db() as c:
  for tid in range(200,215):
   c.execute("UPDATE forum_details SET phase='done',original_id='10',post_id='11',status='Закрыта',reply_date=?,reply_url=?,reply_label=? WHERE thread_id=?",(stamp(-10),root+str(tid)+'/post-11','В тексте: жалоба принята · требует проверки полномочий автора',str(tid)))
   m.editorial_mark_post(c,'forum_thread',str(tid),now)
 m.editorial_reconcile(now)
 with m.db() as c:
  saturated=m.editorial_newsdesk_read(c,now)
  assert len(saturated['primary'])==10,saturated
  assert any(x['reason']=='literal_statement_no_authority' for x in saturated['research']),saturated
  assert saturated['candidate_counts']['primary']['complaint']>=15
 from panel_ui import editorial_newsdesk_html
 html=editorial_newsdesk_html(result);assert 'Сегодня в редакции' in html and 'История игровых событий' in html
 pathlib.Path('newsdesk-fixture.html').write_text(html,encoding='utf-8')
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();base=f'http://127.0.0.1:{server.server_port}/editorial-desk'
 try:
  try:urllib.request.urlopen(base);assert False
  except urllib.error.HTTPError as exc:assert exc.code==401
  auth='Basic '+base64.b64encode(b'admin:fixture-password').decode()
  with urllib.request.urlopen(urllib.request.Request(base+'?format=json',headers={'Authorization':auth})) as res:assert not json.load(res)['publication_ready']
 finally:server.shutdown();server.server_close();t.join()
 print('Newsdesk PASS: weak records omitted, legacy/current lanes, historical search after archive, tombstone exclusion, read auth, safe error band; $0')
