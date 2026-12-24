import hashlib
import json
import random
import unittest
from pathlib import Path
import os
from signals import aggregate_signals

NOW = 200000
PC = {"world": "pc", "key": "fixture-drake"}
MOBILE = {"world": "mobile", "key": "fixture-drake"}

def signal(i=1, source="fixture.alpha", text="short", **kw):
    row = {"schema_version": "signal.v1", "source_id": source, "message_id": str(i),
           "revision": 1, "status": "active", "published_at": NOW-2,
           "observed_at": NOW-1, "server": PC.copy(), "origin_group": "fixture.origin",
           "text_hash": hashlib.sha256(text.encode()).hexdigest() if text is not None else None,
           "evidence_refs": ["evd:test"], "hype_score": 12, "modality": "reported"}
    row.update(kw)
    return row

def engagement(row, **kw):
    result = {"schema_version": "signal.engagement.v1",
              "member": {k: row[k] for k in ("source_id", "message_id", "revision")},
              "observed_at": NOW, "views": None, "reactions": None, "comments": None}
    result.update(kw)
    return result

def summarize(rows, eng=(), **kwargs):
    return aggregate_signals(rows, eng, now=NOW, **kwargs)

def window(rows, eng=(), **kwargs):
    return summarize(rows, eng, **kwargs)["scopes"][0]["windows"]["1h"]

