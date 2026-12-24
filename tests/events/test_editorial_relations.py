import unittest,copy
from test_source_links import record,observation,NOW
from events import EventStore
from events.relations import editorial_relation,RelationLedger
from cases.brief.dependencies import digest

class Relations(unittest.TestCase):
    def test_t12_t25_video_many_topics_never_merges(self):
        a=record("youtube","yt.synthetic","abcdefghijk","https://www.youtube.com/watch?v=abcdefghijk")
        b=record("forum","forum.synthetic","101","https://forum.arizona-rp.com/threads/101/")
        c=record("forum","forum.synthetic","102","https://forum.arizona-rp.com/threads/102/")
        store=EventStore();ledger=RelationLedger()
        for r in (a,b,c):store.ingest(r["signal"],now=NOW)
        for t in (b,c):
            result=editorial_relation(a,t,observation(a,t,"youtube_forum_citation"),now=NOW)
            self.assertEqual(result["relation"]["kind"],"cites");self.assertIsNone(result["merge_args"])
            self.assertTrue(ledger.add(result));self.assertFalse(ledger.add(result))
        self.assertEqual(len(store.events(False)),3);self.assertEqual(len(ledger.edges()),2)
        self.assertEqual(ledger.invalidate("yt.synthetic","abcdefghijk",2),2)
        self.assertEqual(ledger.edges(),{})
    def test_t27_correction_separate_and_reversible(self):
        a=record("telegram","tg.synthetic","16","https://t.me/synthetic_channel/16")
        b=record("telegram","tg.synthetic","15","https://t.me/synthetic_channel/15")
        o=observation(a,b,"telegram_direct_reply")
        p=dict(kind="corrects",source_ref=o["source"],target_ref=o["target"],source_episode="fixture:episode",target_episode="fixture:episode",explicit_link=b["url"],evidence_ref=o["evidence_ref"],mode="synthetic")
        p["digest"]=digest(p)
        r=editorial_relation(a,b,o,now=NOW,proof=p)
        self.assertEqual(r["relation"]["kind"],"corrects");self.assertIsNone(r["merge_args"]);self.assertFalse(r["claim_verified"])
        ledger=RelationLedger();ledger.add(r);k=next(iter(ledger.edges()));self.assertTrue(ledger.remove(k));self.assertEqual(ledger.history()[-1]["action"],"remove")
        p["kind"]="continues";p["digest"]=digest({k:v for k,v in p.items() if k!="digest"})
        self.assertIsNotNone(editorial_relation(a,b,o,now=NOW,proof=p)["merge_args"])
        p["target_episode"]="fixture:other";p["digest"]=digest({k:v for k,v in p.items() if k!="digest"})
        self.assertIsNone(editorial_relation(a,b,o,now=NOW,proof=p)["merge_args"])
    def test_repost_not_confirmation(self):
        a=record("telegram","tg.synthetic","16","https://t.me/synthetic_channel/16",origin="origin.shared")
        b=record("telegram","tg.synthetic","15","https://t.me/synthetic_channel/15",origin="origin.shared")
        r=editorial_relation(a,b,observation(a,b,"repost"),now=NOW)
        self.assertFalse(r["independent_confirmation"]);self.assertIsNone(r["merge_args"])
if __name__=="__main__":unittest.main()
