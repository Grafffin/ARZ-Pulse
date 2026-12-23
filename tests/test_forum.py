import base64,importlib.util,sys,threading,urllib.request,urllib.error,urllib.parse,shutil,json,tempfile,pathlib,types,time,os
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py')
 (d/'panel.password').write_text('fixture-password');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 def raw(data):return json.dumps(dict(status='success',data=data),ensure_ascii=False).encode()
 lst=raw([dict(thread_id=111111,thread_title='Аукцион | Отель №1',prefix='',is_closed=True,is_pinned=False,last_message_date=1798050200,username_last_message='do-not-store'),
          dict(thread_id=222222,thread_title='Правила торгов',prefix='Правила',is_closed=True,last_message_date=1798050200)])
 a=m.external_forum_list(lst,True);assert len(a)==1 and 'do-not-store' not in repr(a) and 'Закрыта' in a[0][4]
 search=raw([dict(thread_id=111111,title='Аукцион | Отель',url='https://forum.arizona-rp.com/threads/111111/post-222222',
        snippet='Аукцион завершен. Победитель: Game_Nickname Ставка: 29.000.000.000$ лишний текст',create_date=1798050200),
        dict(thread_id=111111,title='Аукцион | Отель',url='https://evil.example/threads/111111/post-333333',snippet='Аукцион завершен',create_date=1798050200),
        dict(thread_id=111111,title='Аукцион | Отель',url='https://forum.arizona-rp.com/threads/111111/post-444444',snippet='Моя ставка: 1$',create_date=1798050200)])
 b=m.external_forum_results(search);assert len(b)==1 and 'Непроверенный' in b[0][4] and '29000000000 $' in b[0][4] and 'лишний текст' not in repr(b)
 assert m.external_forum_key()==''
 try:m.external_forum_enable(True);assert False
 except ValueError:pass
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o644);assert m.external_forum_key()==''
 key.chmod(0o600);assert m.external_forum_key()=='a'*32
 m.external_forum_enable(True)
 with m.db() as c:assert c.execute("SELECT count(*) FROM external_sources WHERE id LIKE 'forum.%' AND enabled=1").fetchone()[0]==11
 now=int(time.time());mode,due=m.external_forum_reserve(now);assert mode=='quota'
 assert m.external_forum_reserve(now+1)==('wait',now+15)
 with m.db() as c:
  c.execute("UPDATE forum_budget SET checked=?,remaining=50 WHERE id=1",(now,))
 for i in range(1,40):assert m.external_forum_reserve(now+i*15)[0]=='fetch'
 assert m.external_forum_reserve(now+600)==('wait',now+86400)
 print('PASS 40 rolling request ceiling, 15s spacing, quota first, minimum metadata and public links')
 with m.db() as c:
  c.execute('DELETE FROM forum_calls');c.execute('UPDATE forum_budget SET checked=0,remaining=0,cooldown=0')
 m.external_forum_request=lambda url,key:(200,{},json.dumps(dict(status='success',data=dict(remaining=dict(day=49,minute=5)))).encode())
 assert m.external_forum_tick('forum.3767',m.EXTERNAL_SPECS['forum.3767'][2],now)
 with m.db() as c:assert c.execute('SELECT remaining FROM forum_budget').fetchone()==(40,)
 # Advance fake global reserve clock without waiting; simulate a live list response.
 m.external_forum_request=lambda url,key:(200,{},lst)
 assert m.external_forum_tick('forum.3767',m.EXTERNAL_SPECS['forum.3767'][2],now+30)
 with m.db() as c:assert c.execute("SELECT count(*) FROM external_entries WHERE provider='forum_thread'").fetchone()==(1,)
 m.external_forum_request=lambda url,key:(429,{'Retry-After':'120'},b'')
 m.external_forum_tick('forum.results',m.EXTERNAL_SPECS['forum.results'][2],now+60)
 with m.db() as c:assert c.execute('SELECT cooldown FROM forum_budget').fetchone()[0]>=now+100
 m.external_forum_request=lambda url,key:(403,{},b'')
 m.external_forum_tick('forum.results',m.EXTERNAL_SPECS['forum.results'][2],now+300)
 with m.db() as c:assert c.execute("SELECT count(*) FROM external_sources WHERE id LIKE 'forum.%' AND enabled=1").fetchone()==(0,)
 print('PASS quota response, saved baseline, 429 global cooldown, 403 disables only forum')
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(server.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 try:
  r=urllib.request.urlopen(urllib.request.Request(base+'/?page=external',headers=auth));body=r.read().decode()
  assert 'Включить Drake' in body and 'Ключ настроен' in body and 'https://forum.arizona-rp.com/threads/111111/' in body and 'a'*32 not in body
  r=urllib.request.urlopen(urllib.request.Request(base+'/forum-enable',headers=auth,data=urllib.parse.urlencode(dict(csrf=m.CSRF,enabled=1)).encode()))
  assert r.status==200
  try:urllib.request.urlopen(urllib.request.Request(base+'/forum-enable',headers=auth,data=b'csrf=bad&enabled=0'));assert False
  except urllib.error.HTTPError as e:assert e.code==400
  print('PASS real authenticated panel fixture, enable/pause controls, CSRF, key non-disclosure')
 finally:server.shutdown();server.server_close();th.join()
