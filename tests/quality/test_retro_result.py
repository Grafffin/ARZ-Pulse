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
    def test_accept_stop_before_first_request_and_on_last_request(self):
        stopped = doc(provider_cooldown=1)
        stopped["requests"] = 0
        summary = summarize(stopped)
        self.assertIsNone(summary["replay_coverage"])
        self.assertIsNone(summary["cohort_yield"]["v8"])
        self.assertEqual(summary["excluded"], {"provider_cooldown": 1})
        self.assertEqual(summarize(doc(paired=39, auth=1))["excluded"], {"auth": 1})

    def test_reject_impossible_stops(self):
        for totals in (
            {"paired": 38, "rate_limit": 2},
            {"paired": 38, "auth": 1, "network_or_schema": 1},
            {"paired": 39, "rate_limit": 1, "provider_cooldown": 1},
            {"paired": 40, "time_limit": 1},
        ):
            with self.subTest(totals=totals), self.assertRaisesRegex(ValueError, "inconsistent_stop_reason"):
                summarize(doc(**totals))

    def test_reject_impossible_candidate_totals(self):
        for version in ("v7", "v8"):
            for positive, count, conflicts in ((0, 1, 0), (1, 49, 0), (1, 2, 2), (3, 4, 2)):
                with self.subTest(version=version, positive=positive, count=count, conflicts=conflicts):
                    totals = {f"{version}_any": positive, f"{version}_only": positive,
                              f"{version}_count": count, f"{version}_conflict": conflicts}
                    with self.assertRaisesRegex(ValueError, "inconsistent_extraction"):
                        summarize(doc(paired=40, **totals))

    def test_accept_candidate_limits_and_unmatched_diagnostics(self):
        summary = summarize(doc(paired=40, v7_any=1, v7_only=1, v7_count=48, v7_conflict=1,
                                v8_disagreement=1, v8_correction=1))
        self.assertEqual(summary["paired_outcomes"], {"both": 0, "v7_only": 1, "v8_only": 0, "neither": 39})
        self.assertEqual(summary["checks"]["v8_disagreement"], 1)
        self.assertEqual(summary["checks"]["v8_correction"], 1)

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

    def test_versioned_content_exclusions(self):
        legacy=doc(paired=39,content_changed_or_unknown=1)
        with self.assertRaises(ValueError):summarize(legacy)
        result=dict(legacy,method="forum_retro_v2")
        report=parse_log(json.dumps(result))
        self.assertEqual(report["method"],"forum_retro_comparison_v2")
        self.assertEqual(report["paired"],39)
        self.assertEqual(report["excluded"],{"content_changed_or_unknown":1})
        with self.assertRaises(ValueError):parse_log(json.dumps(doc(paired=40))+"\n"+json.dumps(result))

    def test_pre_request_skips_are_not_requests(self):
        d=dict(doc(paired=10,stale_before_request=30),method="forum_retro_v2",requests=10)
        result=summarize(d)
        self.assertEqual(result["replay_coverage"],1)
        self.assertEqual(result["selected_pair_fraction"],.25)
        self.assertEqual(result["excluded"],{"stale_before_request":30})
        for changes in (dict(stale_before_request=31),dict(stale_before_request=29),dict(time_limit=1)):
            with self.assertRaises(ValueError):summarize(dict(d,totals=dict(d["totals"],**changes)))
        with self.assertRaises(ValueError):summarize(dict(d,method="forum_retro_v1"))

    def test_disagreement_requires_review_even_without_extra_candidates(self):
        for field in ("v7_disagreement","v8_disagreement"):
            result=summarize(doc(paired=40,**{field:1}))
            self.assertEqual(result["next_step"],"review_discordant_and_correction_cases")


    def test_header_matches_final_and_blocks_partial_new_run(self):
        final=dict(doc(provider_cooldown=1),requests=0,eligible_in_bounded_pool=77)
        header=dict(method="forum_retro_v1",eligible_in_bounded_pool=77,pool_limit=512,selected=40,window_hours=48)
        summary=parse_log(json.dumps(header)+"\n"+json.dumps(final))
        self.assertEqual(summary["unprocessed_selected"],40)
        self.assertIsNone(summary["replay_coverage"])
        for bad in (dict(header,method="forum_retro_v2"),dict(header,selected=39),
                    dict(header,window_hours=24),dict(header,pool_limit=True)):
            with self.assertRaises(ValueError):
                parse_log(json.dumps(bad)+"\n"+json.dumps(final))
        for tail in (json.dumps(header),'{"method":"forum_retro_v2","requests":'):
            with self.assertRaises(ValueError):
                parse_log(json.dumps(final)+"\n"+tail)

    def test_count_stale_before_vs_after_http(self):
        d=dict(doc(paired=20,stale_before_request=14,stale_revision=6),
               method="forum_retro_v2",requests=26)
        s=summarize(d)
        self.assertEqual(s["pre_request_skips"],14)
        self.assertEqual(s["post_request_exclusions"],6)
        self.assertEqual(s["unprocessed_selected"],0)
        self.assertEqual(s["replay_coverage"],round(20/26,4))
        self.assertEqual(s["selected_pair_fraction"],.5)
