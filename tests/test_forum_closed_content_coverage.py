"""Current exact closed-reply content distinctions, no actor values or new API."""
import datetime,importlib.util,json,pathlib,shutil,sys,tempfile,time,types
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as tmp:
 d=pathlib.Path(tmp);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None);sys.modules['radar']=types.SimpleNamespace();sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 now=int(time.time());root='https://forum.arizona-rp.com/threads/'
 def stamp(delta):return datetime.datetime.fromtimestamp(now+delta,datetime.timezone.utc).isoformat()
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 data=[('100',None,None),('101','Закрыто.','no_recognized_signal'),('102','Наказание снято.','no_recognized_signal'),('103','Жалоба принята.','same_label'),('104','Упомянут пункт 1.2.','no_recognized_signal'),('105','Благодарю.','no_recognized_signal'),('106','Жалоба отклонена.','conflicting_labels'),('107','Жалоба принята.','same_label')]
 assert m.external_save('forum.3630',[(tid,'fixture',root+tid+'/',stamp(-10),'Drake · Жалоба: заявление, не доказанный факт · Закрыта') for tid,_,_ in data],{},now)
 with m.db() as c:
  for tid,body,comp in data:
   pid=str(int(tid)+1000);orig=str(int(tid)+2000)
   c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,status,reply_date,reply_url,reply_label) VALUES(?,'forum.3630','forum_thread',1,'fixture','done',?,?,?,?, 'Закрыта',?,?,?)",(tid,now,now,orig,pid,stamp(-20),root+tid+'/post-'+pid,'Решение не распознано · читать оригинал'))
   if body:
    row=dict(text_content=body,html_content='<p>'+body+'</p>',create_date=now-20,author_id=1234567,author_name='PRIVATE_FIXTURE',author=dict(id=9876543,name='PRIVATE_AUTHOR',is_staff=True,unknown='PRIVATE_UNKNOWN'))
    token=m.knowledge_forum_ingest(c,'forum_thread',tid,pid,1,'reply_statement',row,now)
    m.forum_case_reply_store(c,token,row,'same',comp,now)
   if tid=='107':c.execute("UPDATE external_entries SET revision=2 WHERE remote_id='107'")
   m.editorial_mark_post(c,'forum_thread',tid,now)
  before=list(c.iterdump());coverage=m.forum_closed_reply_content_summary(c,now)
  assert before==list(c.iterdump())
  assert coverage['current_recent']==7 and coverage['bands']=={'legacy_not_reobserved':1,'formal_closure_only':1,'substantive_administrative_statement':1,'explicit_disposition_statement':1,'literal_context_only':1,'no_known_statement':1,'uncertain_representation':1},coverage
  assert coverage['author_locator_shape_observed']==6 and coverage['role_shape_observed']==6 and coverage['authority_verified']==0
  shape=m.forum_case_reply_summary(c)['field_shapes']
  assert shape['post.author_id:int']==6 and shape['post.author_name:str']==6 and shape['author.is_staff:bool']==6
  assert all(x not in repr(list(c.execute('SELECT * FROM forum_case_reply_observation'))) for x in ('PRIVATE_FIXTURE','PRIVATE_AUTHOR','PRIVATE_UNKNOWN','1234567','9876543'))
 m.editorial_reconcile(now)
 with m.db() as c:
  desk=m.editorial_newsdesk_read(c,now)
  assert any('forum%3A102' in card['href'] and card['reason']=='closed_case_with_substantive_statement' for card in desk['research']),desk
  assert not any('forum%3A101' in card['href'] for card in desk['research']),desk # lower-value closure-only
  diagnostic=m.editorial_diagnostics(c,now);assert diagnostic['closed_reply_content']==coverage
  assert not diagnostic['publication_ready']
 print('Closed content coverage PASS: seven categories, selected-current only, flat/nested author key types no values, formal filler lower, read-only; $0')
