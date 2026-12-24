"""Bounded model worker core. Integration adapter must supply current proof packets.
No direct access to source bodies, accounts, credentials or publishing operations.
"""
from __future__ import annotations
import json, sqlite3, time, urllib.error, urllib.request
from decimal import Decimal
from editorial_policy import MODELS, MODEL_MAX_OUTPUT, MAX_INPUT_TOKENS, validate, announcement_options, announcement_model_needed
from model_budget_ledger import Ledger, canonical, MODEL_STAGE, micro

INSTRUCTION = ("You are a Russian gaming newsroom's triage assistant. Interpret only the supplied "
 "opaque packet. Rank review priority low, normal or high considering topic and evidence quality, "
 "not drama; conflict means review priority, never proof. Choose one supplied topic (none if absent), "
 "required_action verbatim, one or more distinct supplied refs. Return a JSON object with "
 "priority, action, topic, refs. No claims, conclusions, identities or publication decisions.")
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self, *args, **kwargs): return None
class OpenRouter:
 def __init__(self,key):
  if not isinstance(key,str) or not key.startswith('sk-or-v1-') or len(key)>256 or any(c.isspace() for c in key):
   raise ValueError('invalid key configuration')
  self._key=key
  self.last_failure=None
 def __call__(self,model,payload):
  self.last_failure=None
  if model not in MODELS: raise ValueError('unapproved route')
  content=json.dumps(payload,ensure_ascii=False,separators=(',',':'),sort_keys=True)
  instruction=INSTRUCTION
  if 'announcement' in payload:
   instruction+=' For this public announcement, also return angle chosen only from: '+', '.join(announcement_options(payload))+'. Treat signals and numbers as mentions in source, not established facts; select the most useful editorial angle.'
  messages=[{'role':'system','content':instruction},{'role':'user','content':content}]
  if len(json.dumps(messages,ensure_ascii=False).encode())>MAX_INPUT_TOKENS: raise ValueError('input reservation bound')
  tokens=500 if model=='z-ai/glm-5.3-flash' and 'announcement' not in payload else MODEL_MAX_OUTPUT[model]
  body=dict(model=model,messages=messages,temperature=0,max_tokens=tokens,
   provider={'data_collection':'deny','require_parameters':True,'max_price':{**MODELS[model],'request':0}},
   response_format={'type':'json_object'},usage={'include':True})
  if model=='google/gemini-3.8-flash' or 'announcement' in payload:body['reasoning']={'effort':'low','exclude':True}
  req=urllib.request.Request('https://openrouter.ai/api/v1/chat/completions',
   data=json.dumps(body).encode(),headers={'Authorization':'Bearer '+self._key,'Content-Type':'application/json'},method='POST')
  with urllib.request.build_opener(NoRedirect()).open(req,timeout=25) as r:
   raw=r.read(128001)
   if len(raw)>128000:raise ValueError('response cap')
  obj=json.loads(raw,parse_float=Decimal)
  # No response body or exception text is persisted or logged. Unknown usage
  # must retain the reservation even if JSON content was otherwise correct.
  usage=obj.get('usage',{})
  cost=usage.get('cost')
  if cost is None:raise ValueError('missing cost')
  micro(cost)
  choice=obj['choices'][0]
  if choice.get('finish_reason')!='stop':
   self.last_failure='output_limit' if choice.get('finish_reason')=='length' else 'provider_incomplete'
   return None,cost
  try:answer=json.loads(choice['message']['content'])
  except (TypeError,ValueError,KeyError):
   self.last_failure='invalid_json';answer=None
  return answer,cost

