import copy,tempfile,unittest
from cases.brief.demo import demo_inputs,NOW
from cases.brief import assemble_case
from cases.decisions import extract_decisions
from cases.context import extract_context
from cases.brief.context_projection import project_context,execute_local
from cases.research.queue import LocalQueue

class ProjectTest(unittest.TestCase):
    def setUp(self):
        self.m,self.d,self.c,self.tokens=demo_inputs()
        self.a=copy.deepcopy(self.c);self.a["observations"]=[];self.a["evidence"]=self.a["evidence"][:1]
    def packet(self,rev=1):
        return assemble_case(metadata=self.m,parts=[extract_decisions(self.d),extract_context(self.a)],current_tokens=self.tokens,revision=rev)
    def project(self,rev=1):
        return project_context(self.packet(rev),self.tokens,self.a,[self.c],event_at=NOW,as_of=NOW)
    def test_missing_field_does_not_hide_useful_context(self):
        x=self.project()
        self.assertEqual(len(x["candidates"]["categories"]["asset_relation"]["pointers"]),1)
        self.assertTrue(x["role_context"]["roles"])
        self.assertIn(dict(field="list_entry",reason="unknown"),x["missing"])
        self.assertIn(dict(field="asset_valuation",reason="ownership_or_sample_incomplete"),x["missing"])
        self.assertFalse(x["publication_ready"])
    def test_withdrawal_updates_all_views_and_fences_old_result(self):
        with tempfile.TemporaryDirectory() as root:
            q=LocalQueue(root+"/queue.db")
            p=self.packet();q.submit(p,self.tokens,NOW);job=q.lease(NOW)
            x=execute_local(q,job,p,self.tokens,self.a,[self.c],now=NOW+1,event_at=NOW,as_of=NOW)
            self.assertTrue(x["asset_context"]["assets"])
            old=x["projection_digest"]
            self.tokens.pop("fixture:owned001")
            p2=self.packet(2);q.submit(p2,self.tokens,NOW+2)
            self.assertIsNone(execute_local(q,job,p,self.tokens,self.a,[self.c],now=NOW+2,event_at=NOW,as_of=NOW))
            job2=q.lease(NOW+2)
            y=execute_local(q,job2,p2,self.tokens,self.a,[self.c],now=NOW+3,event_at=NOW,as_of=NOW)
            self.assertNotEqual(old,y["projection_digest"])
            self.assertEqual(y["asset_context"]["assets"],[])
            self.assertEqual(y["candidates"]["categories"]["asset_relation"]["pointers"],[])
            self.assertEqual(y["valuation"]["objects"],[])
            self.assertTrue(all(r["result"] is None for r in q.rows(p["case_id"]) if r["revision"]==1))
    def test_wrong_anchor_cannot_attach_context(self):
        self.a["case_anchor"]="fixture:different"
        x=self.project()
        self.assertEqual(x["role_context"]["roles"],[])
        self.assertEqual(x["asset_context"]["assets"],[])
        self.assertIn(dict(field="game_identity",reason="identity_unresolved"),x["missing"])

if __name__=="__main__":unittest.main()
