import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 now=int(time.time());m.capacity=lambda:True
 k=m.DATA/'forum-api.key';k.write_text('a'*32);k.chmod(0o600);m.external_forum_enable(True)
 def stamp(n):return datetime.datetime.fromtimestamp(n,datetime.timezone.utc).isoformat()
 assert m.editorial_source_stamp('2026-99-99',now)==0 and m.editorial_source_stamp(stamp(now+7200),now)==0
 assert m.editorial_priority('auction','same_post_agreement',now-200,1,now)>m.editorial_priority('auction','needs_review',now-30*86400,0,now)
 assert m.editorial_priority('complaint','conflict',now-5,0,now)<=20
 assert m.editorial_priority('official_update','official_reference',0,0,now)<=35
 entries=[('111','Старая тема','https://forum.arizona-rp.com/threads/111/',stamp(now-40*86400),'Drake · Аукционная тема · Закрыта'),('222','Свежая тема','https://forum.arizona-rp.com/threads/222/',stamp(now-60),'Drake · Аукционная тема · Открыта')]
 m.external_save('forum.3767',entries,{},now)
 m.external_save('official.patchnotes',[('123456789','Патч без даты','https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456789-patch')],{},now)
 m.editorial_reconcile(now)
 rows,total,*_=m.editorial_rows({'sort':['priority']})
 assert total==3 and rows[0][0]=='forum:222' and rows[-1][0]=='forum:111'
 assert m.editorial_rows({'fresh':['day']})[1]==1 and m.editorial_rows({'fresh':['archive']})[1]==1 and m.editorial_rows({'fresh':['unknown']})[1]==1
 assert rows[0][10]>0 and rows[0][11]==1
 # An actual matching reply can make an old thread newsworthy again.
 with m.db() as c:
  c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,reply_url,reply_date) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",('111','forum.3767','forum_thread',1,'old','done',now,now,'10','11','https://forum.arizona-rp.com/threads/111/post-11',stamp(now-10)))
 assert m.editorial_rows({'fresh':['day']})[1]==2
 assert m.editorial_rows({'q':['111']})[0][0][10]==now-10
 with m.db() as c:
  c.execute("UPDATE forum_details SET revision=2 WHERE thread_id='111'")
 assert m.editorial_rows({'fresh':['day']})[1]==1
 with m.db() as c:
  c.execute("UPDATE forum_details SET revision=1,reply_url='https://forum.arizona-rp.com/threads/222/post-11' WHERE thread_id='111'")
 assert m.editorial_rows({'fresh':['day']})[1]==1
 with m.db() as c:
  c.execute("UPDATE forum_details SET reply_url='https://forum.arizona-rp.com/threads/111/post-11',reply_date=? WHERE thread_id='111'",(stamp(now+7200),))
 assert m.editorial_rows({'fresh':['day']})[1]==1
 flags='Drake · Непроверенный поисковый фрагмент · Аукцион завершён'
 m.external_save('forum.results',[('888','old result','https://forum.arizona-rp.com/threads/333/post-888',stamp(now-40*86400),flags)],{},now)
 m.editorial_reconcile(now)
 with m.db() as c:
  c.execute("UPDATE auction_checks SET state='partial',post_date=? WHERE post_id='888'",(stamp(now-30),))
 assert m.editorial_rows({'q':['333']})[0][0][10]==now-30
 with m.db() as c:
  c.execute("UPDATE auction_checks SET thread_id='444' WHERE post_id='888'")
 assert m.editorial_rows({'q':['333']})[0][0][10]==now-40*86400
 print('PASS matching recent reply/result freshness; stale revision, wrong links, future date excluded')
