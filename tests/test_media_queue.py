"""Offline tests for real app.py media queue. No top-level app import/network."""
import ast, asyncio, sqlite3, pathlib, tempfile, types, time, datetime, hashlib, secrets, os, io, gzip, json
from PIL import Image, ImageOps
class FloodWaitError(Exception):
 def __init__(self,seconds):self.seconds=seconds
class ChannelPrivateError(Exception):pass
class Clock:
 def __init__(self):self.now=1000000
 def time(self):return self.now
 def time_ns(self):return self.now*1000000000
class Fixture:
 def __init__(self):
  self.tmp=tempfile.TemporaryDirectory(); self.root=pathlib.Path(self.tmp.name);self.MEDIA=self.root/'media';self.MEDIA.mkdir()
  self.clock=Clock();self.capacity=True;self.heavy=True;self.messages={};self.downloads=[];self.fetches=[];self.pauses=[];self.mode='ok';self.on_download=None
  pic=io.BytesIO();Image.new('RGB',(8,8),'red').save(pic,'PNG');self.png=pic.getvalue()
  with self.db() as c:
   c.executescript("""CREATE TABLE sources(peer INTEGER PRIMARY KEY); INSERT INTO sources VALUES(101); INSERT INTO sources VALUES(102);
   CREATE TABLE messages(chat INTEGER,id INTEGER,ts INTEGER,text TEXT,media INTEGER,PRIMARY KEY(chat,id));
   CREATE TABLE attachments(chat INTEGER,id INTEGER,kind TEXT,path TEXT,PRIMARY KEY(chat,id));
   CREATE TABLE seen(chat INTEGER,id INTEGER,PRIMARY KEY(chat,id)); CREATE TABLE counters(name TEXT PRIMARY KEY,value INTEGER);""")
  tree=ast.parse(pathlib.Path('app.py').read_text())
  main=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='main')
  schema=next(n for n in tree.body if isinstance(n,ast.With) and 'CREATE TABLE IF NOT EXISTS media_jobs' in ast.unparse(n))
  names={'store','media_active','media_retry','media_finish','media_tick'}
  parts=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in {'media_kind','media_identity','invalidate_message','lifecycle_deleted','media_generation','encode_image','archive'}]
  parts += [n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='TG_HOT_RETENTION_DAYS' for t in n.targets)]
  parts += [n for n in main.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in names]
  self.env=dict(globals(),db=self.db,time=self.clock,MEDIA=self.MEDIA,DATA=self.root,client=self,capacity=lambda:self.capacity,heavy_ok=lambda:self.heavy,
      wait_provider=self.wait,pause_provider=self.pauses.append,errors=types.SimpleNamespace(FloodWaitError=FloodWaitError))
  self.schema=compile(ast.Module(body=[schema],type_ignores=[]),'app.py','exec')
  exec(self.schema,self.env)
  exec(compile(ast.Module(body=parts,type_ignores=[]),'app.py','exec'),self.env)
 def db(self):return sqlite3.connect(self.root/'db.sqlite')
 def sql(self,sql,args=()):
  with self.db() as c:return c.execute(sql,args).fetchall()
 def migration(self):exec(self.schema,self.env)
 def msg(self,peer,mid,kind='photo',size=100,text='synthetic'):
  m=types.SimpleNamespace(id=mid,raw_text=text,date=datetime.datetime.fromtimestamp(self.clock.time(),datetime.timezone.utc),
   sticker=kind=='ignored',gif=False,photo=kind=='photo',document=None,video=kind=='video',media=kind!='none',file=types.SimpleNamespace(size=size))
  self.messages[(peer,mid)]=m;return m
 async def wait(self):pass
 async def get_messages(self,peer,ids):
  self.fetches.append((peer,ids))
  if self.mode=='flood':raise FloodWaitError(20)
  if self.mode=='network':raise TimeoutError()
  if self.mode=='denied':raise ChannelPrivateError()
  return self.messages.get((peer,ids))
 async def download_media(self,m,file):
  self.downloads.append(m.id)
  if self.on_download:self.on_download()
  if self.mode=='empty':return b''
  return self.png
 def store(self,peer,m,edited=False):return asyncio.run(self.env['store'](peer,m,edited))
 def tick(self):return asyncio.run(self.env['media_tick']())
 def state(self,peer,mid):return self.sql('SELECT status,attempts,next_due,last_error FROM media_jobs WHERE chat=? AND id=?',(peer,mid))[0]
 def reset_due(self):self.clock.now+=1000
