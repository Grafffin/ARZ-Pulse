import sqlite3,types,unittest
from ops import tg_adaptive_policy as p
NOW=1798182600
class Policy(unittest.TestCase):
    def test_tiers(self):
        self.assertEqual(p.tier(p.SourceQuality(False,official=True),NOW),"excluded")
        self.assertEqual(p.tier(p.SourceQuality(True,official=True),NOW),"high")
        self.assertEqual(p.tier(p.SourceQuality(True,editorial_value=2,confirmed_original_leads_7d=2),NOW),"high")
        self.assertEqual(p.tier(p.SourceQuality(True,editorial_value=2,posts_7d=1),NOW),"low")
        self.assertEqual(p.tier(p.SourceQuality(True,posts_7d=0),NOW),"dormant")
        self.assertEqual(p.tier(p.SourceQuality(True),NOW),"medium")
    def test_due_jitter(self):
        q=p.SourceQuality(True,official=True)
        self.assertGreaterEqual(p.due_at(q,NOW,"a",NOW),NOW+15*60)
        self.assertEqual(p.due_at(q,NOW,"a",NOW),p.due_at(q,NOW,"a",NOW))
        self.assertIsNone(p.due_at(p.SourceQuality(False),NOW,"p",NOW))
        self.assertEqual(p.due_at(q,NOW,"a",NOW,True),NOW+30)
    def test_membership_watchdog(self):
        a=p.SourceQuality(True,official=True,subscribed=True)
        b=p.SourceQuality(True,official=True,subscribed=False)
        u=p.SourceQuality(True,official=True)
        self.assertGreater(p.due_at(a,NOW,"a",NOW),p.due_at(b,NOW,"a",NOW))
        self.assertEqual(p.due_at(b,NOW,"a",NOW),p.due_at(u,NOW,"a",NOW))
    def test_gradual_comments_and_partial(self):
        kw=dict(verified_public_channel=True,verified_public_discussion=True,source_tier="medium",published_at=NOW-600,now=NOW,first_known_reply_count=0)
        for n in (1,2):
            self.assertFalse(p.comment_due(**kw,previous={"observed_at":NOW-1,"replies":n-1},current={"observed_at":NOW,"replies":n}))
        self.assertTrue(p.comment_due(**kw,previous={"observed_at":NOW-1,"replies":2},current={"observed_at":NOW,"replies":3}))
        self.assertTrue(p.comment_due(**kw,previous=None,current={"observed_at":NOW,"replies":1},exploration_slot=True))
        self.assertTrue(p.comment_due(**kw,previous=None,current={"observed_at":NOW,"replies":None},scan_in_progress=True))
        self.assertFalse(p.comment_due(**dict(kw,first_known_reply_count=None),previous=None,current={"observed_at":NOW,"replies":1}))
    def test_priority(self):
        jobs=[dict(kind="history",due=NOW-100,stable_key="a"),dict(kind="live_high",due=NOW,stable_key="b")]
        self.assertEqual(p.next_job(jobs,NOW)["kind"],"live_high")
    def test_persisted_floodwait(self):
        c=sqlite3.connect(":memory:");p.init_budget(c)
        self.assertTrue(p.reserve(c,NOW)["allowed"])
        self.assertFalse(p.reserve(c,NOW+1)["allowed"])
        p.record_floodwait(c,NOW+5,32991);p.init_budget(c)
        r=p.reserve(c,NOW+500);self.assertEqual(r["reason"],"floodwait")
        self.assertEqual(r["retry_at"],NOW+5+32991+5)
        self.assertTrue(p.reserve(c,r["retry_at"])["allowed"])
        c.close()
    def test_rate_and_clock(self):
        c=sqlite3.connect(":memory:");p.init_budget(c)
        for i in range(6):self.assertTrue(p.reserve(c,NOW+i*8)["allowed"])
        self.assertFalse(p.reserve(c,NOW+48)["allowed"])
        self.assertEqual(p.reserve(c,NOW-1)["reason"],"clock_backwards")
        self.assertTrue(p.reserve(c,NOW+60)["allowed"])
        c.close()
    def test_nullable_metrics(self):
        m=types.SimpleNamespace(views=123,forwards=0,replies=types.SimpleNamespace(replies=2),reactions=types.SimpleNamespace(results=[types.SimpleNamespace(count=3)]))
        a=p.measure(m,NOW);b=p.measure(types.SimpleNamespace(views=130),NOW+60)
        self.assertEqual(a["reactions"],3);self.assertEqual(a["forwards"],0)
        self.assertEqual(p.metric_delta(a,b),{"views":7,"forwards":None,"replies":None,"reactions":None})
        self.assertIsNone(p.metric_delta(a,a))
        self.assertEqual(p.next_snapshot(NOW,NOW,{1},"high"),NOW+3600)
    def test_comments_gate(self):
        a={"observed_at":NOW-60,"replies":3};b={"observed_at":NOW,"replies":5}
        kw=dict(verified_public_channel=True,verified_public_discussion=True,source_tier="high",published_at=NOW-600,now=NOW,previous=a,current=b)
        self.assertTrue(p.comment_due(**kw))
        self.assertFalse(p.comment_due(**dict(kw,verified_public_discussion=False)))
        self.assertFalse(p.comment_due(**dict(kw,source_tier="low")))
    def test_comment_leads(self):
        kw=dict(channel_handle="public_news",post_id=1,discussion_handle="public_discussion",comment_id=2,published_at=NOW,verified_public_channel=True,verified_public_discussion=True)
        a=p.comment_lead(**kw,text="На сервере сегодня исправили выдачу предметов.")
        self.assertFalse(a["verified_fact"]);self.assertIsNone(a["author_id"])
        self.assertIsNone(p.comment_lead(**kw,text="исправили; номер телефона 12345678901"))
        self.assertIsNone(p.comment_lead(**dict(kw,verified_public_discussion=False),text="фикс"))
        self.assertIsNone(p.comment_lead(**kw,text="привет всем"))
if __name__=="__main__":unittest.main()
