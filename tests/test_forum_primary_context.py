import importlib.util,sys,types,tempfile,pathlib,shutil,time,datetime,json
from panel_ui import forum_queue_card,editorial_original_context_html
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 now=int(time.time());t=datetime.datetime.fromtimestamp(now-20,datetime.timezone.utc).isoformat();root='https://forum.arizona-rp.com/threads/'
 e=('111','Fixture',root+'111/',t,'Drake · Жалоба: заявление, не доказанный факт · Закрыта')
 m.external_save('forum.3630',[e],{},now);m.editorial_reconcile(now)
 bodies=dict(id=111,pages_count=1,thread_post_id=1000,prefix='',is_closed=True,create_date=now-300,
   text_content='Инвентарь и транспорт. SECRET_FIXTURE_BODY',html_content='<blockquote>транспорт</blockquote><div>Инвентарь</div><div class="signature">семья</div>',
   post_count=1,last_post_id=1001,creator={'nickname':'SECRET_FIXTURE_USER'})
 replies=[bodies,['1000','1001'],dict(id=1001,thread=dict(id=111,is_closed=True),url=root+'111/post-1001',create_date=now-20,text_content='Жалоба принята.')]
 calls=[]
 def req(url,key):
  calls.append(url);return 200,{},json.dumps(dict(status='success',data=replies.pop(0))).encode()
 m.external_forum_request=req;m.external_forum_reserve=lambda now:('ok',now)
 for i in range(3):assert m.external_forum_detail_tick(now+i*30)
 assert len(calls)==3 and calls[1].endswith('/posts?page=1')
 m.editorial_reconcile(now+100)
 m.external_save('forum.3630',[e,('222','Related fixture',root+'222/',t,'Drake · Жалоба: заявление, не доказанный факт')],{},now+101)
 m.editorial_reconcile(now+102)
 with m.db() as c:
  a=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:111'").fetchone()[0]
  z=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:222'").fetchone()[0]
 m.editorial_relation_add('forum:111',a,'forum:222',z,'context',True)
 packet=m.editorial_packet('forum:111',a,[f'forum:222@{z}'])
 assert any(x['url']==root+'111/post-1000' and any(v['provider']=='forum_original_reference' for v in x['evidence']) for x in packet['references'])
 assert any('original_statement_date' in x['date_kinds'] for x in packet['source_chronology']['dated'])
 assert not packet['publication_ready'] and not packet['independent_confirmation']
 with m.db() as c:
  q=m.forum_primary_quality(c);assert q['observed']==1 and q['last_page_crosscheck']=={'match':1} and q['automatic_extra_requests']==0
  r=c.execute('SELECT * FROM forum_primary_observation').fetchone();assert 'SECRET_FIXTURE' not in repr(r)
  rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:111'").fetchone()[0]
  b=m.editorial_brief_read(c,'forum:111',rev);ctx=b['original_statement_context']
  assert ctx['topics']==['инвентарь'] and ctx['source_url'].endswith('/post-1000') and ctx['source_date'] and not ctx['publication_ready'],ctx
  assert 'SECRET_FIXTURE' not in repr(ctx) and 'Исходное заявление' in editorial_original_context_html(ctx)
  assert 'Контекст первого поста' in forum_queue_card(m.forum_queue_dashboard(c,now+100))
  c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
  assert m.forum_primary_quality(c)['observed']==0 and m.forum_primary_current(c,'forum:111',b['source_records'],now)==None
  c.execute("UPDATE external_sources SET enabled=1 WHERE id='forum.3630'")
  c.execute("UPDATE external_entries SET revision=revision+1 WHERE remote_id='111'")
  assert m.forum_primary_quality(c)['observed']==0
 assert m.forum_primary_observation(dict(text_content='транспорт',create_date=now+100,last_post_id=True,post_count=True),now)==('','text_only','[]',None,None)
 assert m.forum_primary_observation(dict(text_content='инвентарь',html_content='<script>инвентарь</script>'),now)[2]=='[]'
 print('PASS 3 unchanged API calls, exact source/date, intersection excludes quote/signature, no raw body/author, shape/hint counters, paused/revision gates and UI')
