"""Offline-only transactional spend guard for a future editorial worker.

No key, provider HTTP client, raw content or model response storage. A caller
must reserve before calling a model, must never call on a refused reservation,
and must never retry an uncertain request. Production worker is not enabled.
"""
from __future__ import annotations
import sqlite3,hashlib,json,re,datetime
from decimal import Decimal,InvalidOperation,ROUND_CEILING
from pathlib import Path
from editorial_policy import MODELS,DAY_CAP,reserve_cost,build_packet,model_fields,announcement_model_needed
DAY_CAP_MICRO=50000
LIFETIME_CAP_MICRO=200000
MODEL_STAGE={'cheap':'z-ai/glm-5.3-flash','verify':'google/gemini-3.8-flash'}
def micro(value):
 try:d=Decimal(str(value))
 except (ValueError,TypeError,InvalidOperation):raise ValueError('cost')
 if not d.is_finite() or d<0 or d>1000:raise ValueError('cost')
 return int((d*Decimal(1000000)).to_integral_value(rounding=ROUND_CEILING))
def day(now):
 if type(now) is not int or not 1<=now<=4102444800:raise ValueError('time')
 return datetime.datetime.fromtimestamp(now,datetime.timezone.utc).date().isoformat()
def canonical(packet):
 # Caller may supply only a canonical policy packet built from strict local
 # evidence. Reconstruct it rather than serializing arbitrary input fields.
 if not isinstance(packet,dict) or set(packet)!={'local_event_id','revision','payload'}:raise ValueError('packet')
 p=packet['payload']
 if not isinstance(p,dict) or not isinstance(p.get('sources'),list):raise ValueError('packet')
 items=[]
 for src in p['sources']:
  if not isinstance(src,dict) or set(src)!={'ref','type','date_precision','same_origin_group'}:raise ValueError('source')
  items.append({k:v for k,v in src.items() if k!='ref'})
 new=build_packet(local_event_id=packet['local_event_id'],revision=packet['revision'],kind=p.get('kind'),reason=p.get('gate_reason'),verification=p.get('verification'),topics=p.get('topics'),sources=items,has_video_pointer=p.get('has_video_pointer'),announcement=p.get('announcement'))
 if new!=packet:raise ValueError('packet drift')
 return hashlib.sha256(json.dumps(p,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
# Shared upper bound for every OpenRouter route in this database. Keep
# lower per-route budgets unchanged. Rolling 24 hours avoids midnight bursts;
# all unfinished/unknown/overrun charges remain committed until investigated.
GLOBAL_MODEL_ROLLING_MICRO=1000000
GLOBAL_MODEL_ROUTES=(('production','reservations','created'),('story_benchmark','story_benchmark_runs','started'),('story_shadow','story_shadow_runs','started'),('forum_benchmark','forum_benchmark_runs','started'),('forum_shadow','forum_shadow_runs','started'))
def global_model_budget_summary(c,now):
 day(now)
 available={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
 routes={};total=0;blocked=False
 for route,table,start in GLOBAL_MODEL_ROUTES:
  if table not in available:continue
  row=c.execute(f"""SELECT coalesce(sum(CASE WHEN status IN ('pending','unknown','overrun') THEN max(reserved,coalesce(charged,0)) WHEN {start}>=? OR finished>=? THEN coalesce(charged,reserved) ELSE 0 END),0),
   coalesce(sum(CASE WHEN status IN ('pending','unknown','overrun') THEN 1 ELSE 0 END),0),
   coalesce(sum(CASE WHEN status IN ('unknown','overrun') THEN 1 ELSE 0 END),0) FROM {table}""",(now-86400,now-86400)).fetchone()
  committed,uncertain,halted=row
  routes[route]=dict(committed_micro=committed,unsettled_count=uncertain,halted_count=halted)
  total+=committed;blocked=blocked or bool(uncertain)
 if 'flags' in available and c.execute("SELECT 1 FROM flags WHERE name='halt'").fetchone():blocked=True
 return dict(method='rolling_24h_plus_all_unresolved_v1',cap_micro=GLOBAL_MODEL_ROLLING_MICRO,committed_micro=total,available_micro=max(0,GLOBAL_MODEL_ROLLING_MICRO-total),blocked=blocked,routes=routes)
def global_model_reservation_allowed(c,now,reserve):
 if type(reserve) is not int or reserve<0:raise ValueError('reservation')
 state=global_model_budget_summary(c,now)
 return not state['blocked'] and reserve<=state['available_micro']

class Ledger:
 def __init__(self,path):
  self.path=str(Path(path))
  with self.connect() as c:
   c.executescript("""
   CREATE TABLE IF NOT EXISTS reservations(
    id INTEGER PRIMARY KEY,event_id TEXT NOT NULL,revision INTEGER NOT NULL,
    payload_sha TEXT NOT NULL,model TEXT NOT NULL,stage TEXT NOT NULL,
    utc_day TEXT NOT NULL,created INTEGER NOT NULL,reserved INTEGER NOT NULL,
    status TEXT NOT NULL,charged INTEGER,finished INTEGER,
    UNIQUE(event_id,revision,payload_sha,model,stage));
   CREATE TABLE IF NOT EXISTS flags(name TEXT PRIMARY KEY,value TEXT NOT NULL);
   """)
 def connect(self):
  c=sqlite3.connect(self.path,timeout=10)
  c.execute('PRAGMA journal_mode=WAL')
  c.execute('PRAGMA busy_timeout=10000')
  return c
 def reserve(self,packet,stage,now,*,cheap_suggestion=None):
  sha=canonical(packet);d=day(now)
  if stage not in MODEL_STAGE:raise ValueError('stage')
  model=MODEL_STAGE[stage]
  p=packet['payload'];args=(packet['local_event_id'],packet['revision'],sha)
  if p['required_action'] in ('discard','hold_archive','wait_refresh') or ('announcement' in p and not announcement_model_needed(p)):return None
  if stage=='verify':
   # Only escalate a validated cheap suggestion, or a deterministic conflict.
   # The second pass is an editorial recommendation, not a proof.
   from editorial_policy import validate
   if not isinstance(cheap_suggestion,dict):return None
   try:validated=validate(p,{k:cheap_suggestion[k] for k in model_fields(p)})
   except (ValueError,KeyError,TypeError):return None
   if validated['priority']!='high' and p['gate_reason']!='conflict':return None
  reserve=micro(reserve_cost(model))
  with self.connect() as c:
   c.execute('BEGIN IMMEDIATE')
   if c.execute("SELECT 1 FROM flags WHERE name='halt'").fetchone():return None
   if c.execute("SELECT 1 FROM reservations WHERE event_id=? AND revision=? AND payload_sha=? AND model=? AND stage=?",(*args,model,stage)).fetchone():return None
   if stage=='verify' and not c.execute("SELECT 1 FROM reservations WHERE event_id=? AND revision=? AND payload_sha=? AND stage='cheap' AND status='settled'",args).fetchone():return None
   # Count today's confirmed charges plus all unresolved reservations, even
   # older ones. A timeout/restart never frees estimated spend automatically.
   total=c.execute("""SELECT coalesce(sum(CASE WHEN status IN ('pending','unknown','overrun') THEN reserved
     WHEN utc_day=? OR (finished IS NOT NULL AND finished>=?) THEN coalesce(charged,reserved) ELSE 0 END),0) FROM reservations""",
     (d,int(datetime.datetime.fromisoformat(d).replace(tzinfo=datetime.timezone.utc).timestamp()))).fetchone()[0]
   lifetime=c.execute("SELECT coalesce(sum(CASE WHEN status IN ('pending','unknown','overrun') THEN max(reserved,coalesce(charged,0)) ELSE coalesce(charged,reserved) END),0) FROM reservations").fetchone()[0]
   if total+reserve>DAY_CAP_MICRO or lifetime+reserve>LIFETIME_CAP_MICRO or not global_model_reservation_allowed(c,now,reserve):return None
   cur=c.execute("INSERT INTO reservations(event_id,revision,payload_sha,model,stage,utc_day,created,reserved,status) VALUES(?,?,?,?,?,?,?,?,'pending')",(*args,model,stage,d,now,reserve))
   return dict(reservation_id=cur.lastrowid,model=model,stage=stage,payload_sha256=sha,reserved_micro=reserve)
 def settle(self,reservation_id,now,actual_cost=None):
  if type(reservation_id) is not int or reservation_id<1:raise ValueError('reservation')
  day(now);charged=micro(actual_cost) if actual_cost is not None else None
  with self.connect() as c:
   c.execute('BEGIN IMMEDIATE')
   r=c.execute('SELECT status,created,reserved FROM reservations WHERE id=?',(reservation_id,)).fetchone()
   if not r or r[0]!='pending' or now<r[1]:raise ValueError('already finished or invalid reservation')
   status='unknown' if charged is None else 'overrun' if charged>r[2] else 'settled'
   c.execute('UPDATE reservations SET status=?,charged=?,finished=? WHERE id=?',(status,charged,now,reservation_id))
   if status=='overrun':
    # Sticky stop requiring explicit operator investigation, no auto reset.
    c.execute("INSERT OR REPLACE INTO flags VALUES('halt','reservation_overrun')")
   return status
 def totals(self,now=None):
  now=int(datetime.datetime.now(datetime.timezone.utc).timestamp()) if now is None else now
  d=day(now);start=int(datetime.datetime.fromisoformat(d).replace(tzinfo=datetime.timezone.utc).timestamp())
  with self.connect() as c:
   rows=c.execute("SELECT status,count(*),sum(reserved),sum(coalesce(charged,0)) FROM reservations GROUP BY status").fetchall()
   lifetime=c.execute("SELECT coalesce(sum(CASE WHEN status IN ('pending','unknown','overrun') THEN max(reserved,coalesce(charged,0)) ELSE coalesce(charged,reserved) END),0) FROM reservations").fetchone()[0]
   today=c.execute("SELECT coalesce(sum(CASE WHEN status IN ('pending','unknown','overrun') THEN max(reserved,coalesce(charged,0)) WHEN utc_day=? OR (finished IS NOT NULL AND finished>=?) THEN coalesce(charged,reserved) ELSE 0 END),0) FROM reservations",(d,start)).fetchone()[0]
   return dict(today_committed_micro=today,today_available_micro=max(0,DAY_CAP_MICRO-today),lifetime_micro=lifetime,lifetime_cap_micro=LIFETIME_CAP_MICRO,halted=bool(c.execute("SELECT 1 FROM flags WHERE name='halt'").fetchone()),states={k:dict(count=n,reserved_micro=r,charged_micro=a) for k,n,r,a in rows},cap_micro=DAY_CAP_MICRO)

