import importlib.util,sys,types,tempfile,pathlib,shutil,time,json,datetime
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key=m.DATA/'forum-api.key';key.write_text('a'*32);key.chmod(0o600);m.external_forum_enable(True)
 real=time.time;now=int(real());tick=now
 def entry(i):return (str(i),f'Аукцион {i}',f'https://forum.arizona-rp.com/threads/{i}/',datetime.datetime.fromtimestamp(now-86400,datetime.timezone.utc).date().isoformat(),'Drake · Аукционная тема · Открыта')
 m.external_save('forum.3767',[entry(111)],{},now-1000)
 m.external_save('forum.3767',[entry(222),entry(333),entry(444)],{},now-900)
 with m.db() as c:
  c.execute("UPDATE forum_details SET phase='posts',pages=1,original_id='10' WHERE thread_id='222'")
  c.execute("UPDATE forum_details SET phase='post',post_id='3330',original_id='30' WHERE thread_id='333'")
  c.execute("UPDATE forum_details SET phase='post',post_id='4440',original_id='40',due=? WHERE thread_id='444'",(now+1000,))
 dates={'3330':None,'2220':str(now)}
 calls=[]
 def req(uri,key):
  route=uri.split('/api/v1/')[1];calls.append(route)
  if route.startswith('forum/post/'):
   pid=route.rsplit('/',1)[1]
   data=dict(id=int(pid),thread=dict(id=int(pid[:-1])),url='https://forum.arizona-rp.com/posts/'+pid+'/',create_date=dates[pid],text_content='Жалоба отклонена. private text not retained')
  elif route=='forum/thread/222/posts?page=1':data=['10','2220']
  elif route=='forum/thread/111':data=dict(id=111,pages_count=1,is_closed=True,thread_post_id=1,prefix='Закрыто')
  else:raise AssertionError(route)
  return 200,{},json.dumps(dict(status='success',data=data)).encode()
 m.external_forum_request=req
 try:
  m.time.time=lambda:tick
  assert m.external_forum_detail_tick(tick) and calls==['forum/post/3330']
  # Same request pacing, no burst despite more eligible work.
  assert not m.external_forum_detail_tick(tick+1) and len(calls)==1
  tick+=15;assert m.external_forum_detail_tick(tick) and calls[-1]=='forum/thread/222/posts?page=1'
  tick+=15;assert m.external_forum_detail_tick(tick) and calls[-1]=='forum/post/2220'
  tick+=15;assert m.external_forum_detail_tick(tick) and calls[-1]=='forum/thread/111'
  with m.db() as c:
   assert c.execute("SELECT thread_id,phase,reply_date FROM forum_details WHERE thread_id IN ('222','333') ORDER BY thread_id").fetchall()==[('222','done',m.forum_listing_stamp(now,{})),('333','done','')]
   assert dict(c.execute("SELECT reason,count FROM forum_error_counts WHERE stage='detail_post'"))=={'forum_date_missing':1,'forum_date_numeric_string':1}
   assert c.execute('SELECT cooldown FROM forum_budget').fetchone()[0]<=tick
   assert c.execute('SELECT count(*) FROM forum_calls').fetchone()==(4,)
   assert 'private text' not in repr(c.execute('SELECT * FROM forum_details').fetchall())
  # Direct auction outcome with a verified post ID but absent timestamp stays a candidate, no fabricated date.
  flags='Drake · Непроверенный поисковый фрагмент · Аукцион завершён · В тексте победитель: Fake_Game · Сумма: 100 $'
  m.external_save('forum.results',[('888','Аукцион','https://forum.arizona-rp.com/threads/111/post-888','',flags)],{},tick)
  def result(*a):return 200,{},json.dumps(dict(status='success',data=dict(id=888,thread=dict(id=111,is_closed=True),url='https://forum.arizona-rp.com/posts/888/',create_date=None,text_content='Аукцион завершен. Победитель: Fake_Game Ставка: 100$',html_content='<p>Аукцион завершен. Победитель: Fake_Game Ставка: 100$</p>'))).encode()
  m.external_forum_request=result;tick+=15;assert m.external_auction_tick(tick)
  with m.db() as c:
   assert c.execute("SELECT state,post_date FROM auction_checks WHERE post_id='888'").fetchone()==('agreement','')
   assert c.execute("SELECT count FROM forum_error_counts WHERE stage='auction' AND reason='forum_date_missing'").fetchone()==(1,)
   assert c.execute('SELECT cooldown FROM forum_budget').fetchone()[0]<=tick
  m.external_forum_enable(False);tick+=15;assert not m.external_forum_detail_tick(tick)
 finally:m.time.time=real
 # Lab simulation with identical requests for observed phase counts. No live throughput claim.
 def simulate(finish_first):
  jobs=[[phase,i,0] for i,phase in enumerate(['thread']*43+['posts']*18+['post']*5)]
  done=0
  for t in range(1,13):
   active=[j for j in jobs if j[0]!='done']
   job=min(active,key=lambda j:(({'post':0,'posts':1,'thread':2}[j[0]] if finish_first else 0),j[2],j[1]))
   job[0]={'thread':'posts','posts':'post','post':'done'}[job[0]];job[2]=t
   done+=job[0]=='done'
  return done
 assert simulate(False)==0 and simulate(True)==8
 print('PASS 4-call actual fixture completes 2 replies before starting old thread, shared pacing and pause, absent/decimal dates, same-post auction; lab 12 slots 0→8 completions')
