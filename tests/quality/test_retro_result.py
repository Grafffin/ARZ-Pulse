import json
import unittest
from quality.retro_result import summarize,parse_log
def doc(**totals):
    return dict(method="forum_retro_v1",eligible_in_bounded_pool=66,pool_limit=512,
        selected=40,requests=40,totals=totals,authority_verified=False,publication_ready=False)
class RetroResultTests(unittest.TestCase):
    def test_paired(self):
        d=doc(paired=32,identity=2,http_other=6,v7_any=4,v8_any=14,v7_only=1,v8_only=11,v7_count=5,v8_count=17,v8_conflict=2)
        s=summarize(d)
        self.assertEqual(s["paired_outcomes"],dict(both=3,v7_only=1,v8_only=11,neither=17))
        self.assertEqual(s["replay_coverage"],0.8)
        self.assertFalse(s["accuracy_measured"])
        self.assertEqual(s["next_step"],"review_discordant_and_correction_cases")
    def test_rate_limit(self):
        d=doc(paired=4,rate_limit=1);d["requests"]=5
        s=summarize(d);self.assertEqual(s["paired"],4);self.assertEqual(s["excluded"],{"rate_limit":1})
    def test_no_data(self):
        d=doc();d.update(selected=0,eligible_in_bounded_pool=0,requests=0)
        self.assertIsNone(summarize(d)["cohort_yield"]["v8"])
    def test_no_promotion(self):
        d=doc(paired=40);d["publication_ready"]=True
        with self.assertRaises(ValueError):summarize(d)
    def test_reject_inconsistent(self):
        for d in (doc(paired=41),doc(paired=40,v8_any=3,v8_count=2),
            doc(paired=40,v7_any=3,v7_count=3,v8_any=4,v8_count=4),
            doc(paired=40,unknown_text=1)):
            with self.assertRaises(ValueError):summarize(d)
    def test_bool_rejected(self):
        d=doc(paired=40);d["requests"]=True
        with self.assertRaises(ValueError):summarize(d)
    def test_parse_single(self):
        d=doc(paired=40);t=json.dumps(d)
        self.assertEqual(parse_log('RETRO_STARTED\n{"method":"forum_retro_v1","selected":40}\n'+t)["paired"],40)
        for content in ('pending',t+'\n'+t):
            with self.assertRaises(ValueError):parse_log(content)
    def test_stopped_without_reason(self):
        d=doc(paired=3);d["requests"]=3
        with self.assertRaises(ValueError):summarize(d)
    def test_both_zero(self):
        s=summarize(doc(paired=40))
        self.assertEqual(s["paired_outcomes"]["neither"],40)
        self.assertEqual(s["next_step"],"no_differential_candidate_signal")