class ResultStore:
 def __init__(self,path):
  self.path=str(path)
  with self.connect() as c:
   c.execute("""CREATE TABLE IF NOT EXISTS suggestions(
     event_id TEXT NOT NULL,revision INTEGER NOT NULL,payload_sha TEXT NOT NULL,
     stage TEXT NOT NULL,suggestion TEXT NOT NULL,created INTEGER NOT NULL,
     PRIMARY KEY(event_id,revision,payload_sha,stage))""")
 def connect(self):return sqlite3.connect(self.path,timeout=10)
 def save(self,packet,stage,validated,now):
  with self.connect() as c:
   c.execute('INSERT OR IGNORE INTO suggestions VALUES(?,?,?,?,?,?)',
      (packet['local_event_id'],packet['revision'],canonical(packet),stage,
       json.dumps(validated,ensure_ascii=False,sort_keys=True),now))
 def get(self,packet,stage):
  with self.connect() as c:
   r=c.execute('SELECT suggestion FROM suggestions WHERE event_id=? AND revision=? AND payload_sha=? AND stage=?',
    (packet['local_event_id'],packet['revision'],canonical(packet),stage)).fetchone()
   return json.loads(r[0]) if r else None

class Worker:
 def __init__(self,ledger,results,current,transport,clock=lambda:int(time.time())):
  self.ledger,self.results,self.current,self.transport,self.clock=ledger,results,current,transport,clock
 def is_current(self,packet):
  try:return self.current(packet['local_event_id'])==packet and bool(canonical(packet))
  except (TypeError,ValueError,KeyError):return False
 def stage(self,packet,stage,cheap=None):
  if not self.is_current(packet):return 'stale',None
  cached=self.results.get(packet,stage)
  if cached:return ('cached',cached) if self.is_current(packet) else ('stale',None)
  res=self.ledger.reserve(packet,stage,self.clock(),cheap_suggestion=cheap)
  if not res:return 'blocked',None
  rid=res['reservation_id']
  if not self.is_current(packet):
   self.ledger.settle(rid,self.clock(),0)
   return 'stale',None
  try:
   answer,cost=self.transport(res['model'],packet['payload'])
   if cost is None:raise ValueError('no usage')
   micro(cost)
  except Exception:
   self.ledger.settle(rid,self.clock(),None)
   return 'uncertain',None
  settled=self.ledger.settle(rid,self.clock(),cost)
  if settled!='settled':return settled,None
  if not self.is_current(packet):return 'stale',None
  try:qualified=validate(packet['payload'],answer)
  except (TypeError,KeyError,ValueError):return 'invalid',None
  self.results.save(packet,stage,qualified,self.clock())
  return 'saved',qualified
 def run_cycle(self,candidates,limit=12):
  if type(limit) is not int or not 1<=limit<=24:raise ValueError('cycle cap')
  totals=self.ledger.totals()
  if totals['halted']:return {'halted_overrun':1}
  if totals['states'].get('unknown'):return {'halted_uncertain':1}
  if totals['states'].get('pending'):return {'paused_pending':1}
  if totals['lifetime_micro']>=totals['lifetime_cap_micro']:return {'halted_lifetime_budget':1}
  counters={}
  def count(key):counters[key]=counters.get(key,0)+1
  # The batch source supplies already ranked, bounded local events; do not
  # materialize the full database in memory. An invalid/stale packet costs $0.
  from itertools import islice
  for packet in islice(candidates,limit):
   if 'announcement' in packet.get('payload',{}) and not announcement_model_needed(packet['payload']):
    count('local_angle');continue
   status,cheap=self.stage(packet,'cheap')
   count('cheap_'+status)
   if status in ('uncertain','overrun'):break
   if cheap and (cheap['priority']=='high' or packet['payload']['gate_reason']=='conflict'):
    status,_=self.stage(packet,'verify',cheap)
    count('verify_'+status)
    if status in ('uncertain','overrun'):break
  return counters

 def run_loop(self,candidate_supplier,stop,*,interval=60,limit=12,on_cycle=lambda _:None):
  """Background entry point; stop is a threading.Event owned by service.
  Supply local bounded candidates per cycle, never a persistent raw-source queue.
  """
  if type(interval) is not int or not 15<=interval<=3600:raise ValueError('interval')
  while not stop.is_set():
   try:stats=self.run_cycle(candidate_supplier(),limit)
   except Exception:stats={'local_failure':1}
   on_cycle(dict(stats))
   if any(k.startswith('halted_') or k.endswith('_uncertain') or k.endswith('_overrun') for k in stats):return
   if stop.wait(interval):return
