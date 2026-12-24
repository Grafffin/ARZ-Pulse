"""P54 canonical runtime Worker with fake transport. No external cost."""
import tempfile,unittest,copy
from pathlib import Path
import semantic
N=1798104600
def packet(i=101,rev=1):
    return semantic.build_packet(local_event_id=f"forum:{i}",revision=rev,kind="complaint",reason="ready",verification="reply_available",topics=["инвентарь"],sources=[dict(type="forum_thread",date_precision="exact",same_origin_group=1),dict(type="forum_reply_reference",date_precision="exact",same_origin_group=1)])
def answer(p):return dict(priority="high",action=p["payload"]["required_action"],topic="инвентарь",refs=["S1"])
class Worker(unittest.TestCase):
    def test_cache_restart_and_late_revision(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"model.db";p=packet();current={p["local_event_id"]:p};calls=[]
            def fake(model,payload):calls.append(model);return answer(p),0.00004
            def worker():return semantic.Worker(semantic.Ledger(path),semantic.ResultStore(path),current.get,fake,clock=lambda:N)
            a=worker();self.assertEqual(a.stage(p,"cheap")[0],"saved")
            self.assertEqual(worker().stage(p,"cheap")[0],"cached");self.assertEqual(len(calls),1)
            # Race during cache read: current packet no longer matches.
            b=worker();get=b.results.get
            def race(*args):
                v=get(*args);current[p["local_event_id"]]=packet(rev=2);return v
            b.results.get=race;self.assertEqual(b.stage(p,"cheap"),("stale",None));self.assertEqual(len(calls),1)
            self.assertEqual(worker().stage(p,"cheap")[0],"stale")
    def test_timeout_unknown_across_restart(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"model.db";a=packet();b=packet(102);cur={a["local_event_id"]:a,b["local_event_id"]:b};calls=[]
            def timeout(*args):calls.append(1);raise TimeoutError("fixture")
            worker=lambda:semantic.Worker(semantic.Ledger(path),semantic.ResultStore(path),cur.get,timeout,clock=lambda:N)
            self.assertEqual(worker().stage(a,"cheap")[0],"uncertain");self.assertEqual(worker().stage(b,"cheap")[0],"blocked");self.assertEqual(len(calls),1)
    def test_t31_model_cannot_add_amount_negation_or_reference(self):
        for mutation in ({"amount":123},{"action":"not_"+packet()["payload"]["required_action"]},{"refs":["S999"]}):
            with self.subTest(mutation=mutation),tempfile.TemporaryDirectory() as root:
                path=Path(root)/"model.db";p=packet();cur={p["local_event_id"]:p}
                def fake(*args):return dict(answer(p),**mutation),0.00004
                w=semantic.Worker(semantic.Ledger(path),semantic.ResultStore(path),cur.get,fake,clock=lambda:N)
                self.assertEqual(w.stage(p,"cheap")[0],"invalid")
                self.assertIsNone(w.results.get(p,"cheap"))
    def test_result_stale_after_transport_not_cached(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"model.db";a=packet();cur={a["local_event_id"]:a}
            def fake(*args):cur[a["local_event_id"]]=packet(rev=2);return answer(a),0.00004
            w=semantic.Worker(semantic.Ledger(path),semantic.ResultStore(path),cur.get,fake,clock=lambda:N)
            self.assertEqual(w.stage(a,"cheap")[0],"stale");self.assertIsNone(w.results.get(a,"cheap"))
if __name__=="__main__":unittest.main()
