"""Opt-in paid suite: 4 fabricated announcement types; no real source text."""
import getpass,tempfile,pathlib
from editorial_policy import build_packet
from editorial_worker import OpenRouter,Worker,ResultStore
from model_budget_ledger import Ledger
key=getpass.getpass('OpenRouter test key: ')
cases=[('update',['обновления','транспорт'],['update_mentioned'],[],'explain_change'),
 ('maintenance',['технические работы'],['maintenance_mentioned','start_mentioned'],[],'service_availability'),
 ('event',['события'],['event_mentioned','reward_mentioned','start_mentioned'],[],'participation'),
 ('discount',['экономика','транспорт'],['offer_mentioned','discount_mentioned'],[dict(metric='discount_percent',value=20,qualifier='exact_mentioned')],'economy_impact')]
packets={};labels={}
for i,(label,topics,signals,metrics,want) in enumerate(cases,1):
 p=build_packet(local_event_id=f'official_tg:1001234567890:{i}',revision=1,kind='official_update',
  reason='ready',verification='official_reference',topics=topics,sources=[dict(type='official_telegram',date_precision='exact',same_origin_group=1)],
  announcement=dict(signals=signals,metrics=metrics))
 packets[p['local_event_id']]=p;labels[p['local_event_id']]=(label,want)
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);l=Ledger(d/'db');r=ResultStore(d/'db');tr=OpenRouter(key);w=Worker(l,r,packets.get,tr)
 print('cycle',w.run_cycle(packets.values(),limit=4))
 for eid,p in packets.items():
  label,want=labels[eid];cheap=r.get(p,'cheap') or {};verify=r.get(p,'verify') or {}
  print(label,'expected',want,'cheap',cheap.get('angle'),'verify',verify.get('angle'),'priority',cheap.get('priority'))
 print('repeat',w.run_cycle(packets.values(),limit=4))
 print('budget',l.totals())
