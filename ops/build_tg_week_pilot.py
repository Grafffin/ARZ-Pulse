#!/usr/bin/env python3
"""Build the explicitly leased weekly-history candidate from the exact live base.
No application import, network, install, service restart or DB access.
Run only after operator chooses a lease; default is OFF.
"""
from pathlib import Path
import argparse, hashlib, textwrap

BASE_SHA="6f07aad6ba186d1f6fd539e99775efccd7112b1c1916866e0bb88e60accc3cd9"
MODULE=Path(__file__).with_name("tg_week_history.py")

def once(source, needle, replacement):
    if source.count(needle)!=1:
        raise ValueError("runtime integration anchor changed")
    return source.replace(needle,replacement,1)

GLOBAL = """
def _tg_week_history_module():
{module}
 return __import__('types').SimpleNamespace(begin=begin,step=step,status=status,trace=trace,MAX_BYTES=MAX_BYTES)
_tg_week_history=_tg_week_history_module()
_TG_WEEK_START={start}
_TG_WEEK_END={end}
def tg_week_pilot_path():
 return DATA/('tg-week-history-%s.db'%_TG_WEEK_START)
def tg_week_pilot_health():
 p=tg_week_pilot_path()
 now=int(time.time())
 out=dict(method='tg_week_history_v1',enabled=bool(_TG_WEEK_START),lease_active=_TG_WEEK_START<=now<_TG_WEEK_END,lease_start=_TG_WEEK_START,lease_end=_TG_WEEK_END,publication_ready=False)
 if not _TG_WEEK_START or p.is_symlink() or not p.is_file():
  return dict(out,state='not_started')
 try:
  with sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True,timeout=3) as c:
   c.execute('PRAGMA query_only=ON')
   summary=_tg_week_history.status(c)
   summary.pop('channels',None)
   return dict(out,**{{k:v for k,v in summary.items() if k not in out}},state='observed')
 except sqlite3.Error:return dict(out,state='read_error')
"""

WORKER = """
 async def tg_week_history_worker():
  # The incumbent authorized session only. No join, new session or model call.
  if not _TG_WEEK_START:return
  await asyncio.sleep(10)
  while int(time.time())<_TG_WEEK_START:
   await asyncio.sleep(min(30,max(1,_TG_WEEK_START-int(time.time()))))
  if int(time.time())>=_TG_WEEK_END:return
  path=tg_week_pilot_path()
  if path.is_symlink():return
  def eligible(handle):
   with db() as c:return editorial_tg_public_peer(c,handle)
  def week_capacity():
   if not _TG_WEEK_START<=int(time.time())<_TG_WEEK_END or not capacity() or not heavy_ok() or path.is_symlink():return False
   try:
    total=sum(x.stat().st_size for x in (path,Path(str(path)+'-wal'),Path(str(path)+'-journal'),Path(str(path)+'-shm')) if x.is_file())
    return total<_tg_week_history.MAX_BYTES-2*1024**2
   except OSError:return False
  while not week_capacity():
   if path.is_symlink() or int(time.time())>=_TG_WEEK_END:return
   await asyncio.sleep(30)
  try:
   with sqlite3.connect(path,timeout=5) as spool:
    os.chmod(path,0o600)
    spool.execute('PRAGMA max_page_count=%d'%(_tg_week_history.MAX_BYTES//spool.execute('PRAGMA page_size').fetchone()[0]))
    if spool.execute("SELECT name FROM sqlite_master WHERE name='run'").fetchone():
     sources=spool.execute('SELECT handle,peer FROM channel ORDER BY handle').fetchall()
    else:
     with db() as c:
      sources=[(h,p) for h in editorial_observed_tg_handles(c,512) if (p:=editorial_tg_public_peer(c,h)) is not None]
     sources=list({p:(h,p) for h,p in sources}.values())
    if not sources:return
    _tg_week_history.begin(spool,sources,_TG_WEEK_START)
    while _TG_WEEK_START<=int(time.time())<_TG_WEEK_END:
     if not week_capacity():
      await asyncio.sleep(30);continue
     try:
      state,n=await asyncio.wait_for(_tg_week_history.step(spool,client,eligible,wait_provider,pause_provider,week_capacity,utils.get_peer_id,errors.FloodWaitError),timeout=90)
     except asyncio.TimeoutError:
      phase=spool.execute('SELECT phase FROM progress WHERE id=1').fetchone()
      _tg_week_history.trace(spool,'timeout',('Timeout_'+phase[0]) if phase else 'Timeout')
      await asyncio.sleep(30);continue
     if state=='idle':break
     data_capacity_invalidate()
     await asyncio.sleep(3 if state not in ('capacity','floodwait','error') else 30)
  except Exception as e:
   print('TG week history:',type(e).__name__,flush=True)
"""

ROUTE = """
  if self.path=='/healthz/tg-week-history':
   if self.client_address[0]!='127.0.0.1' or self.headers.get('Host','')!='127.0.0.1:8788' or any(self.headers.get(k) for k in ('Forwarded','X-Forwarded-For','X-Forwarded-Host','X-Real-IP')):
    self.send_error(403);return
   payload=json.dumps(tg_week_pilot_health(),ensure_ascii=False).encode()
   self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(payload);return
"""

def build(raw,module,start=0,hours=0):
    if hashlib.sha256(raw).hexdigest()!=BASE_SHA:
        raise ValueError("base runtime hash mismatch")
    if start<0 or (start==0 and hours!=0) or (start>0 and not 1<=hours<=6):
        raise ValueError("invalid bounded lease")
    source=raw.decode("utf-8")
    block=GLOBAL.format(module=textwrap.indent(module.rstrip()," "),start=start,end=start+hours*3600)
    source=once(source,"class Panel(BaseHTTPRequestHandler):",block+"\nclass Panel(BaseHTTPRequestHandler):")
    source=once(source,"  if self.path=='/healthz/editorial-diagnostics':",ROUTE+"  if self.path=='/healthz/editorial-diagnostics':")
    source=once(source," model_stop=threading.Event()",WORKER+"\n model_stop=threading.Event()")
    source=once(source,"asyncio.create_task(model_review_loop())]","asyncio.create_task(model_review_loop()),asyncio.create_task(tg_week_history_worker())]")
    compile(source,"candidate_app.py","exec")
    data=source.encode("utf-8")
    if len(data)>1024*1024:raise ValueError("deploy helper size cap")
    return data

def main():
    p=argparse.ArgumentParser()
    p.add_argument("base",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--start",type=int,default=0);p.add_argument("--hours",type=int,default=0)
    a=p.parse_args()
    data=build(a.base.read_bytes(),MODULE.read_text(encoding="utf-8"),a.start,a.hours)
    with a.output.open("xb") as f:f.write(data)
    print("CANDIDATE_READY",len(data),hashlib.sha256(data).hexdigest())

if __name__=="__main__":main()
