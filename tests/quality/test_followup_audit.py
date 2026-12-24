import unittest
from quality.followup_audit import classify,plan_pages
NOW=1798104639
def item(i,kind="complaint",state="closed",gate="needs_review",obs=None):
    url=f"https://forum.arizona-rp.com/threads/{i}/"
    return dict(item_id=f"sample:{i}",case_revision=1,kind=kind,thread_state=state,source_gate=gate,links=[{"url":url}],observations=obs or [])
def ob(i,date,role="reply_statement",facts=()):
    return dict(url=f"https://forum.arizona-rp.com/threads/{i}/post-2",date=date,date_kind="source_post_date",role=role,facts=[{"kind":f} for f in facts])
def page(items):
    return dict(method="q2_bounded_read_only_sample_v1",as_of=NOW,items=items,publication_ready=False)
class Plan(unittest.TestCase):
 def test_closed_not_verdict(self):
    a=item(1,obs=[ob(1,"2026-12-23T21:18:02+00:00")])
    self.assertEqual(classify(a,NOW)[:2],("inspect_observed_reply_extraction","await_existing_reobservation"))
    self.assertEqual(classify(item(1),NOW)[0],"verify_current_closed_thread_reply")
 def test_open_and_old_result_not_promoted(self):
    self.assertEqual(classify(item(1,state="open"),NOW)[1],"watch")
    a=item(1,kind="auction",obs=[ob(1,"2026-03-14T19:15:21+00:00","auction_result_statement",["auction_stake_mentioned"])])
    self.assertEqual(classify(a,NOW)[1],"archive")
 def test_conflict_and_scope(self):
    self.assertEqual(classify(item(1,gate="conflict"),NOW)[1],"manual")
    a=item(1,obs=[ob(9,"2026-12-23T21:18:02+00:00")])
    self.assertEqual(classify(a,NOW)[0],"review_inconsistent_scope")
 def test_budget_fairness_no_execution(self):
    rows=[item(i) for i in range(1,30)]+[item(101,kind="auction"),item(102,state="unknown")]
    r=plan_pages([page(rows),page(rows)],budget=20)
    self.assertEqual(r["unique_items"],31);self.assertEqual(r["duplicate_rows"],31)
    self.assertEqual(r["selected_count"],20);self.assertEqual(r["actual_requests"],0)
    self.assertTrue(any(t["kind"]=="auction" for t in r["selected"]))
    self.assertTrue(any(t["action"]=="verify_known_thread_state" for t in r["selected"]))
    self.assertTrue(all(not t["executable"] for t in r["selected"]))
if __name__=="__main__":unittest.main()
