import random,unittest,runpy,tempfile
from quality.ranking import score_candidate,rank,N_LEVELS,C_WEIGHTS
REFS={"evd:a","evd:b"}
def item(i,kind="complaint",priority=None,**kw):
    d=dict(mode="synthetic",n={k:dict(points=max(v),refs=["evd:a"]) for k,v in N_LEVELS.items()},
           claims=[dict(id="clm:a",significant=True,features={k:dict(present=True,refs=["evd:a"]) for k in C_WEIGHTS})],
           h={},conflict=False,dirty=False,available=True,direct_evidence=True,type_gates_passed=True,priority=priority,withdrawn=False);d.update(kw)
    return dict(event_id="fixture:"+str(i),revision=1,kind=kind,observed_at=i,priority=priority,score=score_candidate(d,REFS))
class Ranking(unittest.TestCase):
    def test_exact_features_and_unknown_hype(self):
        x=item(1,priority="sanction")["score"];self.assertEqual((x["N"],x["C"],x["H"]),(100,100,None));self.assertEqual(x["lane"],"draft")
        x=item(1,priority="sanction",conflict=True)["score"];self.assertEqual(x["lane"],"research")
        x=item(1,priority="sanction",n={},claims=[])["score"];self.assertEqual(x["lane"],"research");self.assertIsNone(x["C"])
    def test_hype_coverage_and_sample(self):
        x=item(1,h=dict(views=dict(baseline_n=20,percentile=0),origins=dict(baseline_n=19,percentile=100)))["score"]
        self.assertEqual((x["H"],x["H_coverage"]),(0,30))
    def test_unbound_feature_rejected(self):
        with self.assertRaises(ValueError):item(1,n=dict(impact=dict(points=25,refs=["evd:other"])))
    def test_stable_and_diversity_corrections(self):
        rows=[item(i) for i in range(20)]+[item(200,"auction","correction",n={}),item(201,"official","deadline",n={}),item(202,"video",None)]
        expected=rank(rows)
        self.assertEqual(expected[0]["event_id"],"fixture:200")
        self.assertEqual(expected[1]["event_id"],"fixture:201")
        self.assertIn("video",{r["kind"] for r in expected})
        for i in range(5):random.Random(i).shuffle(rows);self.assertEqual(rank(rows),expected)
        updated=dict(rows[0],revision=2)
        self.assertEqual(sum(r["event_id"]==updated["event_id"] for r in rank(rows+[updated])),int(any(r["event_id"]==updated["event_id"] for r in rank(rows+[updated]))))
if __name__=="__main__":unittest.main()
