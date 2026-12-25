import unittest
from ops.weekly_replay_diagnose import video_id,observation,fresh,structured_match,diagnose
class Replay(unittest.TestCase):
    def test_video_forms(self):
        for u in ("https://youtu.be/abcdefghijk?t=20","https://www.youtube.com/watch?v=abcdefghijk","https://youtube.com/shorts/abcdefghijk","https://youtube.com/live/abcdefghijk"):
            self.assertEqual(video_id(u),"abcdefghijk")
        for u in ("https://youtube.com.evil.test/watch?v=abcdefghijk","https://youtube.com:bad/watch?v=abcdefghijk","https://youtube.com/watch?v=abcdefghijk&v=12345678901","https://user@youtube.com/watch?v=abcdefghijk"):
            self.assertIsNone(video_id(u))
    def test_time_quality(self):
        self.assertEqual(observation(dict(observed_by_ts=10,retained_kind="archive"),20),"archive_proxy_before")
        self.assertEqual(observation(dict(observed_by_ts=10,retained_kind="external_metadata"),20),"observed_before")
        self.assertEqual(observation(dict(observed_by_ts=10,retained_kind="hot"),20),"unknown")
        self.assertFalse(fresh(dict(published_ts=10,date_precision="exact"),1000000))
    def test_structured(self):
        a={"excerpt":"Открытие сервера Казань в 18:00"}
        b={"excerpt":"Открываем сервер Казань в 18-00","shared_terms":["казань","18","00"]}
        self.assertEqual(structured_match(a,b)["family"],"server_open")
        self.assertIsNone(structured_match(a,dict(b,excerpt="Встречаемся в Казани в 18:00")))
        self.assertIsNone(structured_match(a,dict(b,shared_terms=["18","00"])))
    def test_direct_late_lexical_not_fact(self):
        base=dict(benchmark_url="sample",published_ts=500000,own_retained_kind="archive",excerpt="Открытие сервера Казань в 18:00")
        direct=dict(source_url="v",observed_by_ts=500001,retained_kind="external_metadata")
        lex=dict(source_url="t",published_ts=490000,date_precision="exact",observed_by_ts=495000,retained_kind="archive",excerpt="Открываем сервер Казань в 18-00",shared_terms=["казань","18"])
        r=diagnose({"cases":[dict(base,exact_nonbenchmark_citations=[direct],lexical_candidates=[lex])]})
        self.assertEqual(r["exact_timing_cases"],{"observed_late_or_same":1})
        self.assertNotIn("exact_observed_before_cases",r["counts"])
        self.assertEqual(r["potential_pre_leads"][0]["lead_candidates"][0]["timing"],"archive_proxy_before")
        self.assertFalse(r["publication_ready"])
if __name__=="__main__":unittest.main()
