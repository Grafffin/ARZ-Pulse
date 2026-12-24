import runpy,unittest
from signals.early import early_triage
f=runpy.run_path("tests/signals/test_aggregate.py");NOW=f["NOW"];S=f["signal"];E=f["engagement"]
def signal(i,**kw):return S(i,source="fixture:channel"+str(i),**kw)

class Early(unittest.TestCase):
    def test_single_low_score_preserved(self):
        a=signal(1,text="Бан",hype_score=0,modality="reported")
        s=early_triage([a],[],now=NOW)["scopes"][0]
        self.assertEqual(len(s["single_leads"]),1);self.assertEqual(s["windows"]["15m"]["signals"],1)
        self.assertFalse(s["single_leads"][0]["claim_verified"])
    def test_same_proven_origin_cross_platform_and_zero(self):
        a=signal(1,origin_group="fixture:origin");b=signal(2,origin_group="fixture:origin");c=signal(3,origin_group=None)
        s=early_triage([a,b,c],[E(a,views=0)],now=NOW)["scopes"][0]["windows"]["15m"]
        self.assertEqual((s["known_origin_count"],s["unknown_origin_signals"],s["signals"]),(1,1,3))
        self.assertEqual(s["engagement"]["views"]["sum_measured"],0)
        self.assertEqual(s["engagement"]["comments"]["sum_measured"],None)
    def test_15min_boundary_and_novelty(self):
        rows=[signal(1,text="old",published_at=NOW-900),signal(2,text="old",published_at=NOW-100),signal(3,text="new",published_at=NOW-50)]
        w=early_triage(rows,[],now=NOW)["scopes"][0]["windows"]["15m"]
        self.assertEqual(w["signals"],2);self.assertEqual(w["novelty"]["ratio"],0.5)
    def test_revision_and_tombstone(self):
        a=signal(1);t=dict(a,revision=2,status="deleted",text_hash=None,hype_score=None,evidence_refs=[])
        self.assertEqual(early_triage([a,t],[],now=NOW)["scopes"],[])
if __name__=="__main__":unittest.main()
