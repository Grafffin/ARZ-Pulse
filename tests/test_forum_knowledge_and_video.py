import importlib.util, json, pathlib, shutil, sys, tempfile, time, types, hashlib
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True;m.heavy_ok=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());root='https://forum.arizona-rp.com/threads/'
 entries=m.external_forum_list(json.dumps({'status':'success','data':[dict(thread_id=111,thread_title='Synthetic complaint',is_closed=True,last_message_date=now-20)]}),server='Drake')
 assert m.external_save('forum.3630',entries,{},now)
 text='LONG_FIXTURE_PRIVATE '+('context '*1200)+'Блокировка на 7 дней. 3.500.000 SA$. Пункт 3.1. 12.34 SA$. 123$'
 visible='<p>'+text+'</p>'
 original=dict(id=111,pages_count=1,is_closed=True,thread_post_id=10,text_content=text,html_content=visible,create_date=now-500)
 m.external_forum_reserve=lambda now:('ok',now)
 m.external_forum_request=lambda *a:(200,{},json.dumps(dict(status='success',data=original)))
 assert m.external_forum_detail_tick(now)
 with m.db() as c:
  o=c.execute("SELECT token,shape FROM knowledge_forum_observations WHERE role='original_statement'").fetchone();assert o and o[1]=='both'
  rows=c.execute("SELECT kind,value,text_start,text_end,text_sha256 FROM knowledge_forum_facts WHERE token=?",(o[0],)).fetchall()
  assert {(x[0],x[1]) for x in rows}=={('game_amount_mentioned','3500000:SA$'),('penalty_duration_mentioned','ban:7:days'),('rule_reference_mentioned','3.1')},rows
  assert all(hashlib.sha256(text[a:b].encode()).hexdigest()==sha for _,_,a,b,sha in rows)
  c.execute("UPDATE forum_details SET phase='post',post_id='11',due=? WHERE thread_id='111'",(now,))
 # HTML removes quote; claim only in flat text is not promoted.
 reply=dict(id=11,thread=dict(id=111,is_closed=True),url=root+'111/post-11',create_date=now-10,
 text_content='Мут на 120 минут. Пункт 3.2.',html_content='<blockquote>Мут на 120 минут.</blockquote><p>Пункт 3.2.</p>')
 m.external_forum_request=lambda *a:(200,{},json.dumps(dict(status='success',data=reply)))
 assert m.external_forum_detail_tick(now)
 m.editorial_reconcile(now)
 with m.db() as c:
  er=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:111'").fetchone()[0]
  assert 'forum_source_statements' not in m.editorial_brief_read(c,'forum:111',er)
  records=m.knowledge_forum_current(c,'forum:111');assert len(records)==2,records
  r=next(x for x in records if x['role']=='reply_statement');assert [(f['kind'],f['value']) for f in r['facts']]==[('rule_reference_mentioned','3.2')],r
  assert not any(x['authority_verified'] for x in records)
  assert 'LONG_FIXTURE_PRIVATE' not in repr(list(c.execute("SELECT * FROM knowledge_forum_observations")))
 brief=m.editorial_brief('forum:111',er)
 from panel_ui import editorial_brief_html
 assert 'Извлечённые сведения из форума' in editorial_brief_html(brief)
 # Future observation invalidates current facts without deleting historical data.
 entries=m.external_forum_list(json.dumps({'status':'success','data':[dict(thread_id=111,thread_title='Synthetic complaint',is_closed=True,last_message_date=now-5)]}),server='Drake')
 m.external_save('forum.3630',entries,{},now)
 with m.db() as c:
  assert m.knowledge_forum_current(c,'forum:111')==[]
  assert m.knowledge_forum_summary(c)['observations']=={'original_statement':1,'reply_statement':1}
  url='https://www.youtube.com/watch?v=AbCdEf12345'
  assert m.knowledge_video_pointer_state(c,url,now)=='citation_only'
  sid=c.execute("SELECT id FROM external_sources WHERE provider='youtube' LIMIT 1").fetchone()[0]
  c.execute("UPDATE external_sources SET enabled=1 WHERE id=?",(sid,))
  c.execute("INSERT INTO yt.external_entries(provider,remote_id,title,url,first_seen,last_seen) VALUES('youtube','AbCdEf12345','Fixture',?,?,?)",(url,now,now))
  c.execute("INSERT INTO yt.external_refs VALUES(?,'youtube','AbCdEf12345',?)",(sid,now))
  assert m.knowledge_video_pointer_state(c,url,now)=='indexed_metadata_only'
  c.execute("UPDATE yt.external_entries SET last_seen=? WHERE remote_id='AbCdEf12345'",(now-m.EXT_YT_TTL-1,))
  assert m.knowledge_video_pointer_state(c,url,now)=='metadata_stale'
  assert ('outcome_phrase_mentioned','accepted_mentioned') in m.forum_statement_literals('Здравствуйте. Жалоба принята.')
  assert ('outcome_phrase_mentioned','accepted_mentioned') not in m.forum_statement_literals('Жалоба не принята.')
  assert ('auction_stake_mentioned','29000000000:currency_unspecified_dollar_symbol') in m.forum_statement_literals('Аукцион завершён. Ставка: 29.000.000.000$')
 print('T6/T14 PASS: exact video metadata vs link-only/stale; 9k+ original body, two representations, quote exclusion, amount units, current vs history, no inferred author or model/API spend')
