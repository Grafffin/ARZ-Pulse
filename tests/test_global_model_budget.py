import pathlib,sys,tempfile,time,sqlite3
sys.path.insert(0,str(pathlib.Path.cwd()))
import semantic as s
now=int(time.time())
with tempfile.TemporaryDirectory() as tmp:
 path=pathlib.Path(tmp)/'ledger.sqlite';s.Ledger(path)
 for i in range(3):assert s.story_benchmark_once(path,'unused',now+i,transport=lambda model:(s.STORY_BENCH_GOLD,.0001,{}))=='scored'
 with sqlite3.connect(path) as c:
  a=s.global_model_budget_summary(c,now+3);assert a['committed_micro']==300 and a['available_micro']==999700 and not a['blocked']
  c.execute("CREATE TABLE story_shadow_runs(version TEXT,doc TEXT,token TEXT,payload_sha TEXT,model TEXT,reserved INTEGER,status TEXT,charged INTEGER,suggestions TEXT,utc_day TEXT,started INTEGER,finished INTEGER,PRIMARY KEY(version,doc,token,payload_sha))")
  c.execute("INSERT INTO story_shadow_runs VALUES('a','fixture','x','x','m',100,'settled',995000,NULL,?, ?, ?)",(s.day(now),now,now))
  a=s.global_model_budget_summary(c,now+3);assert a['committed_micro']==995300 and a['available_micro']==4700
  assert s.global_model_reservation_allowed(c,now+3,4700)
  assert not s.global_model_reservation_allowed(c,now+3,4701)
  c.execute("UPDATE story_shadow_runs SET started=?,finished=?",(now-90000,now-90000))
  assert s.global_model_budget_summary(c,now+3)['committed_micro']==300
  c.execute("UPDATE story_shadow_runs SET status='unknown',charged=NULL,reserved=2300,finished=NULL")
  a=s.global_model_budget_summary(c,now+3);assert a['committed_micro']==2600 and a['blocked']
  assert not s.global_model_reservation_allowed(c,now+3,1)
  c.execute("UPDATE story_shadow_runs SET status='overrun',charged=3000")
  assert s.global_model_budget_summary(c,now+3)['committed_micro']==3300
 # An unknown in a different route blocks actual next-call reservation (not merely summary).
 path2=pathlib.Path(tmp)/'next.sqlite';s.Ledger(path2)
 with sqlite3.connect(path2) as c:
  c.execute("INSERT INTO reservations(event_id,revision,payload_sha,model,stage,utc_day,created,reserved,status) VALUES('fixture',1,'x','m','cheap',?,?,200,'unknown')",(s.day(now),now-90000))
 assert s.story_benchmark_once(path2,'unused',now,transport=lambda model:(_ for _ in ()).throw(AssertionError('must not call')))=='budget'
print('Global budget PASS: rolling 24h, all unresolved, overrun maximum, cross-route reservation block, unchanged lower limits; $0')
