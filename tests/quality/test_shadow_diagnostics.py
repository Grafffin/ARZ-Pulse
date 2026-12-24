import unittest
from quality.shadow_diagnostics import summarize
def doc(n=2,ret=3,extra=1,ts=100):
    return dict(method="q2_diagnostics_v1",checked_at=ts,publication_ready=False,forum_shadow_v7=dict(enabled=True,available=True,current_observations=n,retained_shadow_rows=ret,pilot_limit=512,
        totals=dict(with_additional=extra,recent_with_additional=extra,legacy_fact_count=2,shadow_fact_count=3,additional_fact_count=2,conflict_observations=0)))
class Yield(unittest.TestCase):
 def test_yield_not_accuracy(self):
    s=summarize(doc());self.assertEqual(s["additional_share"],0.5);self.assertFalse(s["accuracy_measured"])
 def test_churn_distinct_from_new_storage(self):
    s=summarize(doc(n=1,ret=4,extra=1,ts=200),doc());self.assertEqual(s["retained_growth_since_previous"],1);self.assertEqual(s["current_net_change_since_previous"],-1)
 def test_unavailable_and_invalid(self):
    x=doc();x["forum_shadow_v7"]={"enabled":True,"available":False}
    self.assertEqual(summarize(x)["state"],"no_observations_yet")
    with self.assertRaises(ValueError):summarize(doc(n=1,extra=2))
 def test_same_cache_not_growth(self):
    self.assertIsNone(summarize(doc(),doc())["retained_growth_since_previous"])
if __name__=="__main__":unittest.main()
