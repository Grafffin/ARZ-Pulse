import datetime,importlib.util,json,pathlib,shutil,sys,tempfile,time,types
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());root='https://forum.arizona-rp.com/threads/'
 def stamp(delta):return datetime.datetime.fromtimestamp(now+delta,datetime.timezone.utc).isoformat()
 entries=[(str(i),f'fixture {i}',root+str(i)+'/',stamp(-i),'Drake · Жалоба: заявление, не доказанный факт · Закрыта') for i in range(100,114)]
 assert m.external_save('forum.3630',entries,{},now)
 with m.db() as c:
  for i in range(100,114):
   tid=str(i);pid=str(i+1000);orig=str(i+2000)
   # The meaningful case is the oldest in this window, after 13 weak rows.
   c.execute("""INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,status,reply_date,reply_url,reply_label) VALUES(?,'forum.3630','forum_thread',1,'fixture','done',?,?,?,?, 'Закрыта',?,?,?)""",(tid,now,now,orig,pid,stamp(-i),root+tid+'/post-'+pid,'Решение не распознано · читать оригинал'))
   if i==113:
    m.knowledge_forum_ingest(c,'forum_thread',tid,orig,1,'original_statement',dict(text_content='Блокировка на 7 дней.',html_content='<p>Блокировка на 7 дней.</p>',create_date=now-300),now)
    data=dict(text_content='Наказание аннулировано.',html_content='<p>Наказание аннулировано.</p>',create_date=now-i)
    tok=m.knowledge_forum_ingest(c,'forum_thread',tid,pid,1,'reply_statement',data,now)
    m.forum_case_reply_store(c,tok,data,'same','no_recognized_signal',now)
   m.editorial_mark_post(c,'forum_thread',tid,now)
 m.editorial_reconcile(now)
 with m.db() as c:
  feed=m.editorial_newsdesk_read(c,now)
  assert len(feed['research'])<=4,feed
  assert feed['research'][0]['reason']=='closed_case_with_substantive_statement',feed
  assert 'forum%3A113' in feed['research'][0]['href']
  assert len([x for x in feed['research'] if x['reason']=='closed_reply_needs_automatic_verdict'])==3
  assert not any(x['publication_ready'] for x in feed['research'])
  rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:113'").fetchone()[0]
 brief=m.editorial_brief('forum:113',rev)
 assert brief['forum_editorial_packet']['plan'][0]['section']=='original_claim'
 assert brief['forum_editorial_packet']['plan'][1]['section']=='observed_replies'
 outline=brief['local_editorial_outline'];assert outline['state']=='draft_for_review' and not outline['publication_ready']
 assert {x['section'] for x in outline['facts']}=={'original','reply'}
 assert any('снятии наказания' in x['attributed_text'] for x in outline['facts'])
 assert all(ref in {x['ref'] for x in outline['facts']} for beat in outline['beats'] for ref in beat['refs'])
 assert not m.editorial_source_draft(dict(brief,verification='conflict'),now)
 assert not m.editorial_source_draft(dict(brief,forum_recheck_pending=True),now)

 from panel_ui import editorial_brief_html
 html=editorial_brief_html(brief);assert 'Черновой редакционный план' in html and 'Полномочия автора ответа' in html
 print('Forum case ranking PASS: structured older reply over 13 closed-only candidates, 3 filler cap, exact references, local human-review outline, no publication or model')
