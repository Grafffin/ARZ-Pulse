import copy
import unittest

from quality.original_gap import audit, REASONS
from test_complaint_desk import page as fixture_page


def page(version=2):
    item = fixture_page()
    item["method"] = f"q2_bounded_read_only_sample_v{version}"
    return item


class OriginalGapTests(unittest.TestCase):
    def item(self, p):
        return p["items"][0]

    def assert_reason(self, p, reason):
        result = audit([p])
        self.assertEqual(result["primary_reasons"], {reason: 1})
        self.assertEqual(result["missing_usable_original_cases"], 1)
        self.assertEqual(result["original_coverage"], 0)

    def test_empty(self):
        p = page()
        p["items"] = []
        r = audit([p])
        self.assertIsNone(r["original_coverage"])
        self.assertIsNone(r["unknown_fraction_of_missing"])

    def test_empty_observations(self):
        p = page()
        self.item(p)["observations"] = []
        self.assert_reason(p, "unknown_no_observations")
        self.assertEqual(audit([p])["unknown_reason_cases"], 1)

    def test_reply_only(self):
        p = page()
        self.item(p)["observations"].pop(0)
        self.assert_reason(p, "unknown_reply_only")
        r = audit([p])
        self.assertEqual(r["reply_pointer_cases"], 1)
        self.assertEqual(r["original_pointer_cases"], 0)

    def test_original_only(self):
        p = page()
        self.item(p)["observations"].pop()
        r = audit([p])
        self.assertEqual(r["usable_original_cases"], 1)
        self.assertEqual(r["reply_pointer_cases"], 0)
        self.assertEqual(r["primary_reasons"], {})

    def test_both_versions_equivalent(self):
        a,b = page(1),page(2)
        del self.item(a)["observations"][1]["reply_diagnostics"]
        b["items"][0]["observations"][0]["legacy_stored_fact_count"] = 1
        b["items"][0]["item_id"] = "different_seed"
        r = audit([a,b])
        self.assertEqual(r, audit([b,a]))
        self.assertEqual(r["unique_identifiable_cases"], 1)
        self.assertEqual(r["duplicate_identifiable_rows"], 1)
        self.assertEqual(r["both_pointer_cases"], 1)
        self.assertEqual(r["usable_original_cases"], 1)

    def test_wrong_thread_blocks(self):
        p = page()
        self.item(p)["observations"][0]["url"] = "https://forum.arizona-rp.com/threads/20/post-1"
        self.assert_reason(p, "scope_invalid")

    def test_revision_and_newer_gap(self):
        a,b = page(),page()
        b["as_of"]+=1
        self.item(b)["case_revision"]=2
        self.item(b)["observations"].pop(0)
        r=audit([a,b])
        self.assertEqual(r, audit([b,a]))
        self.assertEqual(r["primary_reasons"], {"unknown_reply_only":1})
        self.item(b)["source_gate"]="dirty"
        self.assertEqual(audit([a,b])["primary_reasons"], {"revision_unresolved":1})

    def test_tied_conflict_is_unknown_presence(self):
        a,b=page(),page()
        self.item(b)["observations"].pop(0)
        r=audit([a,b])
        self.assertEqual(r, audit([b,a]))
        self.assertEqual(r["primary_reasons"], {"conflicting_latest_snapshots":1})
        self.assertEqual(r["original_pointer_cases"],0)
        self.assertEqual(r["reply_pointer_cases"],0)

    def test_unavailable_vs_truncated(self):
        p=page()
        self.item(p)["source_gate"]="unavailable"
        self.assert_reason(p,"source_unavailable")
        self.item(p).update(source_gate="reply_available",truncated=True)
        self.assert_reason(p,"projection_truncated")

    def test_ambiguous_dates(self):
        for value in (None,"2026-12-23","2026-12-23T12:00:00"):
            p=page()
            self.item(p)["observations"][0]["date"]=value
            self.assert_reason(p,"original_date_unknown")

    def test_outside_window_and_observed_at(self):
        p=page()
        self.item(p)["observations"][0]["date"]="2026-12-01T12:00:00Z"
        self.assert_reason(p,"original_date_outside_window")
        p=page()
        self.item(p)["observations"][0]["observed_at"]=0
        self.assert_reason(p,"original_observation_time_invalid")
        del self.item(p)["observations"][0]["observed_at"]
        self.assert_reason(p,"original_observation_time_unknown")

    def test_representation_unknown_not_incomplete(self):
        for value,reason in (("text_only","original_body_incomplete"),("html_only","original_body_incomplete"),
                             ("unknown","original_representation_unknown"),(None,"original_representation_unknown")):
            p=page(1)
            self.item(p)["observations"][0]["representation"]=value
            self.assert_reason(p,reason)

    def test_multiple_originals_and_reply_before(self):
        p=page()
        obs=self.item(p)["observations"]
        obs.append(dict(obs[0],url=obs[0]["url"][:-1]+"3",source_token="3"*64))
        self.assert_reason(p,"invalid_or_ambiguous_original")
        p=page()
        self.item(p)["observations"][1]["date"]="2026-12-23T11:00:00Z"
        self.assert_reason(p,"invalid_or_ambiguous_original")

    def test_unidentifiable_excluded_with_denominator(self):
        p=page()
        lost=copy.deepcopy(self.item(p))
        lost["links"]=[]
        p["items"].append(lost)
        p["items"].append(dict(kind="auction"))
        r=audit([p])
        self.assertEqual(r["complaint_rows"],2)
        self.assertEqual(r["unidentifiable_rows"],1)
        self.assertEqual(r["unique_identifiable_cases"],1)
        self.assertEqual(r["excluded_noncomplaint_rows"],1)

    def test_aggregate_no_identifiers_and_conservation(self):
        p=page()
        complete=copy.deepcopy(self.item(p))
        complete["links"][0]["url"]=complete["links"][0]["url"].replace("/19/","/21/")
        for item in complete["observations"]:
            item["url"]=item["url"].replace("/19/","/21/")
        complete["observations"].pop(0)
        p["items"].append(complete)
        result=audit([p])
        self.assertEqual(result["missing_usable_original_cases"],sum(result["primary_reasons"].values()))
        self.assertEqual(result["usable_original_cases"]+result["missing_usable_original_cases"],2)
        self.assertNotIn("forum.arizona-rp",str(result))
        self.assertNotIn("1"*64,str(result))
        self.assertFalse(result["publication_ready"])
        p["publication_ready"]=True
        with self.assertRaises(ValueError):
            audit([p])


if __name__=="__main__":
    unittest.main()
