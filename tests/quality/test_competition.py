import unittest,copy
from quality.competition import compare
def own(e,stage="opening",origin="independent",exact=True,**kw):
    d=dict(event_key=e,stage=stage,source_ref="fixture:own:"+e+stage,origin=origin,observed=100,evidence=104,draft=121,exact=exact,first_loss="enrichment_late",mode="synthetic");d.update(kw);return d
def control(e,stage="opening",**kw):
    d=dict(event_key=e,stage=stage,source_ref="fixture:control:"+e+stage,published=117,exact=True,excluded=False,mode="synthetic");d.update(kw);return d
class Competition(unittest.TestCase):
    def test_exact_pair_and_corrections(self):
        a=[own("one"),own("two",origin="control_only"),own("one","correction",evidence=130,draft=140),own("exclusive")]
        b=[control("one"),control("one"),control("two"),control("one","correction",published=135),control("ads",excluded=True)]
        x=compare(a,b,own_input_refs={r["source_ref"] for r in a if r["origin"]=="independent"})["stages"]
        self.assertEqual(x["opening"]["median_evidence_lead_sec"],13);self.assertEqual(x["opening"]["median_draft_lead_sec"],-4)
        self.assertEqual(x["opening"]["control_only"],1);self.assertEqual(x["opening"]["exclusive"],1);self.assertEqual(x["opening"]["excluded"],1)
        self.assertEqual(x["correction"]["evidence_pairs"],1)
    def test_control_link_leakage(self):
        a=[own("one")];b=[control("one")]
        with self.assertRaises(ValueError):compare(a,b,own_input_refs={a[0]["source_ref"],b[0]["source_ref"]})
    def test_inexact_time_no_denominator(self):
        a=[own("one",exact=False)];b=[control("one")]
        x=compare(a,b,own_input_refs={a[0]["source_ref"]})["stages"]["opening"]
        self.assertEqual(x["evidence_pairs"],0);self.assertIsNone(x["median_evidence_lead_sec"])
if __name__=="__main__":unittest.main()
