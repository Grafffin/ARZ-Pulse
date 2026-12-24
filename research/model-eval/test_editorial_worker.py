import tempfile,pathlib,threading,concurrent.futures
from editorial_policy import build_packet
from editorial_worker import Worker,ResultStore
from model_budget_ledger import Ledger
def pack(i,rev=1,reason='ready'):
 return build_packet(local_event_id=f'forum:{i}',revision=rev,kind='complaint',reason=reason,
 verification='reply_available',topics=['инвентарь'],sources=[dict(type='forum_thread',date_precision='exact',same_origin_group=1)])
def answer(p,priority='high'):
 return dict(priority=priority,action=p['required_action'],topic=p['topics'][0],refs=['S1'])
clock=lambda:1798077600
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d); ledger=Ledger(d/'budget.db'); results=ResultStore(d/'results.db')
 cur={};calls=[]
 def tr(m,p):
  calls.append((m,p))
  assert 'local_event_id' not in p and 'revision' not in p
  return answer(p),.00003
 w=Worker(ledger,results,cur.get,tr,clock)
 p=pack(123);cur[p['local_event_id']]=p
 assert w.run_cycle([p])=={'cheap_saved':1,'verify_saved':1}
 assert w.run_cycle([p])=={'cheap_cached':1,'verify_cached':1} and len(calls)==2
 assert results.get(p,'verify')['publication_ready'] is False
 observed=[];stop=threading.Event()
 def on_cycle(run):observed.append(run);stop.set()
 w.run_loop(lambda:[p],stop,on_cycle=on_cycle)
 assert observed==[{'cheap_cached':1,'verify_cached':1}] and len(calls)==2
 p2=pack(124);cur[p2['local_event_id']]=p2
 with concurrent.futures.ThreadPoolExecutor(4) as pool:list(pool.map(lambda _:w.run_cycle([p2]),range(4)))
 assert len(calls)==4
 p3=pack(125);cur[p3['local_event_id']]=p3
 def edit(m,p):cur[p3['local_event_id']]=pack(125,2);return answer(p),.00003
 assert Worker(ledger,results,cur.get,edit,clock).run_cycle([p3])=={'cheap_stale':1}
 assert results.get(p3,'cheap') is None
 p4=pack(126);cur[p4['local_event_id']]=p4
 def malicious(m,p):return {**answer(p),'publication_ready':True},.00003
 assert Worker(ledger,results,cur.get,malicious,clock).run_cycle([p4])=={'cheap_invalid':1}
 assert results.get(p4,'cheap') is None
 p5=pack(127);cur[p5['local_event_id']]=p5
 def fail(m,p):raise TimeoutError()
 assert Worker(ledger,results,cur.get,fail,clock).run_cycle([p5,p4])=={'cheap_uncertain':1}
 assert w.run_cycle([p5])=={'halted_uncertain':1}
 p6=pack(128);cur[p6['local_event_id']]=p6
 ledger2=Ledger(d/'overrun.db'); w2=Worker(ledger2,results,cur.get,lambda m,p:(answer(p),.01),clock)
 assert w2.run_cycle([pack(999)])=={'cheap_stale':1}
 assert w2.run_cycle([p6])=={'cheap_overrun':1}
 assert ledger2.totals()['halted'] and w2.run_cycle([p6])=={'halted_overrun':1}
 print('PASS autonomous batch, 2-stage cache, concurrency, edit race, unsafe output, timeout/no retry, sticky overrun; $0')
