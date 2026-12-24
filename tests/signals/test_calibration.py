import copy
import hashlib
import unittest
from signals.calibration import calibrate,youtube_snapshot,telegram_snapshot

NOW=3_000_000
SRC="tg.fixture"

def signal(id,age,source=SRC,rev=1,status="active",text=None):
    pub=NOW-age
    return dict(schema_version="signal.v1",source_id=source,message_id=str(id),revision=rev,status=status,
                published_at=pub,observed_at=pub,server=None,origin_group=None,
                text_hash=hashlib.sha256((text or str(id)).encode()).hexdigest() if status!="deleted" else None,
                evidence_refs=[] if status=="deleted" else ["evd:fixture"],hype_score=None,modality="reported")

def snapshot(s,age,value=None,reactions=None,comments=None):
    return dict(schema_version="signal.engagement.v1",member={k:s[k] for k in ("source_id","message_id","revision")},
                observed_at=s["published_at"]+age,views=value,reactions=reactions,comments=comments)

class TestCalibration(unittest.TestCase):
    def fixture(self):
        old=[signal(i,86400*2+i*60) for i in range(1,6)]
        fresh=signal(100,600)
        snaps=[snapshot(s,500,v) for s,v in zip(old,(10,20,30,40,50))]
        return old+[fresh],snaps,fresh

    def test_median_age_match(self):
        rows,snaps,fresh=self.fixture()
        r=calibrate(rows,snaps+[snapshot(fresh,500,90)],now=NOW)
        m=r["members"][0]
        self.assertEqual(m["metrics"]["views"]["median"],30)
        self.assertEqual(m["metrics"]["views"]["ratio"],3)
        self.assertEqual(m["engagement_percentile"],100)
        self.assertIsNone(m["confidence_score"]);self.assertFalse(m["publication_ready"])
        self.assertIsNone(m["metrics"]["comments"]["value"])

    def test_small_channel_relative_interest(self):
        rows,snaps,fresh=self.fixture()
        large=[signal(i,86400*3+i*60,"tg.large") for i in range(1,6)]
        other=signal(101,500,"tg.large")
        ss=[snapshot(s,500,n) for s,n in zip(large,(10000,20000,30000,40000,50000))]
        out=calibrate(rows+large+[other],snaps+ss+[snapshot(fresh,500,90),snapshot(other,500,30000)],now=NOW)["members"]
        scores={x["member"]["source_id"]:x["engagement_percentile"] for x in out}
        self.assertGreater(scores[SRC],scores["tg.large"])

    def test_age_mismatch_not_zero(self):
        rows,snaps,fresh=self.fixture()
        snaps=[dict(s,observed_at=s["observed_at"]+10000) for s in snaps]
        m=calibrate(rows,snaps+[snapshot(fresh,500,90)],now=NOW)["members"][0]
        self.assertIsNone(m["engagement_percentile"])
        self.assertEqual(m["metrics"]["views"]["baseline_n"],0)

    def test_zero_missing_and_baseline_zero(self):
        rows,snaps,fresh=self.fixture()
        ss=[dict(s,views=0) for s in snaps]
        m=calibrate(rows,ss+[snapshot(fresh,500,0)],now=NOW)["members"][0]
        self.assertEqual(m["metrics"]["views"]["median"],0)
        self.assertIsNone(m["metrics"]["views"]["ratio"])
        self.assertEqual(m["engagement_percentile"],50)
        self.assertIsNone(calibrate(rows,ss+[snapshot(fresh,500)],now=NOW)["members"][0]["engagement_percentile"])

    def test_duplicates_and_missing_baseline(self):
        rows,snaps,fresh=self.fixture()
        rows=[dict(s,text_hash="a"*64) if s!=fresh else s for s in rows]
        m=calibrate(rows,snaps+[snapshot(fresh,500,90)]*3,now=NOW)["members"][0]
        self.assertEqual(m["metrics"]["views"]["baseline_n"],1)
        self.assertIsNone(m["engagement_percentile"])

    def test_latest_conflict_not_fallback(self):
        rows,snaps,fresh=self.fixture()
        ss=[snapshot(fresh,200,90),snapshot(fresh,500,80),snapshot(fresh,500,70)]
        m=calibrate(rows,snaps+ss,now=NOW)["members"][0]
        self.assertTrue(m["sample_conflict"]);self.assertIsNone(m["engagement_percentile"])
        self.assertEqual(calibrate(rows,list(reversed(snaps+ss)),now=NOW)["members"],calibrate(rows,snaps+ss,now=NOW)["members"])

    def test_edited_and_deleted(self):
        rows,snaps,fresh=self.fixture()
        newer=dict(fresh,revision=2,status="edited",observed_at=NOW-100)
        m=calibrate(rows+[newer],snaps+[snapshot(fresh,500,90)],now=NOW)["members"][0]
        self.assertIsNone(m["engagement_percentile"])
        self.assertEqual(calibrate(rows+[dict(newer,status="deleted",text_hash=None,evidence_refs=[])],snaps,now=NOW)["members"],[])

    def test_future_and_unknown_age(self):
        rows,snaps,fresh=self.fixture()
        m=calibrate(rows,snaps+[snapshot(fresh,500,90),snapshot(fresh,900,1000)],now=NOW)["members"][0]
        self.assertEqual(m["metrics"]["views"]["value"],90)
        unknown=dict(fresh,published_at=None)
        self.assertEqual(calibrate(rows[:-1]+[unknown],snaps,now=NOW)["members"],[])

    def test_provider_aggregate_guard(self):
        m=dict(source_id=SRC,message_id="1",revision=1)
        self.assertIsNone(youtube_snapshot(m,NOW,{"viewCount":"5"},public_source=False,exact_revision=True))
        y=youtube_snapshot(m,NOW,{"viewCount":"0","likeCount":"23","commentCount":True},public_source=True,exact_revision=True)
        self.assertEqual((y["views"],y["reactions"],y["comments"]),(0,23,None))
        t=telegram_snapshot(m,NOW,public_source=True,exact_revision=True,views=12,reaction_counts=[],reactions_complete=True,comment_count=0,comments_observed=True)
        self.assertEqual((t["views"],t["reactions"],t["comments"]),(12,0,0))
        t=telegram_snapshot(m,NOW,public_source=True,exact_revision=True,views=12,reaction_counts=[1,2],comment_count=7)
        self.assertEqual((t["reactions"],t["comments"]),(None,None))
        self.assertIsNone(telegram_snapshot(m,NOW,public_source=True,exact_revision=False))

    def test_minimum_sample_and_stable_replay(self):
        rows,snaps,fresh=self.fixture()
        snaps.append(snapshot(fresh,500,90))
        self.assertEqual(calibrate(rows,snaps,now=NOW),calibrate(list(reversed(rows)),list(reversed(snaps)),now=NOW))
        self.assertIsNone(calibrate(rows,snaps,now=NOW,min_samples=6)["members"][0]["engagement_percentile"])

if __name__=="__main__":unittest.main()
