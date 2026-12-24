import runpy,tempfile,unittest,copy
from cases.brief.drafts import build,still_valid
from cases.brief.observed import read_complaint_dto
from cases.brief.dependencies import digest
from radar_v1.rules.official import official_story
from radar_v1.rules.auction import auction_rounds
f=runpy.run_path("tests/replay/test_official_auction_rules.py");N=f["N"];notice=f["notice"];bid=f["bid"]
B=runpy.run_path("tests/performance/bench_history.py")
def tokens(rows):return {r["source_ref"]:r["digest"] for r in rows}
class Drafts(unittest.TestCase):
    def test_event_condition_revision_and_date(self):
        rows=[notice(1,"announcement",start=N-10,level={"op":">=","value":3}),notice(2,"started")]
        a=official_story(rows,now=N)[0];t=tokens(rows)
        x=build("official",a,tokens=t)
        self.assertIn("не ниже 3",x["sentences"][1]["text"]);self.assertEqual(x["sentences"][1]["refs"],[rows[0]["source_ref"]])
        rows.append(notice(3,"correction",level={"op":">","value":3}));b=official_story(rows,now=N)[0]
        self.assertFalse(still_valid(x,"official",b,tokens=tokens(rows)))
        self.assertIn("выше 3",build("official",b,tokens=tokens(rows))["sentences"][1]["text"])
    def test_auction_not_owner_and_conflict(self):
        rows=[bid(1,"opening",amount=20,start=N-100,end=N-1,step=1),bid(2,"bid",amount=80,bid_id="b"),bid(3,"result",amount=80,winner_game_ref="fixture:game-id")]
        a=auction_rounds(rows,now=N)[0];x=build("auction",a,tokens=tokens(rows))
        self.assertIn("80 VC$",x["sentences"][1]["text"]);self.assertIn("не подтверждены",x["sentences"][2]["text"])
        bad=copy.deepcopy(a);bad["currency"]="$"
        self.assertRaises(ValueError,build,"auction",bad,tokens=tokens(rows))
        bad=copy.deepcopy(a);bad["state"]="conflict"
        self.assertEqual(build("auction",bad,tokens=tokens(rows))["sentences"],[])
        self.assertFalse(still_valid(x,"auction",a,tokens={rows[0]["source_ref"]:rows[0]["digest"]}))
    def test_complaint_actual_current_and_conflict(self):
        with tempfile.TemporaryDirectory() as root:
            m=B["fixture_app"](root);now=B["NOW"];eid="forum:9000"
            try:
                B["setup"](m,1,10)
                def view():
                    with m.db() as c:
                        rev=c.execute("SELECT revision FROM editorial_events WHERE event_id=?",(eid,)).fetchone()[0]
                        c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
                        return read_complaint_dto(m,c,eid,rev,now)
                card=view();x=build("complaint",card)
                self.assertTrue(x["sentences"]);self.assertTrue(all(f["modality"]=="attributed_statement" for f in x["sentences"]))
                with m.db() as c:
                    payload=dict(text_content="Жалоба отклонена.",html_content="<p>Жалоба принята.</p>",create_date=now-991)
                    token=m.knowledge_forum_ingest(c,"forum_thread","9000","910009",1,"reply_statement",payload,now)
                    m.forum_case_reply_store(c,token,payload,"same","conflicting_labels",now);m.editorial_mark_post(c,"forum_thread","9000",now)
                m.editorial_reconcile(now);y=view()
                self.assertFalse(still_valid(x,"complaint",y));self.assertEqual(build("complaint",y)["state"],"blocked")
                self.assertEqual(build("complaint",y)["sentences"],[])
            finally:m.c.close()
if __name__=="__main__":unittest.main()
