import unittest
from quality.corpus_audit import audit
NOW=1798104639
def observation(date,facts,role="reply_statement",kind="source_post_date"):
    return dict(date=date,date_kind=kind,role=role,facts=[{"kind":f} for f in facts])
def item(ident,obs,kind="complaint",state="closed",gate="reply_available",rev=1):
    return dict(item_id=ident,kind=kind,case_revision=rev,thread_state=state,source_gate=gate,observations=obs)
def page(items,now=NOW):
    return dict(method="q2_bounded_read_only_sample_v1",publication_ready=False,as_of=now,items=items)
class TestAudit(unittest.TestCase):
 def test_stale_auction_and_fresh_mention(self):
    a=item("a",[observation("2026-03-14T19:15:21+00:00",["auction_stake_mentioned"],"auction_result_statement")],kind="auction")
    b=item("b",[observation("2026-12-23T21:18:02+00:00",["penalty_duration_mentioned"])])
    r=audit([page([a,b])]);self.assertEqual(r["research_blockers"],{"no_recent_source_date":1,"recent_mention_not_decision":1})
    self.assertFalse(r["quality_scored"])
 def test_observation_not_fact_and_closed_not_verdict(self):
    r=audit([page([item("a",[observation("2026-12-23T21:18:02+00:00",[])])])])
    self.assertEqual(r["research_blockers"],{"recent_observation_without_typed_fact":1})
 def test_latest_revision_not_union(self):
    a=item("a",[observation("2026-12-23T21:18:02+00:00",["outcome_phrase_mentioned"])])
    r=audit([page([a]),page([item("a",[],rev=2)],NOW+1)])
    self.assertEqual((r["unique_items"],r["duplicate_rows"],r["revision_changes"]),(1,1,1))
    self.assertEqual(r["research_blockers"],{"no_observation":1})
 def test_unknown_time_and_effective_date(self):
    a=item("a",[observation("2026-12-23",["penalty_duration_mentioned"])])
    b=item("b",[observation("2026-12-23",["official_change_statement"],"official_category_card","explicit_effective_date_not_publication")],kind="official_update")
    r=audit([page([a,b])]);self.assertEqual(r["research_blockers"],{"no_recent_source_date":1,"research_candidate_official_listing_only":1})
 def test_research_requires_two_sections(self):
    a=item("a",[observation("2026-12-23T21:18:02+00:00",["outcome_phrase_mentioned"])])
    b=item("b",a["observations"]+[observation("2026-12-23T10:00:00+00:00",["rule_reference_mentioned"],"original_statement")])
    r=audit([page([a,b])]);self.assertEqual(r["research_blockers"],{"original_context_missing":1,"research_candidate_unverified_authority":1})
if __name__=="__main__":unittest.main()
