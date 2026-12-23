import importlib.util,sys,types,tempfile,pathlib,shutil,time,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 k=m.DATA/'forum-api.key';k.write_text('a'*32);k.chmod(0o600);m.external_forum_enable(True)
 m.capacity=lambda:True;now=int(time.time())
 flags='Drake · Непроверенный поисковый фрагмент · Аукцион завершён · В тексте победитель: Fake_Game · Сумма: 29000000000 $'
 ent=('888','Аукцион: отель','https://forum.arizona-rp.com/threads/111/post-888','2026-12-23',flags)
 assert m.external_auction_candidate_fields(flags)==('Fake_Game','29000000000','$')
 assert m.external_auction_fields('Аукцион завершен. Победитель: Fake_Game Ставка: 29.000.000.000$')==('Fake_Game','29000000000','$')
 assert m.external_auction_fields('Подпись. Аукцион завершен. Победитель: Fake_Game')==('','','')
 assert m.external_auction_verdict(('a','1','$'),('a','1','$'),True)=='agreement'
 assert m.external_auction_verdict(('a','1','$'),('b','1','$'),True)=='conflict'
 assert m.external_auction_verdict(('a','1','$'),('','',''),True)=='body_missing'
 assert m.external_auction_verdict(('a','1','$'),('a','1','$'),False)=='partial'
 assert m.external_save('forum.results',[ent],{},now)
 with m.db() as c:assert c.execute('SELECT state FROM auction_checks').fetchone()==('queued',)
 def raw(pid,tid,body,closed=True):return 200,{},json.dumps(dict(status='success',data=dict(id=pid,thread=dict(id=tid,is_closed=closed),url=f'https://forum.arizona-rp.com/posts/{pid}/',create_date=now,text_content=body)),ensure_ascii=False).encode()
 m.external_forum_request=lambda uri,key:raw(888,111,'Аукцион завершен. Победитель: Fake_Game Ставка: 29.000.000.000$ НЕ СОХРАНЯТЬ')
 assert m.external_auction_tick(now)
 with m.db() as c:
  r=c.execute('SELECT state,winner,amount,currency,closed FROM auction_checks').fetchone()
  assert r==('agreement','Fake_Game','29000000000','$',1)
  assert 'НЕ СОХРАНЯТЬ' not in repr(c.execute('SELECT * FROM auction_checks').fetchall())
 rows,total,*_=m.forum_rows({'kind':['result'],'state':['agreement']});assert total==1 and rows[0][-5:] == ('agreement','Fake_Game','29000000000','$',1)
 # New revision invalidates comparison; stale winner cannot survive.
 ent2=(*ent[:4],flags.replace('29000000000','28000000000'))
 assert m.external_save('forum.results',[ent2],{},now+30)
 with m.db() as c:assert c.execute('SELECT state,winner,revision FROM auction_checks').fetchone()==('queued','',2)
 assert m.external_auction_tick(now+30)
 with m.db() as c:assert c.execute('SELECT state FROM auction_checks').fetchone()==('conflict',)
 assert m.forum_rows({'kind':['result'],'state':['conflict']})[1]==1
 m.external_forum_enable(False)
 assert not m.external_auction_tick(now+60)
 print('PASS auction claim normalization, explicit outcome, same-post identity, conflict, missing body, revision invalidation, pause and filters')
