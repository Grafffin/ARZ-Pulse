"""Offline refresh tests. Run from repo root; app is never imported or started."""
import ast, asyncio, sqlite3, pathlib, tempfile, types, time
from datetime import datetime, timezone
class StopPass(BaseException):pass
class FloodWaitError(Exception):
 def __init__(self,seconds):self.seconds=seconds
class Scenario:
 def __init__(self,source,fixture,fail=None,fetch_error=None):
  self.tmp=tempfile.TemporaryDirectory();self.file=pathlib.Path(self.tmp.name)/'db'
  self.messages={k:list(v) for k,v in fixture.items()};self.fail=fail;self.fetch_error=fetch_error;self.stored=[];self.calls=[];self.sleeps=[]
  self.now=int(time.time());self.latest={k:max(v,default=0) for k,v in self.messages.items()}
  with self.db() as c:
   c.executescript("""CREATE TABLE sources(name TEXT PRIMARY KEY,peer INTEGER,history INTEGER,cursor INTEGER,checked INTEGER,success INTEGER,interval INTEGER,next_due INTEGER,status TEXT);
    CREATE TABLE channel_info(peer INTEGER PRIMARY KEY,title TEXT,username TEXT,public_broadcast INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE official_tg_identity(handle TEXT PRIMARY KEY,peer INTEGER,proof TEXT NOT NULL,observed INTEGER NOT NULL);
    CREATE TABLE messages(chat INTEGER,id INTEGER,ts INTEGER,media INTEGER);
    CREATE TABLE attachments(chat INTEGER,id INTEGER,kind TEXT,path TEXT,PRIMARY KEY(chat,id));""")
   c.executemany("INSERT INTO sources VALUES(?, ?,0,0,0,123,300,0,'initial')",[(str(k),k) for k in fixture])
  tree=ast.parse(pathlib.Path(source).read_text())
  main=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='main')
  refresh=next(n for n in main.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='refresh')
  async def no_recheck(*args):pass
  env=dict(db=self.db,client=self,active=set(),capacity=lambda:True,store=self.store,official_model_recheck=no_recheck,
   utils=types.SimpleNamespace(get_peer_id=lambda x:x.peer),
   errors=types.SimpleNamespace(FloodWaitError=FloodWaitError),asyncio=types.SimpleNamespace(sleep=self.sleep),time=time,wait_provider=self.wait_provider,pause_provider=lambda s:None)
  extra=[n for n in tree.body if (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='EDITORIAL_OFFICIAL_TG_HANDLE' for t in n.targets)) or (isinstance(n,ast.FunctionDef) and n.name in ('official_tg_entity_proof','official_tg_observe','official_tg_observation_failed'))]
  exec(compile(ast.Module(body=extra+[refresh],type_ignores=[]),source,'exec'),env)
  self.refresh=env['refresh']
 def db(self):
  return sqlite3.connect(self.file)
 async def get_entity(self,key):
  if key=='arizona_rpcom':
   self.calls.append(key)
   return self.official_entity
  key=int(key);self.calls.append(key)
  if self.fetch_error==key:raise FloodWaitError(7)
  return types.SimpleNamespace(peer=key,title=str(key),username='channel'+str(key))
 async def get_messages(self,entity,limit=None,ids=None):
  if ids:return []
  return [types.SimpleNamespace(id=self.latest[entity.peer])] if self.latest[entity.peer] else []
 async def iter_messages(self,entity,min_id=0,max_id=None,reverse=False,limit=200):
  ids=[x for x in self.messages[entity.peer] if x>min_id and (max_id is None or x<max_id)]
  for mid in sorted(ids,reverse=not reverse)[:limit]:yield types.SimpleNamespace(id=mid)
 async def store(self,peer,m):
  if self.fail==(peer,m.id):return False
  self.stored.append((peer,m.id));return True
 async def wait_provider(self):pass
 async def sleep(self,s):
  self.sleeps.append(s)
  if s==15:raise StopPass()
 def run(self):
  try:asyncio.run(self.refresh())
  except StopPass:pass
 def state(self,peer):
  with self.db() as c:return c.execute('SELECT cursor,checked,success,next_due,status,history FROM sources WHERE peer=?',(peer,)).fetchone()
 def sql(self,s,p=()):
  with self.db() as c:return c.execute(s,p).fetchall()