def run():
 f=Fixture()
 m=f.msg(101,1);assert f.store(101,m) and f.store(101,m)
 assert f.state(101,1)[:2]==('pending',0) and not f.downloads and not f.fetches
 assert f.tick() and f.state(101,1)[0]=='done' and f.downloads==[1]
 a=f.sql('SELECT path FROM attachments WHERE chat=101 AND id=1')[0][0]
 assert (f.MEDIA/a).exists() and not f.tick()
 print('PASS text store nonblocking, one durable media job, duplicate event idempotent, real WebP')
 f.store(102,f.msg(102,2));f.tick();b=f.sql('SELECT path FROM attachments WHERE chat=102 AND id=2')[0][0]
 assert a==b and len(list(f.MEDIA.glob('*.webp')))==1
 print('PASS content-addressed dedup across channels')
 f=Fixture();m=f.msg(101,3);f.sql('INSERT INTO messages VALUES(101,3,1,"legacy",1)');f.sql('INSERT INTO seen VALUES(101,3)');f.sql('INSERT INTO attachments VALUES(101,3,"photo",NULL)')
 f.migration();f.migration();assert f.state(101,3)[0]=='pending';assert f.tick()
 assert f.sql('SELECT path FROM attachments WHERE chat=101 AND id=3')[0][0]
 print('PASS legacy NULL photo migration and replacement')
 f=Fixture();f.store(101,f.msg(101,4));f.mode='empty';assert f.tick();assert f.state(101,4)[:3]==('retry',1,f.clock.now+30)
 assert not f.tick();f.mode='ok';f.clock.now+=30;assert f.tick() and f.state(101,4)[0]=='done'
 print('PASS temporary download failure recovers after 30s, no false completion')
 f=Fixture();f.store(101,f.msg(101,5));f.mode='network'
 for i in range(5):
  assert f.tick();assert f.state(101,5)[1]==i+1;f.reset_due()
 assert f.state(101,5)[0]=='failed' and not f.tick()
 print('PASS bounded retries, 5 attempts terminal')
 f=Fixture();f.store(101,f.msg(101,6));f.mode='flood';assert f.tick();assert f.state(101,6)[:3]==('retry',0,f.clock.now+25) and f.pauses==[25]
 assert not f.tick()
 print('PASS FloodWait does not consume attempts and signals shared cooldown')
 f=Fixture();f.store(101,f.msg(101,7));f.capacity=False;assert not f.tick() and f.state(101,7)[:2]==('pending',0) and not f.fetches
 f.capacity=True;f.on_download=lambda:setattr(f,'capacity',False);assert f.tick();assert f.state(101,7)[:2]==('retry',0) and not list(f.MEDIA.iterdir())
 print('PASS capacity before and during download; no write or retry penalty')
 f=Fixture();f.store(101,f.msg(101,77));f.on_download=lambda:setattr(f,'heavy',False)
 assert f.tick() and f.state(101,77)[:2]==('retry',0) and f.state(101,77)[3]=='memory_pressure' and not list(f.MEDIA.iterdir())
 f.heavy=True;f.on_download=None;f.clock.now+=30;assert f.tick() and f.state(101,77)[0]=='done'
 print('PASS memory pause before image decode retains retry budget and resumes')
 f=Fixture();f.store(101,f.msg(101,8,size=13*1024**2));assert f.tick() and f.state(101,8)[0]=='too_large' and not f.downloads
 f.store(101,f.msg(101,9,size=None));assert f.tick() and f.state(101,9)[0]=='size_unknown' and not f.downloads
 f.store(101,f.msg(101,10,kind='video'));assert not f.tick() and f.sql('SELECT kind FROM attachments WHERE id=10')==[('video',)]
 f.store(101,f.msg(101,11,kind='ignored',text=''));assert not f.sql('SELECT * FROM messages WHERE id=11')
 print('PASS file ceiling, unknown size, no video/sticker download')
 f=Fixture();f.store(101,f.msg(101,12));f.on_download=lambda:f.sql('DELETE FROM sources WHERE peer=101')
 assert f.tick() and f.state(101,12)[0]=='cancelled' and not list(f.MEDIA.iterdir()) and not f.sql('SELECT * FROM attachments')
 print('PASS removal during in-flight download prevents file and attachment write')
 f=Fixture();f.store(101,f.msg(101,13));f.messages.clear();assert f.tick() and f.state(101,13)[0]=='unavailable' and not f.downloads
 f.store(101,f.msg(101,14));f.sql('DELETE FROM messages WHERE id=14');assert f.store(101,f.messages[(101,14)]) and not f.tick()
 print('PASS missing remote ID not marked done; archived ID does not resurrect')
 f=Fixture();f.store(101,f.msg(101,15));f.mode='empty';assert f.tick()
 f.clock.now+=30;f.mode='ok';f.store(102,f.msg(102,16));assert f.tick() and f.state(101,15)[0]=='done'
 assert f.tick() and f.state(102,16)[0]=='done'
 print('PASS due retry not starved by fresh pending job')
 f=Fixture();f.store(101,f.msg(101,17));f.mode='denied';assert f.tick() and f.state(101,17)[0]=='access_denied' and f.state(101,17)[1]==0
 f.reset_due();assert not f.tick()
 print('PASS access denial terminal without repeated requests')
 f=Fixture();f.store(101,f.msg(101,18));f.clock.now+=4*86400
 f.env['archive']();assert not f.sql('SELECT * FROM messages WHERE id=18') and not f.sql('SELECT * FROM media_jobs WHERE id=18') and f.sql('SELECT * FROM seen WHERE id=18')
 assert len(list(f.root.glob('archive-*.jsonl.gz')))==1
 print('PASS archival removes old pending job, retains seen and archive')
