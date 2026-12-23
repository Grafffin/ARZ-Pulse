import importlib.util,sys,types,tempfile,pathlib,shutil,time,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 k=m.DATA/'forum-api.key';k.write_text('a'*32);k.chmod(0o600);m.external_forum_enable(True)
 m.capacity=lambda:True;now=int(time.time())
 b=next(sid for sid,spec in m.EXT_FORUM_CONFIG.items() if spec['server']=='Phoenix' and spec['kind']=='result')
 def entry(server,tid=111,pid=888):
  return (str(pid),'Аукцион',f'https://forum.arizona-rp.com/threads/{tid}/post-{pid}','2026-12-23',server+' · Непроверенный поисковый фрагмент · Аукцион завершён')
 def create(tid,pid,n):
  m.external_save('forum.results',[entry('Drake',tid,pid)],{},n)
  m.external_save(b,[entry('Phoenix',tid,pid)],{},n+1)
  m.editorial_reconcile(n+1)
 create(111,888,now);create(222,999,now)
 calls=[]
 def raw(d):return json.dumps(dict(status='success',data=d)).encode()
 def request(url,key):
  calls.append(url);assert url.endswith('/thread/111/category');return 200,{},raw(dict(id=3767,ignored='do not store'))
 m.external_forum_request=request
 assert m.external_forum_scope_tick(now+2)
 assert not m.external_forum_scope_tick(now+3) # global spacing
 m.editorial_reconcile(now+3)
 e=m.editorial_rows({'q':['forum:111']})[0][0]
 assert e[4]=='conflict' and e[5]==2
 p=json.loads(e[7])[0]['category_lookup'];assert p['node_id']==3767 and p['server']=='Drake' and p['state']=='mapped' and 'ignored' not in repr(p)
 assert m.editorial_brief('forum:111',2)['source_records'][0]['category_lookup']['node_id']==3767
 assert m.external_forum_category_parse(raw('3767'))==('mapped',3767,'Drake')
 assert m.external_forum_category_parse(raw({'category_id':99999999}))==('unmapped',99999999,'')
 for bad in [raw({'id':3767,'node_id':333}),raw({'title':'Drake'}),raw(True),raw(-1)]:
  try:m.external_forum_category_parse(bad);assert False
  except ValueError:pass
 m.external_forum_request=lambda *args:(403,{},b'')
 assert m.external_forum_scope_tick(now+20)
 with m.db() as c:
  assert c.execute("SELECT state FROM forum_scope_checks WHERE thread_id='222'").fetchone()==('access_denied',)
  assert c.execute("SELECT cooldown FROM forum_scope_policy").fetchone()[0]>=now+7*86400
  assert c.execute("SELECT count(*) FROM external_sources WHERE id LIKE 'forum.%' AND enabled=1").fetchone()==(len(m.EXT_FORUM_CONFIG),)
 assert not m.external_forum_scope_tick(now+40)
 print('PASS direct category metadata, strict shapes, mapped not auto verdict, scope proof in brief, 15s spacing, optional endpoint denial pauses only optional method')
