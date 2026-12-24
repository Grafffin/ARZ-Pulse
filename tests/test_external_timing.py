import importlib.util,sys,types,tempfile,pathlib,shutil,time,unittest.mock as mock,urllib.error,threading,urllib.request,json
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);shutil.copy2('app.py',d/'app.py');(d/'telegram-sources.json').write_text('{"sources":[]}')
 sys.modules['telethon']=types.SimpleNamespace(TelegramClient=None,events=None,errors=None)
 sys.modules['radar']=types.SimpleNamespace();sys.modules['semantic']=types.SimpleNamespace(status='fixture')
 sys.modules['ocr']=types.SimpleNamespace(init=lambda db:None,status='fixture')
 spec=importlib.util.spec_from_file_location('fixture_app',d/'app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.capacity=lambda:True
 key='a'*32;now=int(time.time())
 class Response:
  status=200;headers={}
  def __init__(self,data):self.data=data
  def __enter__(self):return self
  def __exit__(self,*args):return None
  def read(self,n):return self.data[:n]
 url=m.EXT_FORUM_BASE+'forum/thread/123456789/category'
 class Opener:
  def open(self,*a,**kw):
   if isinstance(data,Exception):raise data
   return Response(data)
 for endpoint,body,expected in [(url,b'PRIVATE-FIXTURE-ONLY','http_200'),(m.EXT_FORUM_BASE+'forum/thread/123456789/posts?page=1',urllib.error.HTTPError(url,429,'PRIVATE-ERROR',{},None),'http_429'),(m.EXT_FORUM_BASE+'forum/thread/123456789',TimeoutError('PRIVATE-ERROR'),'timeout'),(m.EXT_FORUM_BASE+'forum/post/123456789',b'x'*(m.EXT_LIMIT+1),'response_limit')]:
  data=body
  with mock.patch.object(m.urllib.request,'build_opener',return_value=Opener()):
   try:m.external_forum_request(endpoint,key)
   except (ValueError,TimeoutError):pass
  with m.db() as c:assert c.execute("SELECT outcome FROM forum_request_metrics ORDER BY seq DESC LIMIT 1").fetchone()==(expected,)
 with m.db() as c:
  assert dict(c.execute('SELECT stage,count(*) FROM forum_request_metrics GROUP BY stage'))==dict(category=1,posts=1,thread=1,post=1)
  allrows=repr(c.execute("SELECT * FROM forum_request_metrics").fetchall())
  assert 'PRIVATE' not in allrows and '123456789' not in allrows and key not in allrows
 # Invalid endpoint/key does not generate observation.
 try:m.external_forum_request('https://example.com',key);assert False
 except ValueError:pass
 with m.db() as c:assert c.execute("SELECT count(*) FROM forum_request_metrics").fetchone()[0]==4
 assert m.external_worker_sleep_seconds(30,8,True)==22
 assert m.external_worker_sleep_seconds(30,28,True)==5
 assert m.external_worker_sleep_seconds(15,9,True)==6
 assert m.external_worker_sleep_seconds(15,18,True)==5
 assert m.external_worker_sleep_seconds(30,8,False)==30
 assert m.external_worker_sleep_seconds(30,float('nan'),True)==30
 # Simulated elapsed cycles: no shorter than original targets, slow cycle gets recovery.
 for cadence in (15,30):
  for elapsed in (0,0.3,1,6,12,25,60):
   sleep=m.external_worker_sleep_seconds(cadence,elapsed,True)
   assert elapsed+sleep>=cadence and sleep>=5
 # Still never circumvent provider's shared reservation.
 assert m.external_forum_reserve(now)[0]=='fetch'
 assert m.external_forum_reserve(now+14)==('wait',now+15)
 assert m.external_forum_reserve(now+15)[0]=='fetch'
 # When the normal scheduler knows the shared forum window is closed, leave
 # that due source intact and serve a due YouTube source instead.
 forum='forum.3767';yt='youtube.'+next(iter(m.EXT_YT_CHANNELS));picked=[]
 with m.db() as c:
  c.execute("UPDATE external_sources SET next_due=?",(now+86400,))
  c.execute("UPDATE external_sources SET next_due=?,enabled=1 WHERE id=?",(now-20,forum))
  c.execute("UPDATE external_sources SET next_due=?,enabled=1 WHERE id=?",(now-10,yt))
 m.external_forum_tick=lambda sid,url,t:picked.append(sid) or True
 m.external_yt_tick=lambda sid,t:picked.append(sid) or True
 real_time=m.time.time;m.time.time=lambda:now+20
 assert m.external_tick(False) and picked==[yt]
 with m.db() as c:assert c.execute("SELECT next_due FROM external_sources WHERE id=?",(forum,)).fetchone()==(now-20,)
 m.time.time=lambda:now+30
 assert m.external_tick(False) and picked==[yt,forum]
 m.time.time=real_time

 m.worker_metric('detail_primary',3.2,26.8,30,now)
 m.worker_metric('external',8.4,21.6,30,now)
 m.worker_metric('idle',0.1,29.9,30,now)
 with m.db() as c:
  summary=m.external_timing_summary(c,now+15)
  assert summary['forum_http_observed']==4 and summary['forum_reserved']==2 and summary['slots']==3
  assert summary['slot_actions']==dict(detail_primary=1,external=1,idle=1)
  assert summary['work_p50_ms']==3200 and summary['work_p95_ms']==8400 and summary['planned_cycle_p50_ms']==30000
  assert summary['forum_stages']['category']['http_200']==1 and summary['forum_outcomes']['http_429']==1
 # Prune telemetry only, leave normal source data untouched.
 with m.db() as c:
  c.execute("INSERT INTO external_worker_metrics VALUES(NULL,?,'idle',0,30000,30000)",(now-90000,))
  c.execute("INSERT INTO forum_request_metrics VALUES(NULL,?,'listing','http_200',1)",(now-90000,))
 m.worker_metric('external',1,29,30,now)
 m.forum_request_metric('listing','http_200',1)
 with m.db() as c:
  assert c.execute("SELECT count(*) FROM external_worker_metrics WHERE ts<?",(now-86400,)).fetchone()[0]==0
  assert c.execute("SELECT count(*) FROM forum_request_metrics WHERE ts<?",(now-86400,)).fetchone()[0]==0
 server=m.ThreadingHTTPServer(('127.0.0.1',0),m.Panel);th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
 try:
  with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:'+str(server.server_port)+'/healthz',headers={'Host':'127.0.0.1:8788'})) as resp:j=json.loads(resp.read())
  assert 'external_timing' in j and 'PRIVATE' not in json.dumps(j['external_timing']) and '123456789' not in json.dumps(j['external_timing'])
 finally:server.shutdown();server.server_close();th.join()
 print('PASS transport timing, safe aggregate, deadline-based cycle, provider pacing, retention and localhost health')
