import unittest
from cases.brief.dependencies import digest
from radar_v1.rules.official import official_story
from radar_v1.rules.auction import auction_rounds
N=1798104600
def seal(x):x["digest"]=digest({k:v for k,v in x.items() if k!="digest"});return x
def notice(rev,kind,**kw):
    d=dict(story_id="fixture:event",revision=rev,scope="pc:fixture",kind=kind,date=N-100,start=None,end=None,level=None,changes=[],source_ref="fixture:official"+str(rev),mode="synthetic");d.update(kw);return seal(d)
def bid(rev,kind,**kw):
    d=dict(lot_id="fixture:auction",scope="pc:fixture",round=1,revision=rev,kind=kind,currency="VC$",amount=None,bid_id=None,start=None,end=None,step=None,winner_game_ref=None,source_ref="fixture:auction"+str(rev),mode="synthetic");d.update(kw);return seal(d)

class Rules(unittest.TestCase):
    def test_scenario5_official_conditions(self):
        rows=[notice(1,"teaser"),notice(2,"announcement",start=N-10,end=N+600,level={"op":">=","value":3}),notice(3,"started")]
        x=official_story(rows,now=N,player_level=3)
        self.assertEqual(len(x),1);self.assertEqual(x[0]["state"],"started");self.assertTrue(x[0]["eligible"])
        rows.append(notice(4,"correction",level={"op":">","value":3}))
        y=official_story(rows,now=N,player_level=3)[0];self.assertTrue(y["previous_eligible"]);self.assertFalse(y["eligible"]);self.assertIsNone(y["reminder_key"])
        self.assertFalse(y["reward_issued_verified"])
    def test_teaser_is_not_start(self):
        x=official_story([notice(1,"teaser")],now=N)[0]
        self.assertEqual(x["state"],"teaser");self.assertIsNone(x["start"])
    def test_patchnote_single_parent(self):
        x=official_story([notice(1,"patchnote",changes=[dict(id=str(i),impact=i,source_ref="fixture:change"+str(i)) for i in range(8)])],now=N)
        self.assertEqual(len(x),1);self.assertEqual(len(x[0]["changes"]),4)
    def test_scenario4_auction(self):
        rows=[bid(1,"opening",amount=20_000_000,start=N-100,end=N-1,step=1_000_000),bid(2,"bid",amount=80_000_000,bid_id="b1"),bid(3,"bid",amount=88_000_000,bid_id="b2"),bid(4,"rejected",bid_id="b2"),bid(5,"result",amount=80_000_000,winner_game_ref="fixture:game-id")]
        x=auction_rounds(rows,now=N)[0]
        self.assertEqual((x["result_amount"],x["multiplier"],x["growth_pct"]),(80_000_000,4,300))
        self.assertFalse(x["ownership_verified"]);self.assertEqual(x["rejected_bids"][0]["amount"],88_000_000)
        y=auction_rounds([r for r in rows if r["kind"]!="rejected"],now=N)[0]
        self.assertEqual(y["state"],"conflict");self.assertIsNone(y["result_amount"])
        rows.append(bid(1,"opening",round=2,amount=80_000_000,start=N,end=N+600,step=1_000_000))
        y=auction_rounds(rows,now=N)
        self.assertTrue(y[0]["historical_round"]);self.assertFalse(y[1]["historical_round"]);self.assertIsNotNone(y[1]["reminder_key"])
    def test_replay_dedup_and_currency_conflict(self):
        r=bid(1,"opening",amount=20,start=N-1,end=N+600,step=1)
        self.assertEqual(auction_rounds([r,r],now=N),auction_rounds([r],now=N))
        self.assertEqual(auction_rounds([r,bid(2,"bid",amount=22,bid_id="a",currency="SA$")],now=N)[0]["state"],"conflict")
if __name__=="__main__":unittest.main()
