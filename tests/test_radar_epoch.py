import sqlite3,tempfile,pathlib,types,sys,time
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path.cwd()))
with tempfile.TemporaryDirectory() as d:
 path=pathlib.Path(d)/'db'
 def db():return sqlite3.connect(path)
 sys.modules['semantic']=types.SimpleNamespace(vectors=lambda *args:{})
 import radar
 with db() as c:
  c.executescript("CREATE TABLE messages(chat INTEGER,id INTEGER,ts INTEGER,text TEXT,media INTEGER); CREATE TABLE attachments(chat INTEGER,id INTEGER,kind TEXT,path TEXT); CREATE TABLE image_ocr(path TEXT,text TEXT);")
  c.execute("INSERT INTO messages VALUES(101,1,?,'новый патч, обновление, экономика, аукцион цены',1)",(int(time.time()),))
 radar.run(db)
 with db() as c:assert c.execute("SELECT count(*) FROM radar_events").fetchone()[0]==1
 def race(candidates,db):
  with db() as c:
   c.execute("DELETE FROM messages WHERE chat=101 AND id=1")
   c.execute("DELETE FROM radar_events")
   c.execute("UPDATE counters SET value=value+1 WHERE name='radar_epoch'")
  return {}
 radar.semantic.vectors=race
 radar.run(db)
 with db() as c:assert c.execute("SELECT count(*) FROM radar_events").fetchone()[0]==0
 print("PASS concurrent delete cannot republish stale radar group")
