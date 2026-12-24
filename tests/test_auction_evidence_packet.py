import datetime,importlib.util,json,pathlib,shutil,sys,tempfile,time,types
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(time.time());root='https://forum.arizona-rp.com/threads/'
 body='Аукцион завершён. Победитель: Example_Player. Ставка: 29.000.000.000$'
 assert m.external_auction_fields(body)==('Example_Player','29000000000','$'),m.external_auction_fields(body)
 assert m.external_auction_fields(body.replace('$',' SA$'))==('Example_Player','29000000000','SA$')
 assert m.external_auction_fields(body.replace('$',' VC$'))==('Example_Player','29000000000','VC$')
 assert m.external_auction_fields(body.replace('29.000.000.000$','12.34$'))[1]==''
 assert m.external_auction_fields(body.replace('29.000.000.000$','29kkk'))[1]==''
 assert m.external_auction_fields(body.replace('Example_Player','Example'))[0]==''
 assert m.external_auction_fields(body.replace('Аукцион завершён','Аукцион завершён?'))==('','','')
 assert m.external_auction_representations(body,'<blockquote>'+body+'</blockquote><p>Ожидайте.</p>')[1]=='quote_or_hidden'
 assert m.external_auction_representations(body,'<p>'+body.replace('29.000.000.000','30.000.000.000')+'</p>')[1]=='representation_conflict'
 direct,rep=m.external_auction_representations(body,'<p>'+body+'</p>');assert rep=='both_agree'
 assert m.external_auction_verdict(('', '', ''),direct,True)=='partial'
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 sid=next(k for k,v in m.EXT_FORUM_CONFIG.items() if v['kind']=='result')
 tid='101';pid='11'
 # Search snippet with final-marker only; verified direct source supplies fields.
 raw=json.dumps(dict(status='success',data=[dict(thread_id=101,title='Аукцион · игровой отель',url=root+tid+'/post-'+pid,snippet='Аукцион завершён.',create_date=now-10)]))
 entries=m.external_forum_results(raw,server=m.EXT_FORUM_CONFIG[sid]['server'])
 assert m.external_save(sid,entries,{},now)
 m.external_forum_reserve=lambda now:('ok',now)
 m.external_forum_request=lambda *args:(200,{},json.dumps(dict(status='success',data=dict(id=11,url=root+tid+'/post-'+pid,thread=dict(id=101,is_closed=True),create_date=now-10,text_content=body,html_content='<p>'+body+'</p>'))))
 assert m.external_auction_tick(now,allow_backfill=True)
 m.editorial_reconcile(now)
 with m.db() as c:
  packet=m.auction_editorial_packet(c,'forum:101',now)
  assert packet and packet['complete_fields'] and not packet['publication_ready'] and not packet['conflict'],packet
  fact=packet['evidence'][0];assert fact['game_alias']=='Example_Player' and fact['amount']=='29000000000' and fact['currency'] is None and fact['currency_symbol_unspecified']
  assert 'authority_unverified' in packet['missing'] and 'currency_type_unspecified' in packet['missing']
  feed=m.editorial_newsdesk_read(c,now)
  assert any(x['reason']=='auction_direct_fields_observed' for x in feed['research']),feed
  rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:101'").fetchone()[0]
 ykey=m.DATA/'youtube-api.key';ykey.write_text('a'*32);ykey.chmod(0o600);m.external_yt_enable(True)
 channel=next(iter(m.EXT_YT_CHANNELS));yid='Abcdef12345'
 assert m.external_yt_save('youtube.'+channel,[(yid,'Видео Arizona RP','https://www.youtube.com/watch?v='+yid,datetime.datetime.fromtimestamp(now-5,datetime.timezone.utc).isoformat(),'Аризона')],[yid],now,citations={yid:[('101','11')]})
 from cases.brief.observed import read_event_card,validate_selection
 with m.db() as c:
  m.external_yt_attach(c);c.execute('PRAGMA query_only=ON');c.execute('BEGIN')
  card=read_event_card(m,c,'forum:101',rev,now)
  from quality.sample_plan import export
  sample=export(c,now=now,limit=60)
  assert sample['selected']<=60
  item=next(x for x in sample['items'] if x['kind']=='auction' and any('101' in r['url'] for r in x['links']))
  assert any(z['kind']=='auction_stake_mentioned' for o in item['observations'] for z in o['facts']),item
  assert not item['publication_ready'] and not item['authority_verified']
  assert 'Example_Player' not in repr(sample) and 'PRIVATE_NAME_FIXTURE' not in repr(sample) and 'PRIVATE_FIXTURE_BODY' not in repr(sample)

  assert card and card['kind']=='auction' and card['state']=='research_only',card
  from radar_v1.rules.observed_readiness import read_auction_readiness
  ready=read_auction_readiness(m,c,'forum:101',rev,now)
  r4=next(r for r in ready['rules'] if r['rule']=='C04')
  assert r4['state']=='observed_partial' and 'currency_type_unspecified' in r4['missing'] and 'winner_game_id_unverified' in r4['missing'],ready
  assert len(ready['rules'])==12 and all(r['state']=='blocked' for r in ready['rules'] if r['rule'] in ('C06','C07','C08','C09','C10','C11','C12'))
  assert all(set(r['evidence_refs'])<={f['ref'] for f in card['facts']} for r in ready['rules'])
  assert not ready['fixture_policy_applied'] and not ready['publication_ready'] and 'Example_Player' not in repr(ready)
  assert any('29 000 000 000' in x['attributed_text'] and 'тип валюты не указан' in x['attributed_text'] for x in card['facts']),card
  assert not card['server_verified'] and not card['publication_ready']
  assert len(card['video_pointers'])==1 and card['video_pointers'][0]['relationship']=='same_known_post' and not card['video_pointers'][0]['content_verified'] and not card['video_pointers'][0]['merge_allowed'],card
  assert validate_selection(card,dict(refs=[x['ref'] for x in card['facts']],missing=card['missing']))
  assert not validate_selection(card,dict(refs=[x['ref'] for x in card['facts']],missing=[]))
  assert read_event_card(m,c,'forum:101',rev+1,now) is None
 # The workspace can open the same current auction rather than ejecting
 # the editor to another page. The unknown currency and ownership stay unknown.
 import threading,urllib.request,base64,os
 from unittest.mock import patch
 from urllib.parse import urlencode
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
 try:
  with patch.dict(os.environ,{'ARZPULSE_EDITORIAL_WORKSPACE':'local-db-fixture-v1'}):
   url=f'http://127.0.0.1:{server.server_port}/editorial-workspace-v1'
   auth='Basic '+base64.b64encode(b'admin:fixture-password').decode()
   q='?'+urlencode(dict(id='forum:101',revision=rev,kind='auction',lane='all'))
   def get(q):
    with urllib.request.urlopen(urllib.request.Request(url+q,headers={'Authorization':auth})) as res:return res.read().decode()
   data=json.loads(get(q+'&format=json'));assert data['card']['kind']=='auction',data
   d0=data['draft'];assert data['draft_error'] is None and d0['state']=='research_summary',data
   assert d0['projection_token']==data['dependencies']['projection_token'] and not d0['publication_ready']
   assert any('29 000 000 000 $ (тип валюты не указан)' in s['text'] and s['modality']=='reported_result_amount_not_payment' for s in d0['sentences'])
   assert any(s['modality']=='reported_winner_not_transfer' for s in d0['sentences']) and 'ownership_not_inferred' in d0['missing']
   assert data['plan_error'] is None and {'verify_auction_result','verify_transfer','verify_lot_and_round'}<={t['operation'] for t in data['research_plan']['tasks']}
   assert not data['research_plan']['automatic_execution']
   from cases.brief.dependencies import digest
   assert data['card']['digest']==digest({k:v for k,v in data['card'].items() if k!='digest'})
   assert not data['readiness']['authority_verified'] and 'currency_type_unspecified' in next(x for x in data['readiness']['rules'] if x['rule']=='C04')['missing']
   h=get(q);assert 'тип валюты не указан' in h and 'Объявленные итоги' in h and 'Не установлен раунд торгов' in h and 'round_unverified' not in h and 'Сравнение с аналогичными торгами' in h
   from editorial_ui.review import ReviewJournal
   review_key='forum:101';review_revision=rev;review_token=data['dependencies']['projection_token']
   assert 'Сохранить заметку' in h
   def review_post(action,text,seq,expected=review_token,revision=review_revision,status=200,**extra):
    body=urlencode(dict(csrf=m.CSRF,id=review_key,revision=revision,projection=expected,seq=seq,action=action,text=text,kind='auction',lane='all',entry='radar',**extra)).encode()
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

   from cases.research.observed_basis import read_current_basis
   from cases.research.observed_queue import ObservedQueue,work_one,refresh_cases
   qwork=ObservedQueue(m.DATA/'workspace-observed-queue-fixture.db')
   def read_job(key,stamp):
    with m.db() as c:
     if (m.DATA/'youtube-cache.db').is_file():m.external_yt_attach(c)
     c.execute('PRAGMA query_only=ON');c.execute('BEGIN');return read_current_basis(m,c,key,stamp)
   ab=read_job(review_key,now);assert ab and ab['revision']==str(rev)
   assert qwork.sync(ab,now,0)['state']=='queued' and work_one(qwork,read_job,lambda:now)['state']=='done'
   assert work_one(qwork,read_job,lambda:now)['state']=='idle'
   # Current conflicting result keeps the old draft unavailable, even at
   # the same editorial revision; direct case selection remains a warning.
   with m.db() as c:
    prior=c.execute("SELECT state FROM auction_checks WHERE post_id='11'").fetchone()[0]
    c.execute("UPDATE auction_checks SET state='conflict' WHERE post_id='11'")
   try:
    q2=q+"&entry=radar"
    conflict=json.loads(get(q2+"&format=json"))
    assert conflict["card"] is None and conflict["draft"] is None and conflict["draft_error"]=="source_conflict",conflict
    assert "Сведения в текущих источниках расходятся" in get(q2)
    seq=journal.actions(review_key)[-1]['seq']
    review_post('note','fixture conflict preserved',seq,status=409)
    assert journal.actions(review_key)[-1]['action']=='stale_draft'
    seq=journal.actions(review_key)[-1]['seq']
    review_post('defer','must not defer conflict',seq,status=409)
    assert journal.actions(review_key)[-1]['seq']==seq
    assert refresh_cases(qwork,read_job,lambda:now)['counts']=={'source_unavailable':1}
    assert all(r['state']=='superseded' and not r['result'] for r in qwork.rows(review_key))

   finally:
    with m.db() as c:c.execute("UPDATE auction_checks SET state=? WHERE post_id='11'",(prior,))

 finally:server.shutdown();server.server_close();t.join()
 brief=m.editorial_brief('forum:101',rev)
 outline=brief['local_editorial_outline'];assert outline['state']=='research_only' and not outline['publication_ready'],outline
 assert 'тип валюты не указан' in outline['facts'][0]['attributed_text']
 assert '29 000 000 000' in outline['facts'][0]['attributed_text']
 assert not m.editorial_source_draft(dict(brief,auction_editorial_packet=dict(packet,conflict=True)),now)

 from panel_ui import editorial_brief_html
 assert 'Итог аукциона · доказательные поля' in editorial_brief_html(brief)
 with m.db() as c:
  assert not m.auction_requeue_legacy_result(c,now)
  c.execute("DELETE FROM auction_result_evidence WHERE post_id='11'")
  assert m.auction_requeue_legacy_result(c,now)
  assert not m.auction_requeue_legacy_result(c,now)
 assert m.external_auction_tick(now)
 with m.db() as c:assert not m.auction_requeue_legacy_result(c,now)

 with m.db() as c:
  c.execute("UPDATE external_entries SET revision=2 WHERE provider='forum_result' AND remote_id='11'")
  assert m.auction_editorial_packet(c,'forum:101',now) is None
 with m.db() as c:
  c.execute('PRAGMA query_only=ON');c.execute('BEGIN');assert read_event_card(m,c,'forum:101',rev,now) is None
  assert read_auction_readiness(m,c,'forum:101',rev,now) is None
 # Opening terms from exact first post of a configured auction topic, not last activity.
 auction_sid=next(k for k,v in m.EXT_FORUM_CONFIG.items() if v['kind']=='auction')
 topic='202';first='21';date=datetime.datetime.fromtimestamp(now-200,datetime.timezone.utc).isoformat()
 assert m.external_save(auction_sid,[(topic,'Аукцион · игровая лавка',root+topic+'/',date,'Drake · Аукционная тема · Открыта')],{},now)
 with m.db() as c:
  provider=m.EXTERNAL_SPECS[auction_sid][0]
  c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,status) VALUES(?,?,?,?,?,'posts',?, ?,?,'Открыта')",(topic,auction_sid,provider,1,'Аукцион',now,now,first))
  text='Начальная ставка: 1.000.000 SA$. Шаг ставки: 100.000 SA$.'
  m.knowledge_forum_ingest(c,provider,topic,first,1,'original_statement',dict(text_content=text,html_content='<p>'+text+'</p>',create_date=now-600),now)
  m.editorial_mark_post(c,provider,topic,now)
  opening=m.auction_opening_statement(c,'forum:202',now)
  assert opening and opening['thread_state']=='open' and opening['source_date']!=date and len(opening['terms'])==2,opening
  assert m.auction_editorial_packet(c,'forum:202',now)['opening']
 m.editorial_reconcile(now)
 with m.db() as c:
  feed=m.editorial_newsdesk_read(c,now)
  assert any(x['reason']=='auction_opening_terms_observed' for x in feed['research']),feed
 print('Auction PASS: exact 29bn game amount, explicit currency vs bare $, no grouped decimal or short unit inference, quote and conflicting representations, truncated snippet direct packet, source revision withdrawal; $0')
