import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,json,base64,threading,urllib.request
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());root='https://forum.arizona-rp.com/'
 def stamp(delta):return datetime.datetime.fromtimestamp(now+delta,datetime.timezone.utc).isoformat()
 def ent(t):return (str(t),'Фиктивная жалоба '+str(t),root+'threads/'+str(t)+'/',stamp(-20),'Drake · Жалоба: заявление, не доказанный факт · Закрыта')
 ids=list(range(111,120));m.external_save('forum.3630',[ent(t) for t in ids],{},now)
 recognized='В тексте: жалоба принята · требует проверки полномочий автора'
 # Each synthetic reply has no actor information, only exact current metadata.
 settings=[(111,'Закрыта',recognized,stamp(-60)),(112,'Закрыта','Решение не распознано · читать оригинал',stamp(-60)),(113,'Открыта',recognized,stamp(-60)),(114,'Закрыта',recognized,stamp(-8*86400)),(115,'Закрыта',recognized,stamp(-2*86400)),(116,'Закрыта',recognized,stamp(-30).split('+')[0]),(117,'Закрыта',recognized,stamp(-60)),(118,'Закрыта',recognized,stamp(-60)),(119,'Закрыта',recognized,stamp(-60))]
 with m.db() as c:
  for t,status,label,date in settings:
   tid=str(t);pid=str(t+10000)
   c.execute("INSERT OR REPLACE INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated,original_id,post_id,status,reply_date,reply_url,reply_label) VALUES(?,?,?,?,?,'done',?,?,?,?,?,?,?,?)",(tid,'forum.3630','forum_thread',1,'fixture',now,now,str(t+20000),pid,status,date,root+'threads/'+tid+'/post-'+pid,label))
 # Auction summary agreement is not an independent source. Missing fields or
 # unknown date cannot enter the concrete lane, even when state says agreement.
 entries=[]
 with m.db() as c:
  for i in range(3):entries.append((str(701+i),'Фиктивный аукцион '+str(301+i),root+'threads/'+str(301+i)+'/post-'+str(701+i),stamp(-10),'Drake · Аукцион завершён'))
 m.external_save('forum.results',entries,{},now)
 with m.db() as c:
  for i,state,currency,closed in ((0,'agreement','$',1),(1,'partial','$',1),(2,'agreement','',1)):
   c.execute("INSERT OR REPLACE INTO auction_checks(post_id,thread_id,source_id,revision,state,due,updated,winner,amount,currency,closed,post_date) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(str(701+i),str(301+i),'forum.results',1,state,now,now,'Fixture_Game','12345',currency,closed,stamp(-80)))
 # Official source URL and date; ambiguous timezone excluded.
 m.external_save('official.patchnotes',[('123456789','Фиктивное обновление','https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456789-patch',stamp(-40),'официальное'),('123456790','Публикация без времени','https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456790-patch',stamp(-40).split('+')[0],'официальное')],{},now)
 m.editorial_reconcile(now)
 with m.db() as c:
  c.execute("UPDATE editorial_events SET verification='conflict' WHERE event_id='forum:117'")
  c.execute("INSERT INTO editorial_dirty VALUES('forum:118',?)",(now,))
 m.editorial_change('forum:119',1,'dismissed','')
 def found(**q):return {row[0] for row in m.editorial_rows({'focus':['concrete'],**{k:[str(v)] for k,v in q.items()}})[0]}
 expected={'forum:111','forum:115','forum:301','official:123456789'}
 assert found()==expected,found()
 assert found(fresh='day')==expected-{'forum:115'}
 assert found(fresh='week')==expected and found(fresh='archive')==set()
 assert found(server='Drake')=={'forum:111','forum:115','forum:301'}
 with m.db() as c:
  assert m.editorial_concrete_counts(c,now)==dict(auction=1,complaint=2,official_update=1)
  counts,reasons=m.editorial_concrete_summary(c,now)
  assert counts==dict(auction=1,complaint=2,official_update=1)
  assert reasons==dict(ready=4,conflict=1,dirty=1,dismissed=1,no_direct_evidence=1,outside_window=1,basis_missing_or_invalid=5),reasons
 assert m.editorial_desk_counts(now)['concrete']==4
 # Existing signal view still includes recognized and unrecognized replies.
 assert m.editorial_rows({'focus':['signals']})[1]>4
 # Current source gate excludes a disabled category without mutating its records.
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
 assert found()=={'forum:301','official:123456789'}
 with m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id='forum.3630'")
 assert found()==expected
 # Changing current metadata without refreshing the card cannot count it.
 with m.db() as c:c.execute("UPDATE external_entries SET revision=revision+1 WHERE provider='forum_thread' AND remote_id='111'")
 assert found()==expected-{'forum:111'}
 # Date only: allowed for official publication, not for reply/auction.
 assert m.editorial_basis_stamp('2026-12-23','official',now)>0
 assert m.editorial_basis_stamp('2026-12-23','complaint',now)==0
 s=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=s.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(s.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  body=urllib.request.urlopen(urllib.request.Request(base+'/?page=editorial&focus=concrete',headers=auth)).read().decode()
  assert 'Дата конкретного основания' in body and 'не доказанный факт' in body and 'Фиктивная жалоба 115' in body and 'Фиктивная жалоба 112' not in body
  with urllib.request.urlopen(urllib.request.Request(base+'/healthz',headers={'Host':'127.0.0.1:8788'})) as resp:j=json.loads(resp.read())
  assert j['editorial_concrete_week']==dict(auction=1,complaint=1,official_update=1)
  assert j['editorial_concrete_reasons']['stale_or_other']==1 and sum(j['editorial_concrete_reasons'].values())==14
  assert 'Fixture_Game' not in json.dumps(j['editorial_concrete_week'])+json.dumps(j['editorial_concrete_reasons'])
 finally:s.shutdown();s.server_close();th.join()
 print('PASS concrete-evidence lane: current explicit dated official/reply/agreement only, age on evidence not last activity, scope/source/dirty/conflict/dismissed/stale guards, no publication claim')
