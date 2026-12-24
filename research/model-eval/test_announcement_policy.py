from editorial_policy import build_packet,validate,announcement_options,schema,model_fields,announcement_model_needed,announcement_baseline
from model_budget_ledger import canonical
p=build_packet(local_event_id='official_tg:1001234567890:42',revision=1,kind='official_update',reason='ready',
 verification='official_reference',topics=['экономика'],sources=[dict(type='official_telegram',date_precision='exact',same_origin_group=1)],
 announcement=dict(signals=['discount_mentioned','offer_mentioned'],metrics=[dict(metric='discount_percent',value=25,qualifier='up_to_mentioned')]))
payload=p['payload'];assert set(announcement_options(payload))=={'economy_impact'} and not announcement_model_needed(payload) and announcement_baseline(payload)=='economy_impact'
assert 'angle' in schema(payload)['required'] and 'angle' in model_fields(payload)
result=dict(priority='normal',action=payload['required_action'],topic='экономика',refs=['S1'],angle='economy_impact')
v=validate(payload,result);assert v['angle']=='economy_impact' and v['publication_ready'] is False
assert canonical(p) and 'official_tg:1001234567890:42' not in repr(payload)
def reject(fn):
 try:fn();raise AssertionError('unsafe accepted')
 except ValueError:pass
reject(lambda:validate(payload,{**result,'angle':'service_availability'}))
reject(lambda:validate(payload,{**result,'story':'invented fact'}))
reject(lambda:validate(payload,{k:v for k,v in result.items() if k!='angle'}))
for ann in ({'signals':['discount_mentioned'],'metrics':[dict(metric='discount_percent',value=101,qualifier='exact_mentioned')]},{'signals':['unknown raw claim'],'metrics':[]},{'signals':['offer_mentioned'],'metrics':[dict(metric='discount_percent',value=25,qualifier='exact_mentioned')]}, {'signals':['event_mentioned'],'metrics':[],'body':'PRIVATE'}):
 reject(lambda ann=ann:build_packet(local_event_id='official_tg:1001234567890:42',revision=1,kind='official_update',reason='ready',verification='official_reference',topics=['экономика'],sources=[dict(type='official_telegram',date_precision='exact',same_origin_group=1)],announcement=ann))
reject(lambda:canonical({**p,'payload':{**payload,'announcement':{**payload['announcement'],'raw':'private'}}}))
print('PASS official-only bounded signals/metrics, angle vocabulary, required output, raw field and unsafe value rejection, current digest')

# Four simple announcement types are resolved by rules, not billed.
from editorial_worker import Worker,ResultStore
from model_budget_ledger import Ledger
import tempfile,pathlib
cases=[(['update_mentioned'],'explain_change'),(['maintenance_mentioned'],'service_availability'),
 (['event_mentioned','reward_mentioned'],'participation'),(['offer_mentioned','discount_mentioned'],'economy_impact')]
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);ledger=Ledger(d/'db');store=ResultStore(d/'db')
 packets={}
 for i,(signals,want) in enumerate(cases,1):
  p=build_packet(local_event_id=f'official_tg:1001234567890:{i}',revision=1,kind='official_update',reason='ready',verification='official_reference',
   topics=['экономика'],sources=[dict(type='official_telegram',date_precision='exact',same_origin_group=1)],announcement=dict(signals=signals,metrics=[]))
  assert announcement_baseline(p['payload'])==want
  assert not announcement_model_needed(p['payload'])
  assert ledger.reserve(p,'cheap',1798077600) is None
  packets[p['local_event_id']]=p
 def impossible(*a):raise AssertionError('must not call cloud')
 worker=Worker(ledger,store,packets.get,impossible)
 assert worker.run_cycle(packets.values(),4)=={'local_angle':4}
 assert ledger.totals()['lifetime_micro']==0
 print('PASS 4/4 deterministic angles, zero cloud requests, bypass enforced in ledger')
