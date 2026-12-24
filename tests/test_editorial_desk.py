import importlib.util,sys,types,tempfile,pathlib,shutil,time,base64,threading,urllib.request,urllib.error,urllib.parse,json,datetime
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}');(d/'panel.password').write_text('fixture-password')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());stamp=datetime.datetime.fromtimestamp(now-20,datetime.timezone.utc).isoformat()
 def ent(t,title):return (t,title,'https://forum.arizona-rp.com/threads/'+t+'/',stamp,'Drake · Аукционная тема · Открыта')
 m.external_save('forum.3767',[ent('111','Отель первый'),ent('222','Отель <script>'),ent('333','Киоск')],{},now)
 m.external_save('official.patchnotes',[('123456789','Патч','https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456789-patch',stamp,'официальное')],{},now)
 m.editorial_reconcile(now)
 with m.db() as c:c.execute("UPDATE editorial_events SET verification='conflict' WHERE event_id='forum:333'")
 m.editorial_relation_add('forum:111',1,'forum:222',1,'context',True)
 def q(**kwargs):return m.editorial_rows({k:[str(v)] for k,v in kwargs.items()})
 counts=m.editorial_desk_counts(now)
 assert counts==dict(total=4,signals_today=1,unchecked=2,conflicts=1,related=2,dirty=0,yt_refs=0,concrete=1,action=1,official_titles=0,official_tg=0),counts
 assert q(focus='signals',fresh='day')[1]==1 and q(focus='unchecked')[1]==2 and q(focus='conflicts')[1]==1 and q(focus='related')[1]==2
 assert q(focus='invalid')[3]['focus']=='all'
 options=m.editorial_find_related('forum:111',1,'отель')
 assert len(options)==1 and options[0]['id']=='forum:222'
 assert not m.editorial_find_related('forum:111',1,'%') and len(m.editorial_find_related('forum:111',1,'forum:222'))==1
 with m.db() as c:c.execute("INSERT INTO editorial_dirty VALUES('forum:222',?)",(now,))
 assert m.editorial_desk_counts(now)['dirty']==1 and q(focus='dirty')[1]==1 and not m.editorial_find_related('forum:111',1,'отель')
 m.editorial_reconcile(now)
 m.editorial_change('forum:222',1,'dismissed','')
 assert m.editorial_desk_counts(now)['unchecked']==1
 s=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=s.serve_forever,daemon=True);th.start()
 base='http://127.0.0.1:'+str(s.server_port);auth={'Authorization':'Basic '+base64.b64encode(b'admin:fixture-password').decode()}
 def get(path):
  return urllib.request.urlopen(urllib.request.Request(base+path,headers=auth)).read().decode()
 try:
  assert m.APP_VERSION in get('/?page=editorial') and f'YouTube · {len(m.EXT_YT_CHANNELS)} каналов' in get('/?page=external')
  body=get('/?page=editorial&focus=signals&fresh=day');assert 'Рабочий стол редакции' in body and 'Свежие основания' in body and 'Патч' in body and 'Отель первый' not in body
  body=get('/editorial-brief?'+urllib.parse.urlencode(dict(id='forum:111',revision=1,find='Отель')))
  assert 'Найти другую карточку' in body and 'Отель &lt;script&gt;' in body and 'name=target_id value="forum:222"' in body and '<script>' not in body
  js=json.loads(get('/editorial-brief?'+urllib.parse.urlencode(dict(id='forum:111',revision=1,find='Отель',format='json'))))
  assert 'related_options' not in js and 'publication_ready' in js and not js['publication_ready']
 finally:s.shutdown();s.server_close();th.join()
 print('PASS desk counts/focus, dated signals, dirty/dismissed handling, literal target search, current revision, safe HTML and no auto linkage')
