import importlib.util,sys,types,tempfile,pathlib,shutil,time,json,datetime
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 k=m.DATA/'forum-api.key';k.write_text('a'*32);k.chmod(0o600);m.external_forum_enable(True)
 m.capacity=lambda:True
 now=int(time.time())
 def day(offset):return datetime.datetime.fromtimestamp(now+offset*86400,datetime.timezone.utc).date().isoformat()
 def raw(data):return 200,{},json.dumps(dict(status='success',data=data),ensure_ascii=False).encode()
 ent=('111','Аукцион: тест','https://forum.arizona-rp.com/threads/111/',day(-1),'Drake · Закрыта')
 old=('222','Аукцион: старый','https://forum.arizona-rp.com/threads/222/',day(-2),'Drake · Закрыта')
 assert m.external_save('forum.3767',[old,ent],{},now)
 with m.db() as c:
  assert c.execute('SELECT thread_id,phase FROM forum_details').fetchall()==[('111','thread')]
 replies=[raw(dict(id=111,pages_count=2,thread_post_id=1,prefix='Завершено',is_closed=True)),raw(['7','8']),raw(dict(id=8,thread=dict(id=111,is_closed=True),url='https://forum.arizona-rp.com/posts/8/',create_date=now,text_content='Аукцион завершен. Победитель: TEST_PLAYER',html_content='<p>Аукцион завершен. Победитель: TEST_PLAYER</p>'))]
 urls=[]
 def req(url,key):
  urls.append(url);return replies.pop(0)
 m.external_forum_request=req
 for step in (0,30,60):
  # Persisted wall time can be earlier than artificial test clock.
  assert m.external_forum_detail_tick(now+step)
 assert [u.split('/api/v1/')[1] for u in urls]==['forum/thread/111','forum/thread/111/posts?page=2','forum/post/8']
 with m.db() as c:
  r=c.execute('SELECT phase,status,reply_url,reply_label FROM forum_details').fetchone()
  assert r[0]=='done' and 'Закрыта' in r[1] and r[2].endswith('/post-8') and 'аукцион завершён' in r[3] and 'TEST_PLAYER' not in repr(r)
 assert m.external_save('forum.3767',[old,ent],{},now+90)
 with m.db() as c:assert c.execute('SELECT phase FROM forum_details').fetchone()==('done',)
 e2=(*ent[:3],day(0),'Drake · Открыта')
 assert m.external_save('forum.3767',[old,e2],{},now+120)
 with m.db() as c:assert c.execute('SELECT phase,reply_url,revision FROM forum_details').fetchone()==('thread','',2)
 m.external_forum_enable(False)
 assert not m.external_forum_detail_tick(now+180)
 assert m.external_forum_detail_label('Ник пользователя якобы нарушил правило')=='Решение не распознано · читать оригинал'
 print('PASS baseline newest, thread→page→post, safe link, no raw body, revision invalidation, pause')
