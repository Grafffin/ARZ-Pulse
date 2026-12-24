"""Opt-in paid smoke test. Synthetic nonidentifying packet; key read silently."""
import getpass,tempfile,pathlib
from editorial_policy import build_packet
from editorial_worker import Worker,ResultStore,OpenRouter
from model_budget_ledger import Ledger
key=getpass.getpass('OpenRouter test key: ')
packet=build_packet(local_event_id='forum:999999999',revision=1,kind='complaint',reason='conflict',verification='conflict',
 topics=['инвентарь','экономика'],sources=[dict(type='forum_thread',date_precision='exact',same_origin_group=1),
 dict(type='forum_reply_reference',date_precision='exact',same_origin_group=1)])
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);ledger=Ledger(d/'ledger.db');store=ResultStore(d/'results.db')
 transport=OpenRouter(key);worker=Worker(ledger,store,lambda _:packet,transport)
 print('cycle',worker.run_cycle([packet],limit=1),'transport_status',transport.last_failure)
 print('repeat',worker.run_cycle([packet],limit=1))
 print('budget',ledger.totals())
