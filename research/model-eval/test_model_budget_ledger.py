import concurrent.futures,tempfile,pathlib,datetime
from editorial_policy import build_packet,validate
from model_budget_ledger import Ledger,canonical,DAY_CAP_MICRO
now=int(datetime.datetime(2026,12,24,1,tzinfo=datetime.timezone.utc).timestamp())
def make(i,rev=1,reason='ready'):
 return build_packet(local_event_id=f'forum:{i}',revision=rev,kind='complaint',reason=reason,verification='reply_available',topics=['инвентарь'],
 sources=[dict(type='forum_thread',date_precision='exact',same_origin_group=1),dict(type='forum_reply_reference',date_precision='exact',same_origin_group=1)])
with tempfile.TemporaryDirectory() as d:
 p=pathlib.Path(d)/'budget.sqlite'
 ledger=Ledger(p)
 packet=make(101);sha=canonical(packet);r=ledger.reserve(packet,'cheap',now);assert r and r['payload_sha256']==sha
 assert Ledger(p).reserve(packet,'cheap',now+86400) is None # dedup across restart/day
 assert ledger.reserve(make(102,reason='dismissed'),'cheap',now) is None
 assert ledger.reserve(packet,'verify',now,cheap_suggestion={}) is None
 assert ledger.settle(r['reservation_id'],now+1,.00004)=='settled'
 valid=validate(packet['payload'],dict(priority='high',action=packet['payload']['required_action'],topic='инвентарь',refs=['S1']))
 v=ledger.reserve(packet,'verify',now+2,cheap_suggestion=valid);assert v and v['model'].startswith('google/')
 assert ledger.settle(v['reservation_id'],now+3,None)=='unknown'
 assert ledger.reserve(packet,'verify',now+86400,cheap_suggestion=valid) is None
 # Concurrent reservations are atomic, not exceed daily cap, duplicates at most once.
 with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:rows=list(ex.map(lambda i:Ledger(p).reserve(make(i),'cheap',now+4),range(200,280)))
 reserved=[r for r in rows if r]
 assert reserved and len(reserved)<80
 total=ledger.totals()
 assert total['states']['pending']['reserved_micro']+total['states']['unknown']['reserved_micro']+total['states']['settled']['charged_micro']<=DAY_CAP_MICRO
 with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:duplicate=list(ex.map(lambda _:Ledger(p).reserve(make(999),'cheap',now+86400),range(5)))
 assert sum(bool(r) for r in duplicate)<=1
 # Unknowns from earlier UTC day still reserve budget.
 assert ledger.totals()['states']['unknown']['reserved_micro']==v['reserved_micro']
 first=reserved[0]
 assert ledger.settle(first['reservation_id'],now+5,.10)=='overrun'
 assert Ledger(p).totals()['halted'] and ledger.reserve(make(5000),'cheap',now+86400) is None
 try:canonical(dict(packet,payload=dict(packet['payload'],title='PRIVATE')));raise AssertionError()
 except ValueError:pass
 try:ledger.settle(first['reservation_id'],now+6,.001);raise AssertionError()
 except ValueError:pass
 print('PASS atomic cap, reservation across UTC day, duplicate/restart rejection, staged verifier, unknown retained, sticky overrun halt, no raw fields')
