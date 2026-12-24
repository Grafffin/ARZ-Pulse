"""Opt-in paid test of official announcement angle; fabricated facts only."""
import tempfile,pathlib,getpass
from editorial_policy import build_packet
from editorial_worker import OpenRouter,Worker,ResultStore
from model_budget_ledger import Ledger
key=getpass.getpass('OpenRouter test key: ')
p=build_packet(local_event_id='official_tg:1001234567890:999',revision=1,kind='official_update',
 reason='conflict',verification='conflict',topics=['экономика','события'],sources=[dict(type='official_telegram',date_precision='exact',same_origin_group=1)],
 announcement=dict(signals=['discount_mentioned','event_mentioned','offer_mentioned'],metrics=[dict(metric='discount_percent',value=25,qualifier='up_to_mentioned')]))
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);l=Ledger(d/'db');r=ResultStore(d/'db');tr=OpenRouter(key);w=Worker(l,r,lambda _:p,tr)
 print('cycle',w.run_cycle([p],limit=1),'transport_status',tr.last_failure)
 print('angles',[(stage,(r.get(p,stage) or {}).get('angle')) for stage in ('cheap','verify')])
 print('repeat',w.run_cycle([p],limit=1))
 print('budget',l.totals())
