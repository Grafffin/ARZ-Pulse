"""Actual observed draft contracts + independent typed negative fixtures."""
import copy,runpy,tempfile,unittest,hashlib
from cases.brief.dependencies import digest,dependency_map
from cases.brief.observed import _card,_fact,read_complaint_dto
from cases.brief.observed_drafts import build_observed_draft,observed_dependency_map,still_valid
from editorial_ui.draft_render import draft_html
N=1798104600;TOKEN="a"*64;T2="b"*64
F=runpy.run_path("tests/performance/bench_history.py")
DATE="2026-12-24";POST="2026-12-24T11:00:00+00:00";URL="https://forum.arizona-rp.com/threads/77/post-1";HELP="https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456-fixture";TG="https://t.me/arizona_rpcom/77"
def fact(i,section,text,*,url=URL,token=TOKEN,stamp=POST,kind="source_post_date"):
 return _fact(hashlib.sha256(str(i).encode()).hexdigest()[:24],section,text,url,token,stamp,kind)
def card(kind,facts,conflicts=None,now=N):
 key="forum:77" if kind=="auction" else "official:123456" if kind=="official_update" else "a"*32
 rev=1 if kind!="official_story" else "c"*64
 return _card(key,rev,kind,facts,["authority_unverified"],conflicts or [],now)