def lifecycle():
 f=Fixture();m=f.msg(101,1,text='original');m.photo=types.SimpleNamespace(id=1);assert f.store(101,m);f.tick()
 saved=f.sql('SELECT path FROM attachments WHERE chat=101 AND id=1')[0][0]
 f.sql('CREATE TABLE radar(chat INTEGER,id INTEGER,PRIMARY KEY(chat,id))')
 f.sql('CREATE TABLE embeddings(chat INTEGER,id INTEGER,PRIMARY KEY(chat,id))')
 f.sql('CREATE TABLE radar_events(key TEXT PRIMARY KEY,members TEXT)')
 f.sql("INSERT INTO radar VALUES(101,1)");f.sql("INSERT INTO embeddings VALUES(101,1)")
 f.sql("INSERT INTO radar_events VALUES('a','[[101,1]]')");f.sql("INSERT INTO radar_events VALUES('b','[[102,1]]')")
 m.raw_text='edited';m.edit_date=datetime.datetime.fromtimestamp(f.clock.now+1,datetime.timezone.utc)
 assert f.store(101,m,True);assert f.sql('SELECT text FROM messages')==[('edited',)]
 assert f.sql('SELECT revision,media_gen FROM message_lifecycle')==[(2,0)]
 assert f.sql('SELECT path FROM attachments')==[(saved,)] and f.state(101,1)[0]=='done'
 assert not f.sql('SELECT * FROM radar') and not f.sql('SELECT * FROM embeddings') and f.sql('SELECT key FROM radar_events')==[('b',)]
 assert f.store(101,m,True) and f.sql('SELECT revision FROM message_lifecycle')==[(2,)]
 stale=f.msg(101,1,text='stale');stale.edit_date=datetime.datetime.fromtimestamp(f.clock.now,datetime.timezone.utc)
 assert f.store(101,stale,True) and f.sql('SELECT text FROM messages')==[('edited',)]
 m.photo=types.SimpleNamespace(id=2);m.edit_date=datetime.datetime.fromtimestamp(f.clock.now+3,datetime.timezone.utc)
 assert f.store(101,m,True) and f.state(101,1)[0]=='pending' and not f.sql('SELECT * FROM attachments')
 # While old fetch is in progress, change the image again; old generation cannot promote.
 def during():
  m.photo=types.SimpleNamespace(id=3);m.edit_date=datetime.datetime.fromtimestamp(f.clock.now+4,datetime.timezone.utc)
  # A separate event callback updates the same SQLite database before promotion.
  import threading
  t=threading.Thread(target=lambda:f.store(101,m,True));t.start();t.join()
 f.messages[(101,1)]=m;f.on_download=during
 assert f.tick() and f.state(101,1)[0]=='pending' and not f.sql('SELECT * FROM attachments')
 f.on_download=None;f.tick();assert f.state(101,1)[0]=='done'
 delete=f.env['lifecycle_deleted']
 assert delete(None,[1])==0 and delete(999,[1])==0
 assert delete(101,[1,1])==1 and delete(101,[1])==0
 assert not f.sql('SELECT * FROM messages') and not f.sql('SELECT * FROM attachments') and not f.sql('SELECT * FROM media_jobs')
 assert f.store(101,m) and not f.sql('SELECT * FROM messages')
 assert delete(101,[99])==1
 assert f.store(101,f.msg(101,99)) and not f.sql('SELECT * FROM messages')
 print('PASS edit dedup, stale edit, caption preserves image, generation rejects stale download, delete tombstone, unknown peer ignored, no resurrection')
if __name__=='__main__':run();lifecycle()