def check(source='app.py'):
 s=Scenario(source,{1:list(range(1,251)),2:[1,2],3:[]})
 # source 3 isn't due; should not be polled.
 s.sql('UPDATE sources SET checked=? WHERE peer=3',(s.now,))
 s.run()
 assert s.state(1)[0]==200 and s.state(1)[2]==123 and s.state(1)[3]>s.now
 assert s.state(2)[0]==2 and s.state(2)[2]>=s.now
 assert 3 not in s.calls
 # immediate re-poll must not run; force retry due, finish backlog.
 s.run();assert len(s.stored)==202
 s.sql('UPDATE sources SET next_due=? WHERE peer=1',(s.now-1,));s.run()
 assert s.state(1)[0]==250 and s.state(1)[2]>=s.now and s.state(1)[3]==0
 assert len(s.stored)==252 and len(set(s.stored))==252
 print('PASS 250 entries, continuation, no duplicate, due interval, fairness')
 s=Scenario(source,{1:list(range(1,201)),2:list(range(1,202))});s.run()
 assert s.state(1)[0]==200 and s.state(1)[2]>=s.now and s.state(1)[3]==0
 assert s.state(2)[0]==200 and s.state(2)[2]==123 and s.state(2)[3]>s.now
 print('PASS exact 200 versus 201 messages')
 s=Scenario(source,{1:[1,2,3],2:[1]},fail=(1,2));s.run()
 assert s.state(1)[0]==1 and s.state(1)[2]==123 and s.state(1)[3]>s.now
 assert s.state(2)[0]==1
 print('PASS capacity/store failure preserves cursor and last_success, next source continues')
 s=Scenario(source,{1:list(range(1,4)),2:[1]},fail=(1,2))
 s.sql('UPDATE sources SET cursor=NULL,history=3 WHERE peer=1');s.run()
 assert s.state(1)[0] is None and s.state(1)[2]==123 and s.state(1)[5]==3
 assert s.state(2)[0]==1
 print('PASS initial backfill does not advance cursor on interruption')
 s=Scenario(source,{1:[1],2:[1]},fetch_error=1);s.run()
 assert s.state(1)[2]==123 and 'FloodWait' in s.state(1)[4] and 12 in s.sleeps
 assert s.state(2)[0]==1
 print('PASS floodwait duration preserved, other poll resumes afterward')
 s=Scenario(source,{i:[] for i in range(1,140)});s.run()
 assert len(s.calls)==139 and sum(s.sleeps)==293
 print('PASS 139 due sources: 293 seconds mandatory sleeps, all discovered')
 p=-1001234567890;s=Scenario(source,{p:[1,2],2:[1]})
 s.sql("UPDATE sources SET name='arizona_rpcom' WHERE peer=?",(p,))
 s.official_entity=types.SimpleNamespace(peer=p,title='fixture',username=None,broadcast=True,usernames=[types.SimpleNamespace(username='arizona_rpcom',active=True)])
 s.run();assert s.state(p)[0]==2 and s.state(p)[4]=='Опрос OK'
 assert s.sql("SELECT proof FROM official_tg_identity")==[('active_alias',)]
 s.run();assert s.calls.count('arizona_rpcom')==1
 s.sql('UPDATE sources SET checked=0 WHERE peer=?',(p,));s.official_entity.usernames[0].active=False
 s.run();assert s.calls.count('arizona_rpcom')==2 and s.state(p)[0]==2
 assert s.sql("SELECT proof FROM official_tg_identity")==[('unmatched',)]
 s.sql('UPDATE sources SET checked=0 WHERE peer=?',(p,));s.official_entity.usernames[0].active=True;s.official_entity.peer=-1001234567891
 s.run();assert s.state(p)[0]==2 and s.sql("SELECT proof FROM official_tg_identity")==[('peer_changed',)]
 print('PASS official alias is resolved at scheduled poll, inactive alias and changed peer fail closed; cursor unchanged')
with sqlite3.connect(':memory:') as c:
 old=c.execute("SELECT cast(strftime('%s','now') as integer)+300<=strftime('%s','now')").fetchone()[0]
 new=c.execute("SELECT cast(strftime('%s','now') as integer)+300<=cast(strftime('%s','now') as integer)").fetchone()[0]
 assert old==1 and new==0
 print('SQLite due bug reproduced:',old,'corrected:',new)
if __name__=='__main__':check()
