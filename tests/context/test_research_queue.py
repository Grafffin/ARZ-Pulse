import copy,tempfile,threading,unittest
from cases.brief.demo import build_demo,demo_inputs
from cases.brief import assemble_case,digest
from cases.context import extract_context
from cases.decisions import extract_decisions
from cases.research.queue import LocalQueue

N=1798092660
RESULT=dict(projection_digest="a"*64,status="candidates_found",counts=dict(role=1,achievement=0,asset_relation=1,list_entry=0))

class QueueTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=self.tmp.name+"/queue.db"
        self.q=LocalQueue(self.path);self.p,self.tokens=build_demo()
    def tearDown(self):self.tmp.cleanup()
    def test_two_workers_one_lease_and_replay(self):
        self.q.submit(self.p,self.tokens,N);self.q.submit(self.p,self.tokens,N)
        jobs=[];bar=threading.Barrier(2)
        def run():
            q=LocalQueue(self.path);bar.wait();jobs.append(q.lease(N))
        ts=[threading.Thread(target=run) for _ in range(2)]
        for t in ts:t.start()
        for t in ts:t.join()
        got=[j for j in jobs if j];self.assertEqual(len(got),1)
        j=got[0];self.assertTrue(self.q.finish(j["id"],j["lease"],N+1,result=RESULT))
        self.assertFalse(self.q.finish(j["id"],j["lease"],N+1,result=RESULT))
        self.assertIsNone(self.q.lease(N+1))
        self.assertEqual(len([r for r in self.q.rows(self.p["case_id"]) if r["state"]=="done"]),1)
    def test_restart_expiry_fences_old_worker(self):
        self.q.submit(self.p,self.tokens,N);a=self.q.lease(N,5)
        b=LocalQueue(self.path).lease(N+5,5)
        self.assertEqual(a["id"],b["id"]);self.assertNotEqual(a["lease"],b["lease"])
        self.assertFalse(self.q.finish(a["id"],a["lease"],N+6,result=RESULT))
        self.assertTrue(self.q.finish(b["id"],b["lease"],N+6,result=RESULT))
    def test_revision_invalidates_all_old_results(self):
        self.q.submit(self.p,self.tokens,N);a=self.q.lease(N)
        meta,d,c,tokens=demo_inputs();tokens.pop("fixture:owned001")
        p=assemble_case(metadata=meta,parts=[extract_decisions(d),extract_context(c)],current_tokens=tokens,revision=2)
        self.q.submit(p,tokens,N+1)
        self.assertFalse(self.q.finish(a["id"],a["lease"],N+2,result=RESULT))
        self.assertTrue(all(r["state"]=="superseded" and r["result"] is None for r in self.q.rows(p["case_id"]) if r["revision"]==1))
        with self.assertRaises(ValueError):self.q.submit(self.p,self.tokens,N+2)
    def test_backoff_and_unknown_result(self):
        self.q.submit(self.p,self.tokens,N);a=self.q.lease(N)
        with self.assertRaises(ValueError):self.q.finish(a["id"],a["lease"],N+1,result={"body":"unsafe"})
        self.assertTrue(self.q.finish(a["id"],a["lease"],N+1,temporary_error=True))
        self.assertIsNone(self.q.lease(N+60));self.assertIsNotNone(self.q.lease(N+61))
        self.assertTrue(all(r["due"] is None for r in self.q.rows(self.p["case_id"]) if r["state"]=="blocked"))
    def test_untrusted_or_changed_packet_rejected(self):
        p=copy.deepcopy(self.p);p["input_digest"]="d"*64
        with self.assertRaises(ValueError):self.q.submit(p,self.tokens,N)
        p=copy.deepcopy(self.p);p["mode"]="live"
        with self.assertRaises(ValueError):self.q.submit(p,self.tokens,N)

if __name__=="__main__":unittest.main()
