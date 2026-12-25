"""Actual paired local forum transitions: content changed vs cosmetic edit."""
import base64,copy,json,os,runpy,tempfile,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.brief.observed import read_complaint_dto
from cases.brief.dependencies import dependency_map,digest
from cases.brief.observed_drafts import build_observed_draft
from cases.brief.reply_change import valid_reply_change
from quality.observed_ranking import score_observed,read_observed_ranking
from radar_v1.rules.observed_readiness import read_complaint_readiness
from cases.research.observed_basis import read_current_basis
from cases.research.observed_queue import ObservedQueue
F=runpy.run_path("tests/performance/bench_history.py")
S=runpy.run_path("tests/test_workspace_observed_selection.py")

class ReplyChange(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.m=F["fixture_app"](self.tmp.name);F["setup"](self.m,1,2);self.now=F["NOW"];self.key="forum:9000"
 def tearDown(self):
  self.m.c.close();self.tmp.cleanup()
 def edit(self,text,*,when=None,visible=None,date=None,cross="same",comparison="same_label",post="910001"):
  when=self.now+1 if when is None else when;date=self.now-999 if date is None else date
  m=self.m;data=dict(text_content=text,html_content="<p>"+(text if visible is None else visible)+"</p>",create_date=date)
  with m.db() as c:
   token=m.knowledge_forum_ingest(c,"forum_thread","9000",post,1,"reply_statement",data,when)
   m.forum_case_reply_store(c,token,data,cross,comparison,when);m.editorial_mark_post(c,"forum_thread","9000",when)
  m.editorial_reconcile(when)
  return when
 def view(self,when=None):
  when=self.now if when is None else when
  with self.m.workspace_read_db() as c:
   self.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   rev=c.execute("SELECT revision FROM editorial_events WHERE event_id=?",(self.key,)).fetchone()[0]
   card=read_complaint_dto(self.m,c,self.key,rev,when)
   ready=read_complaint_readiness(self.m,c,self.key,rev,when)
   basis=read_current_basis(self.m,c,self.key,when)
   return card,ready,basis
 def check(self,when,state):
  card,ready,basis=self.view(when);change=card["change"]
  self.assertIsNotNone(change);self.assertEqual(change["semantic_state"],state);self.assertTrue(valid_reply_change(change,card))
  self.assertFalse(change["correction_verified"]);self.assertFalse(change["quiet_period_verified"]);self.assertFalse(change["actual_edit_time_verified"])
  return card,ready,basis,score_observed(card,when)
 def test_01_real_new_statement_prioritized_not_confirmed(self):
  end=self.edit("Наказание снято.");card,ready,basis,score=self.check(end,"typed_statement_changed")
  x=card["change"];self.assertEqual(x["before_groups"],["outcome_accepted"]);self.assertEqual(x["after_groups"],["penalty_removed"])
  self.assertEqual(x["new_groups"],["penalty_removed"]);self.assertEqual(score["priority"],"correction_review")
  self.assertFalse(score["confirmed_event"]);self.assertEqual(score["N_features"]["novelty"]["points"],10);self.assertIsNone(score["H"])
  self.assertEqual(next(r for r in ready["rules"] if r["rule"]=="K08")["state"],"observed_partial")
  task=next(t for t in basis["plan"]["tasks"] if t["operation"]=="review_reply_change")
  self.assertEqual(task["state"],"manual_review");self.assertFalse(task["external_execution_allowed"])
  q=ObservedQueue(self.m.DATA/"workspace-observed-queue-fixture.db");q.sync(basis,end,0)
  row=next(r for r in q.rows(self.key) if r["operation"]=="review_reply_change")
  self.assertEqual(row["state"],"blocked");self.assertIsNone(row["due"])
  draft=build_observed_draft(card,dependency_map(card))
  self.assertNotIn(x["previous_token"],repr(draft))
 def test_02_cosmetic_and_synonym_no_novelty(self):
  end=self.edit("Жалоба одобрена!");card,ready,basis,score=self.check(end,"same_typed_statement")
  self.assertIsNone(score["N_features"]["novelty"]["points"]);self.assertNotEqual(score["priority"],"correction_review")
  self.assertEqual(next(r for r in ready["rules"] if r["rule"]=="K08")["state"],"blocked")
  self.assertFalse(any(t["operation"]=="review_reply_change" for t in basis["plan"]["tasks"]))
 def test_03_unrecognized_edit_does_not_promote(self):
  end=self.edit("Наказание сняли.");card,ready,basis,score=self.check(end,"not_comparable")
  self.assertNotEqual(score["priority"],"correction_review");self.assertIsNone(score["N_features"]["novelty"]["points"])
  self.assertEqual(card["change"]["before_groups"],[]);self.assertNotIn("Наказание сняли",repr(card))
 def test_04_long_observation_gap_not_quiet_or_edit_date(self):
  end=self.edit("Жалоба отклонена.",when=self.now+2*86400);card,ready,basis,score=self.check(end,"typed_statement_changed")
  x=card["change"];self.assertEqual(x["observation_gap_seconds"],2*86400);self.assertTrue(x["long_observation_gap"])
  self.assertEqual(next(r for r in ready["rules"] if r["rule"]=="K01")["state"],"observed_partial")
  self.assertFalse(x["quiet_period_verified"])
 def test_05_source_date_change_and_conflicting_representations_block(self):
  end=self.edit("Жалоба отклонена.",date=self.now-998)
  card,_,_,score=self.check(end,"not_comparable");self.assertEqual(card["change"]["kind"],"source_date_changed")
  self.assertNotEqual(score["priority"],"correction_review")
  end=self.edit("Жалоба принята.",visible="Жалоба отклонена.",comparison="conflicting_labels",when=end+1,date=self.now-998)
  card,_,_,score=self.check(end,"not_comparable");self.assertTrue(score["conflict"]);self.assertNotEqual(score["priority"],"correction_review")
 def test_06_other_post_not_a_transition(self):
  end=self.edit("Жалоба отклонена.",post="910099")
  card,_,_=self.view(end);self.assertIsNone(card["change"])
 def test_07_tampered_refs_and_source_token_rejected(self):
  end=self.edit("Наказание снято.");card,_,_,_=self.check(end,"typed_statement_changed")
  for k,v in (("current_evidence_refs",[]),("previous_token","x"*64),("quiet_period_verified",True),("observation_gap_seconds",9999)):
   bad=copy.deepcopy(card);bad["change"][k]=v;bad["digest"]=digest({a:b for a,b in bad.items() if a!="digest"})
   with self.assertRaises(ValueError):dependency_map(bad)
 def test_old_semantic_change_remains_history_not_permanent_priority(self):
  end=self.edit("Наказание снято.");later=end+86400
  with self.m.db() as c:
   c.execute("UPDATE forum_details SET updated=? WHERE thread_id='9000'",(later,))
   c.execute("UPDATE editorial_events SET updated=? WHERE event_id='forum:9000'",(later,))
  card,ready,basis,score=self.check(later,"typed_statement_changed")
  self.assertIsNone(score["current_source_change"]);self.assertNotEqual(score["priority"],"correction_review")
  self.assertIsNone(score["N_features"]["novelty"]["points"])
  from editorial_ui.reply_change_render import history_html
  self.assertIn("приоритет свежей правки не начисляется",history_html(card))
 def test_08_read_http_history_no_raw_and_current_source_link(self):
  # HTTP fixture clock remains self.now; move the two observation timestamps
  # back in this isolated data so the edit is already visible at that clock.
  with self.m.db() as c:c.execute("UPDATE knowledge_forum_observations SET observed=? WHERE post_id='910001'",(self.now-86400,))
  self.edit("Наказание снято.",when=self.now)
  card,_,_=self.view(self.now);self.assertEqual(card["change"]["semantic_state"],"typed_statement_changed")
  m=self.m;server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
  q=urllib.parse.urlencode(dict(id=self.key,revision=card["revision"],entry="radar"));base=f"http://127.0.0.1:{server.server_port}/editorial-workspace-v1?"+q
  auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
  def get(path):
   with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
  try:
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1"}):
    data=json.loads(get("&format=json"));h=get("")
    self.assertEqual(data["card"]["change"],card["change"]);self.assertIn("История выбранного ответа",h)
    self.assertIn("Наблюдается новая формулировка",h);self.assertIn("не доказательство отсутствия событий",h)
    self.assertIn("Сверить новую формулировку ответа",h);self.assertNotIn("actual_edit_time_verified",h)
  finally:server.shutdown();server.server_close();t.join()

class EditPool(unittest.TestCase):
 def test_recent_observation_reserves_old_case_even_if_listing_not_refreshed(self):
  x=S["ObservedSelection"]("test_rare_edit_and_genre_diversity");x.setUp()
  try:
   with x.m.db() as c:
    c.execute("UPDATE editorial_events SET updated=? WHERE event_id='forum:9025'",(x.now-8*86400,))
    c.execute("UPDATE forum_details SET updated=? WHERE thread_id='9025'",(x.now-8*86400,))
   r=x.read();self.assertEqual(r["top"][0]["event_id"],"forum:9025");self.assertEqual(r["top"][0]["priority"],"correction_review")
  finally:x.tearDown()
 def test_edit_observation_scan_limit_is_explicit(self):
  x=S["ObservedSelection"]("test_rare_edit_and_genre_diversity");x.setUp()
  try:
   with patch("quality.observed_ranking.EDIT_OBSERVATION_SCAN",1):
    r=x.read();self.assertTrue(r["pool_limited"]["edit_observation_scan"]);self.assertFalse(r["sample_complete"])
  finally:x.tearDown()
 def test_untyped_rare_edit_only_does_not_enter_qualified_pool(self):
  x=S["ObservedSelection"]("test_rare_edit_and_genre_diversity");x.setUp()
  try:
   key="forum:9025";m=x.m;now=x.now
   data=dict(text_content="Наказание сняли.",html_content="<p>Наказание сняли.</p>",create_date=now-991)
   with m.db() as c:
    token=m.knowledge_forum_ingest(c,"forum_thread","9025","912509",1,"reply_statement",data,now)
    m.forum_case_reply_store(c,token,data,"same","same_label",now);m.editorial_mark_post(c,"forum_thread","9025",now)
   m.editorial_reconcile(now)
   with m.db() as c:c.execute("UPDATE editorial_events SET updated=? WHERE event_id=?",(now-2*86400,key))
   r=x.read();self.assertNotIn(key,{row["event_id"] for row in r["top"]});self.assertEqual(r["correction_count"],0)
   # Legacy-comparison membership is an independent eligibility route.
   # Simulate that same bounded old list not displaying this key, while
   # leaving the actual current SQLite source and typed facts untouched.
   previous=m.editorial_newsdesk_read
   def without_key(c,stamp,*args):
    d=previous(c,stamp,*args)
    for lane in ("primary","research"):
     d[lane]=[row for row in d.get(lane,[]) if urllib.parse.parse_qs(urllib.parse.urlsplit(row.get("href","")).query).get("id")!=[key]]
    return d
   with patch.object(m,"editorial_newsdesk_read",side_effect=without_key):
    r=x.read();self.assertEqual(r["correction_count"],0)
    self.assertGreaterEqual(r["drops"].get("untyped_or_cosmetic_edit_only",0),1)
  finally:x.tearDown()
if __name__=="__main__":unittest.main()