def make(c):return build_observed_draft(c,observed_dependency_map(c))
def reseal(c):c["digest"]=digest({k:v for k,v in c.items() if k!="digest"});return c
class ObservedDraft(unittest.TestCase):
 def test_auction_roles_and_unknown_currency(self):
  fs=[fact(1,"opening","В первом посте указана начальная ставка: 1 000 000 VC$"),fact(2,"result","В тексте поста назван победитель Fixture_Player; указана ставка 29 000 000 000 $ (тип валюты не указан)",url=URL[:-1]+"2",token=T2)]
  c=card("auction",fs);d=make(c);self.assertEqual(d["state"],"research_summary")
  self.assertEqual([x["modality"] for x in d["sentences"]],["reported_start_price","reported_winner_not_transfer","reported_result_amount_not_payment"])
  self.assertIn("тип валюты не указан",d["sentences"][2]["text"]);self.assertIn("ownership_not_inferred",d["missing"])
  self.assertEqual(d["sentences"][2]["refs"],[fs[1]["ref"]]);self.assertEqual(d["sentences"][2]["source_url"],fs[1]["source_url"])
  self.assertFalse(d["publication_ready"]);self.assertFalse(d["independent_confirmation"])
  h=draft_html(d);self.assertIn("Точное свидетельство",h);self.assertIn("не подтверждённая оплата",h)
 def test_auction_schedule_and_round(self):
  c=card("auction",[fact(1,"opening","В первом посте окончание: 2026-12-25 15:10+04:00 (время указано источником)"),fact(2,"opening","В первом посте игровой объект: бизнес №123"),fact(3,"opening","В первом посте указан раунд №2")])
  d=make(c);self.assertEqual([s["modality"] for s in d["sentences"]],["reported_opening_schedule_not_final","reported_game_object_not_ownership","reported_round_not_verified"])
  c=card("auction",[fact(1,"opening","В первом посте окончание: 2026-12-25 15:10+23:00 (время указано источником)")])
  self.assertEqual(make(c)["state"],"watch")
 def test_official_upper_bound_and_effective_date(self):
  fs=[fact(1,"date","В официальной карточке указана дата доступности: "+DATE,url=HELP,stamp=DATE,kind="explicit_effective_date"),fact(2,"changes","Официальная карточка упоминает повышение; тема: SIM-аукцион, Item Market. В том же фрагменте указано до 10 000 000 000 VC$. В том же фрагменте указано 5 %.",url=HELP,stamp=DATE,kind="explicit_effective_date")]
  d=make(card("official_update",fs));self.assertEqual(len(d["sentences"]),4)
  self.assertEqual(d["sentences"][0]["modality"],"reported_effective_date_not_publication")
  self.assertEqual(d["sentences"][2]["modality"],"mentioned_upper_bound_not_assigned")
  self.assertEqual(d["sentences"][3]["modality"],"mentioned_numeric_not_assigned")
  self.assertTrue(all(x["refs"]==[fs[1]["ref"]] for x in d["sentences"][1:]))
 def test_story_modality_preserved(self):
  fs=[fact(1,"announced_start_date","В официальном посте указана дата начала: "+DATE,url=TG),fact(2,"bonus_rule","В официальном посте указан множитель ×3; условия: возраст аккаунта больше дней: 2, упомянутый срок неактивности, дней: 7, уровень от: 3",url=TG),fact(3,"channel_promo_teaser_level","В официальном посте обещан промокод за уровень канала: 3; выдача не подтверждена.",url=TG),fact(4,"reward_vehicle_mentioned","В официальном посте упомянута награда: Opel Kadett; получение не подтверждено.",url=TG)]
  d=make(card("official_story",fs))
  self.assertEqual(len(d["sentences"]),4);self.assertIn("event_execution_not_verified",d["missing"])
  self.assertEqual(d["sentences"][1]["modality"],"announced_conditions_not_entitlement")
  self.assertTrue(all("получил" not in x["text"] for x in d["sentences"]))
 def test_no_unrecognized_prose_or_fake_number(self):
  cases=[
   ("auction",fact(1,"result","В тексте поста назван победитель Fixture_Player; указана ставка 12.34 VC$")),
   ("auction",fact(1,"result","Игрок Fixture_Player стал владельцем имущества")),
   ("official_update",fact(1,"date","В официальной карточке указана дата доступности: 2026-12-25",url=HELP,stamp=DATE,kind="explicit_effective_date")),
   ("official_update",fact(1,"changes","Официальная карточка упоминает повышение; тема: SIM-аукцион. В том же фрагменте указано 12.34 VC$.",url=HELP,stamp=DATE,kind="explicit_effective_date")),
   ("official_story",fact(1,"bonus_rule","В официальном посте указан множитель ×3; условия: уровень от: 3, уровень от: 5",url=TG)),
   ("official_story",fact(1,"bonus_rule","В официальном посте указан множитель ×3; условия: уровень от: 3, ",url=TG))]
  for kind,f in cases:
   with self.subTest(kind=kind,text=f["attributed_text"]):
    d=make(card(kind,[f]));self.assertEqual(d["sentences"],[]);self.assertEqual(d["state"],"watch");self.assertIn("unsupported_current_statement",d["missing"])
 def test_stale_dependency_and_display_clock(self):
  a=card("auction",[fact(1,"opening","В первом посте указана начальная ставка: 1 000 VC$")]);deps=observed_dependency_map(a);d=build_observed_draft(a,deps)
  display=copy.deepcopy(a);display["as_of"]+=1;reseal(display)
  self.assertTrue(still_valid(d,display,observed_dependency_map(display)))
  b=card("auction",[fact(1,"opening","В первом посте указана начальная ставка: 2 000 VC$",token=T2)])
  self.assertFalse(still_valid(d,b,observed_dependency_map(b)))
  with self.assertRaises(ValueError):build_observed_draft(b,deps)
 def test_source_and_timeline_bound(self):
  a=card("auction",[fact(1,"opening","В первом посте указана начальная ставка: 1 000 VC$")])
  b=copy.deepcopy(a);b["timeline"][0]["refs"]=[];reseal(b)
  with self.assertRaises(ValueError):observed_dependency_map(b)
  b=copy.deepcopy(a);b["facts"][0]["source_url"]="https://forum.arizona-rp.com/threads/78/post-1";b["timeline"][0]["source_url"]=b["facts"][0]["source_url"];reseal(b)
  with self.assertRaises(ValueError):observed_dependency_map(b)
  b=card("auction",[fact(1,"opening","В первом посте указана начальная ставка: 1 000 VC$"),fact(2,"result","В тексте поста назван победитель Fixture_Player; указана ставка 2 000 VC$",url=URL[:-1]+"2")])
  with self.assertRaises(ValueError):observed_dependency_map(b)
 def test_conflict_and_bounded_group_balance(self):
  f=fact(1,"result","В тексте поста назван победитель Fixture_Player; указана ставка 2 000 VC$")
  d=make(card("auction",[f],[dict(kind="conflict",refs=[f["ref"]])]))
  self.assertEqual(d["state"],"blocked");self.assertEqual(d["sentences"],[]);self.assertIn("resolve_current_source_conflict",d["missing"])
  fs=[fact(i,"opening","В первом посте указана начальная ставка: "+str(i+1)+" VC$") for i in range(1,30)]+[f]
  fs[-1]["ref"]=hashlib.sha256(b"result").hexdigest()[:24]
  d=make(card("auction",fs));self.assertLessEqual(len(d["sentences"]),24);self.assertGreater(d["omitted_facts"],0);self.assertIn("result",{s["group"] for s in d["sentences"]})
 def test_actual_complaint_conflict_withdrawal(self):
  with tempfile.TemporaryDirectory() as root:
   m=F["fixture_app"](root);now=F["NOW"];F["setup"](m,1,10)
   try:
    def view():
     with m.db() as c:
      rev=c.execute("SELECT revision FROM editorial_events WHERE event_id='forum:9000'").fetchone()[0];c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
      return read_complaint_dto(m,c,"forum:9000",rev,now)
    c=view();deps=dependency_map(c);draft=build_observed_draft(c,deps)
    self.assertTrue(draft["sentences"]);self.assertTrue(all(x["modality"]!="verified" for x in draft["sentences"]))
    with m.db() as con:
     payload=dict(text_content="Жалоба отклонена.",html_content="<p>Жалоба принята.</p>",create_date=now-991)
     token=m.knowledge_forum_ingest(con,"forum_thread","9000","910009",1,"reply_statement",payload,now)
     m.forum_case_reply_store(con,token,payload,"same","conflicting_labels",now);m.editorial_mark_post(con,"forum_thread","9000",now)
    m.editorial_reconcile(now);d=view();self.assertEqual(d["state"],"conflict_review")
    blocked=build_observed_draft(d,dependency_map(d));self.assertEqual(blocked["sentences"],[]);self.assertFalse(still_valid(draft,d,dependency_map(d)))
    with m.db() as con:con.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
    self.assertIsNone(view())
   finally:m.c.close()
if __name__=="__main__":unittest.main()