class Aggregation(unittest.TestCase):
    def test_short_burst_at_low_hype_and_no_classification(self):
        rows = [signal(i, f"fixture.channel{i%3}", hype_score=0) for i in range(10)]
        scope = summarize(rows)["scopes"][0]
        self.assertTrue(scope["watch"])
        self.assertEqual(scope["windows"]["1h"]["signals"], 10)
        self.assertEqual(scope["windows"]["1h"]["hype"]["maximum_supplied"], 0)

    def test_reposts_one_origin(self):
        rows = [signal(i, f"fixture.channel{i}", origin_group="fixture.origin") for i in range(10)]
        w = window(rows)
        self.assertEqual((w["known_origin_count"], w["exact_copy_extra_signals"], w["channel_count"]), (1, 9, 10))
        self.assertEqual(w["cross_channel_copy_groups"], 1)
        self.assertNotIn("confidence", w)

    def test_unknown_origin_and_hash(self):
        w = window([signal(i, origin_group=None, text=None) for i in range(10)])
        self.assertEqual(w["known_origin_count"], 0)
        self.assertEqual(w["unknown_origin_signals"], 10)
        self.assertEqual(w["unknown_text_hash_signals"], 10)
        self.assertEqual(w["exact_copy_groups"], 0)
        self.assertIsNone(w["novelty"]["ratio"])

    def test_scope_partition_not_cross_world(self):
        result = summarize([signal(1), signal(2, server=MOBILE), signal(3, server=None),
                            signal(4, server={"world": "pc", "key": "fixture-other"})])
        self.assertEqual(len(result["scopes"]), 4)
        self.assertTrue(all(s["windows"]["1h"]["signals"] == 1 for s in result["scopes"]))

    def test_boundaries_and_prior(self):
        rows = [signal(i, text=str(i%2), published_at=NOW-age)
                for i, age in enumerate((0, 1, 3599, 3600, 7200, 21600, 86400, 172800))]
        rows[0]["observed_at"] = NOW
        w = summarize(rows)["scopes"][0]["windows"]
        self.assertEqual([w[k]["signals"] for k in ("1h", "6h", "24h")], [3, 5, 6])
        self.assertEqual(w["1h"]["novelty"]["prior_signals"], 1)
        self.assertEqual(w["24h"]["novelty"]["prior_signals"], 1)

    def test_novelty_not_hype(self):
        rows = [signal(1, text="old", hype_score=100), signal(2, text="old", published_at=NOW-4000),
                signal(3, text="new", hype_score=None)]
        w = window(rows)
        self.assertEqual(w["novelty"]["ratio"], .5)
        self.assertEqual(w["hype"]["unknown_count"], 1)
        self.assertEqual(w["hype"]["maximum_supplied"], 100)

    def test_unknown_published_never_observation_substitute(self):
        s = summarize([signal(published_at=None)])["scopes"][0]
        self.assertEqual(s["current_members"], 1)
        self.assertEqual(s["unknown_publication_signals"], 1)
        self.assertEqual(s["windows"]["24h"]["signals"], 0)

    def test_current_revision_not_inflated(self):
        old = signal(text="before")
        edited = signal(text="after", revision=2, status="edited", observed_at=NOW)
        late = dict(old, observed_at=NOW)
        x = summarize([old, edited, late, edited])
        w = x["scopes"][0]["windows"]["1h"]
        self.assertEqual(w["signals"], 1)
        self.assertEqual(w["current_member_keys"][0]["revision"], 2)
        self.assertEqual(x["diagnostics"]["older_revision_rows"], 2)
        self.assertEqual(x["diagnostics"]["same_revision_replays"], 1)

    def test_tombstone_blocks_stale_and_unsupported_restore(self):
        old = signal()
        tombstone = signal(revision=2, status="deleted", text=None, hype_score=None, evidence_refs=[])
        self.assertEqual(summarize([tombstone, old])["scopes"], [])
        restore = signal(revision=3)
        x = summarize([old, tombstone, restore])
        self.assertEqual(x["scopes"], [])
        self.assertEqual(x["diagnostics"]["unsupported_restorations"], 1)

    def test_conflicting_current_revision(self):
        x = summarize([signal(), signal(text="conflict")])
        self.assertEqual(x["scopes"], [])
        self.assertEqual(x["diagnostics"]["conflicting_current_members"], 1)

    def test_future_revision_does_not_mask_current(self):
        x = summarize([signal(), signal(revision=2, observed_at=NOW+1)])
        self.assertEqual(x["scopes"][0]["windows"]["1h"]["current_member_keys"][0]["revision"], 1)

    def test_exact_reobservation_order(self):
        s = signal()
        replay = dict(s, observed_at=NOW)
        self.assertEqual(summarize([s,replay]), summarize([replay,s]))

    def test_engagement_measurement_zero_not_null(self):
        s1, s2, s3 = signal(1), signal(2), signal(3)
        w = window([s1,s2,s3], [engagement(s1, views=0), engagement(s2,reactions=7)])
        self.assertEqual(w["engagement"]["views"], {"known_count": 1, "unknown_count": 2, "sum_measured": 0})
        self.assertEqual(w["engagement"]["reactions"]["sum_measured"], 7)
        self.assertIsNone(w["engagement"]["comments"]["sum_measured"])
        self.assertEqual(w["engagement"]["missing_snapshots"], 1)

    def test_latest_engagement_replaces_old_not_sum(self):
        s = signal()
        old = engagement(s, observed_at=NOW-1, views=100)
        fresh = engagement(s, views=None)
        w = window([s], [old,fresh, fresh])
        self.assertIsNone(w["engagement"]["views"]["sum_measured"])

    def test_stale_and_future_engagement(self):
        s = signal(revision=2)
        x = summarize([s], [engagement(signal(), views=5), engagement(s, observed_at=NOW+1), engagement(s, observed_at=NOW-2)])
        self.assertEqual(x["diagnostics"]["noncurrent_engagement"], 1)
        self.assertEqual(x["diagnostics"]["future_engagement"], 1)
        self.assertEqual(x["diagnostics"]["pre_revision_engagement"], 1)
        self.assertIsNone(x["scopes"][0]["windows"]["1h"]["engagement"]["views"]["sum_measured"])

    def test_conflicting_engagement_same_time(self):
        s = signal()
        x = summarize([s], [engagement(s, views=8), engagement(s, views=9)])
        self.assertEqual(x["diagnostics"]["conflicting_engagement"], 1)
        self.assertIsNone(x["scopes"][0]["windows"]["1h"]["engagement"]["views"]["sum_measured"])

    def test_replay_determinism(self):
        rows = [signal(i, f"fixture.channel{i%3}") for i in range(8)]
        eng = [engagement(r, views=i) for i,r in enumerate(rows)]
        expected = json.dumps(summarize(rows,eng),sort_keys=True)
        rng=random.Random(42)
        for _ in range(5):
            rng.shuffle(rows)
            rng.shuffle(eng)
            self.assertEqual(json.dumps(summarize(rows,eng),sort_keys=True), expected)

    def test_bad_rows_no_effect(self):
        rows=[signal(revision=True),signal(modality=[]),signal(server={"world":"realm","key":"x"}),
              signal(evidence_refs=["evd:test","evd:test"]),signal(published_at=NOW+1),
              signal(status="deleted")]
        x=summarize(rows)
        self.assertEqual(x["diagnostics"]["invalid_signals"],6)
        self.assertEqual(x["scopes"],[])

    def test_bounded_sample_explicit(self):
        x=summarize([signal()])
        self.assertFalse(x["sample"]["complete_declared"])
        self.assertTrue(summarize([signal()], sample_complete=True)["sample"]["complete_declared"])
        self.assertFalse(x["publication_ready"])
        with self.assertRaises(ValueError):
            summarize([signal()] * 20001)

    def test_same_channel_not_threshold(self):
        s=summarize([signal(i) for i in range(10)])["scopes"][0]
        self.assertFalse(s["watch"])

    def test_contract_schema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema optional")
        base=Path(os.getenv("SIGNAL_CONTRACT_DIR", Path(__file__).resolve().parents[2]/"contracts"))
        for name,row in (("signal_v1.schema.json", signal()),("signal_engagement_v1.schema.json",engagement(signal()))):
            jsonschema.validate(row,json.loads((base/name).read_text()))

if __name__ == "__main__":
    unittest.main()
