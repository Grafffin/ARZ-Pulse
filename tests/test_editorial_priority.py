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
 assert m.editorial_reconcile(now+100)==0
 with m.db() as c:assert c.execute("SELECT max(revision) FROM editorial_events").fetchone()==(1,)
 print('PASS source-time freshness not ingest time, date filters, priority order, conflict cap, unknown date, no artificial revision')
