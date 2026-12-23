import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 k=m.DATA/'forum-api.key';k.write_text('a'*32);k.chmod(0o600);m.external_forum_enable(True)
 m.capacity=lambda:True;now=int(time.time())
 def entry(tid):return (str(tid),'Жалоба на игрока','https://forum.arizona-rp.com/threads/'+str(tid)+'/','2026-12-23','Drake · Жалоба: заявление · Закрыта')
 m.external_save('forum.3630',[entry(111)],{},now);m.external_save('forum.3630',[entry(111),entry(222)],{},now+1)
 with m.db() as c:
  c.execute("UPDATE forum_details SET phase='done',reply_label='Ответов пока нет',status='Закрыта' WHERE thread_id='111'")
  c.execute("UPDATE forum_details SET phase='done',reply_label='Решение не распознано · читать оригинал',reply_url='https://forum.arizona-rp.com/threads/222/post-333',reply_date='2026-12-23T12:00:00+00:00' WHERE thread_id='222'")
  assert c.execute("SELECT count(*) FROM forum_details").fetchone()[0]==2
 m.editorial_reconcile(now+1)
 def get(**q):return m.editorial_rows({k:[str(v)] for k,v in q.items()})
 assert get(q='forum:111')[0][0][4]=='needs_review'
 assert get(q='forum:222')[0][0][4]=='reply_available'
 assert get(verification='reply_available',server='Drake')[1]==1 and get(verification='reply_available',server='Phoenix')[1]==0
 e=json.loads(get(q='forum:111')[0][0][7])[0];assert e['reply_label']=='Ответов пока нет' and not e['reply_url']
 # Re-run migration after simulating previous wrong label; revision resets on actual evidence change.
 with m.db() as c:
  c.execute("UPDATE editorial_events SET verification='reply_available',fingerprint='old' WHERE event_id='forum:111'")
  c.execute("DELETE FROM editorial_migrations WHERE name='evidence_v2'")
 m.editorial_init();assert m.editorial_reconcile(now+2)==2
 assert get(q='forum:111')[0][0][4:6]==('needs_review',2)
 m.editorial_init();assert m.editorial_reconcile(now+3)==0
 s=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=s.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(s.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  r=urllib.request.urlopen(urllib.request.Request(base+'/?page=editorial&verification=needs_review&server=Drake',headers=auth));body=r.read().decode()
  assert 'Ответов пока нет' in body and 'Закрытая тема не равна наказанию' in body and 'forum:222' not in body
  payload=urllib.parse.urlencode(dict(csrf=m.CSRF,id='forum:111',revision=2,state='review',note='Проверить оригинал',verification='needs_review',server='Drake',state_filter='all',p=1)).encode()
  r=urllib.request.urlopen(urllib.request.Request(base+'/editorial-review',headers=auth,data=payload))
  assert 'verification=needs_review' in r.url and 'server=Drake' in r.url and 'state=all' in r.url
 finally:s.shutdown();s.server_close();th.join()
print('PASS no reply is not reply_available; evidence v2 migration idempotent and filters preserved; no raw claims')
