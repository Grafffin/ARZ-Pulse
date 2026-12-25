"""Actual local listing revision history -> exact new selected reply."""
import base64,copy,datetime,json,os,runpy,tempfile,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.brief.observed import read_complaint_dto
from cases.brief.dependencies import dependency_map,digest
from cases.brief.selected_reply_followup import valid_followup
from cases.brief.observed_drafts import build_observed_draft
from radar_v1.rules.observed_readiness import read_complaint_readiness
from cases.research.observed_basis import read_current_basis
from quality.observed_ranking import score_observed,read_observed_ranking
from cases.research.observed_pilot import discover_candidates
F=runpy.run_path("tests/performance/bench_history.py")
def stamp(t):return datetime.datetime.fromtimestamp(t,datetime.timezone.utc).isoformat()
class SelectedFollowup(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.m=F["fixture_app"](self.tmp.name);F["setup"](self.m,1,2);self.now=F["NOW"];self.key="forum:9000"
 def tearDown(self):
  self.m.c.close();self.tmp.cleanup()
 def advance(self,*,gap=2*86400,body="Жалоба отклонена.",same_post=False):
  m=self.m;end=self.now+gap;root="https://forum.arizona-rp.com/threads/9000/";pid="910001" if same_post else "910002"
  self.assertTrue(m.external_save("forum.3630",[("9000","Fixture 9000",root,stamp(end-100),"Drake · Жалоба: заявление, не доказанный факт · Закрыта")],{},end))
  with m.db() as c:
   self.assertEqual(c.execute("SELECT revision FROM forum_details WHERE thread_id='9000'").fetchone()[0],2)
   self.assertEqual(c.execute("SELECT source_token,post_id FROM forum_detail_history WHERE thread_id='9000'").fetchall(),[(1,"910001")])
   c.execute("UPDATE forum_details SET phase='done',original_id='910000',post_id=?,status='Закрыта',reply_date=?,reply_url=?,reply_label=?,updated=? WHERE thread_id='9000'",
      (pid,stamp(end-20),root+"post-"+pid,"В тексте: решение требует проверки",end))
   m.knowledge_forum_ingest(c,"forum_thread","9000","910000",2,"original_statement",dict(text_content="Бан на 30 дней. Пункт 2.3.",html_content="<p>Бан на 30 дней. Пункт 2.3.</p>",create_date=self.now-1000),end)
   data=dict(text_content=body,html_content="<p>"+body+"</p>",create_date=end-20)
   token=m.knowledge_forum_ingest(c,"forum_thread","9000",pid,2,"reply_statement",data,end);m.forum_case_reply_store(c,token,data,"same","same_label",end)
   c.execute("UPDATE forum_listing_versions SET pending_since=0 WHERE provider='forum_thread' AND thread_id='9000' AND source_token=2")
   m.editorial_mark_post(c,"forum_thread","9000",end)
  m.editorial_reconcile(end);return end
 def view(self,end):
  with self.m.workspace_read_db() as c:
   self.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   rev=c.execute("SELECT revision FROM editorial_events WHERE event_id=?",(self.key,)).fetchone()[0]
   card=read_complaint_dto(self.m,c,self.key,rev,end)
   return card,read_complaint_readiness(self.m,c,self.key,rev,end),read_current_basis(self.m,c,self.key,end)
 def test_exact_immediately_previous_selected_reply(self):
  end=self.advance();card,ready,basis=self.view(end);x=card["followup"]
  self.assertTrue(valid_followup(x,card));self.assertEqual(x["previous_source_revision"],1);self.assertEqual(x["current_source_revision"],2)
  self.assertEqual(x["observation_gap_seconds"],2*86400);self.assertTrue(x["long_observation_gap"])
  self.assertEqual(x["before_groups"],["outcome_accepted"]);self.assertEqual(x["after_groups"],["outcome_rejected"])
  self.assertFalse(x["correction_verified"]);self.assertFalse(x["authority_verified"]);self.assertIsNone(card["change"])
  score=score_observed(card,end);self.assertEqual(score["priority"],"followup_review");self.assertFalse(score["confirmed_event"]);self.assertIsNone(score["H"])
  self.assertEqual(next(r for r in ready["rules"] if r["rule"]=="K01")["state"],"observed_partial")
  self.assertEqual(next(r for r in ready["rules"] if r["rule"]=="K08")["state"],"blocked")
  task=next(t for t in basis["plan"]["tasks"] if t["operation"]=="review_reply_change");self.assertEqual(task["state"],"manual_review")
  draft=build_observed_draft(card,dependency_map(card));self.assertNotIn(x["previous_token"],repr(draft))
  from editorial_ui.reply_change_render import selected_followup_html
  h=selected_followup_html(card);self.assertIn("Связанный новый ответ",h);self.assertIn("Тишина в деле",h)
 def test_short_gap_not_long_followup(self):
  end=self.advance(gap=3600);card,ready,basis=self.view(end)
  self.assertFalse(card["followup"]["long_observation_gap"]);self.assertNotEqual(score_observed(card,end)["priority"],"followup_review")
  self.assertEqual(next(r for r in ready["rules"] if r["rule"]=="K01")["state"],"blocked")
  self.assertFalse(any(t["operation"]=="review_reply_change" for t in basis["plan"]["tasks"]))
 def test_old_case_rediscovered_by_recent_selected_reply(self):
  end=self.advance();m=self.m
  with m.db() as c:c.execute("UPDATE editorial_events SET updated=? WHERE event_id=?",(end-8*86400,self.key))
  with m.workspace_read_db() as c:
   m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   # The new exact observation should be sufficient even outside the
   # old desk's bounded visible set. Only filter the comparator, not data.
   previous=m.editorial_newsdesk_read
   def without_key(c,stamp,*args):
    d=previous(c,stamp,*args)
    for lane in ("primary","research"):d[lane]=[row for row in d.get(lane,[]) if urllib.parse.parse_qs(urllib.parse.urlsplit(row.get("href","")).query).get("id")!=[self.key]]
    return d
   with patch.object(m,"editorial_newsdesk_read",side_effect=without_key):
    r=read_observed_ranking(m,c,end);self.assertEqual(r["top"][0]["priority"],"followup_review")
    self.assertEqual(r["selected_followups"],1);self.assertIn(self.key,r["new_only_top"])
    leads=discover_candidates(m,c,end,set(),6);self.assertEqual(leads[0]["case_key"],self.key)
 def test_actual_http_selection_and_local_pilot_admission(self):
  end=self.advance();m=self.m;card,_,_=self.view(end)
  server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
  base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
  def get(path,post=None):
   with urllib.request.urlopen(urllib.request.Request(base+path,data=post,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
  try:
   with patch.object(m.time,"time",return_value=end),patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
    self.assertIn("В старом деле наблюдался другой выбранный ответ",get("/editorial-workspace-v1?section=selection"))
    q=urllib.parse.urlencode(dict(id=self.key,revision=card["revision"],entry="radar"))
    h=get("/editorial-workspace-v1?"+q);self.assertIn("Связанный новый ответ в этом же деле",h);self.assertIn("Исторический выбранный ответ",h)
    data=json.loads(get("/editorial-workspace-v1?"+q+"&format=json"));self.assertEqual(data["card"]["followup"],card["followup"])
    get("/editorial-workspace-queue",urllib.parse.urlencode(dict(csrf=m.CSRF,action="pilot")).encode())
    inv=json.loads(get("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]
    self.assertTrue(any(x["case_key"]==self.key for x in inv["cases"]))
  finally:server.shutdown();server.server_close();t.join()
 def test_pending_revision_never_shows_old_or_new_as_current(self):
  end=self.advance();m=self.m
  with m.db() as c:c.execute("UPDATE forum_listing_versions SET pending_since=? WHERE thread_id='9000'",(end,))
  card,ready,basis=self.view(end);self.assertIsNone(card);self.assertIsNone(ready);self.assertIsNone(basis)
  with m.workspace_read_db() as c:
   m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   r=read_observed_ranking(m,c,end);self.assertEqual(r["selected_followups"],0)
 def test_same_post_across_revisions_not_distinct_followup(self):
  end=self.advance(same_post=True);card,_,_=self.view(end);self.assertNotIn("followup",card)
 def test_history_wrong_locator_or_missing_old_proof(self):
  end=self.advance()
  with self.m.db() as c:c.execute("UPDATE forum_detail_history SET reply_url='https://forum.arizona-rp.com/threads/9001/post-910001'")
  card,_,_=self.view(end);self.assertNotIn("followup",card)
  with self.m.db() as c:
   c.execute("UPDATE forum_detail_history SET reply_url='https://forum.arizona-rp.com/threads/9000/post-910001'")
   c.execute("UPDATE forum_case_reply_observation SET crosscheck='changed' WHERE token IN (SELECT token FROM knowledge_forum_observations WHERE post_id='910001')")
  card,_,_=self.view(end);self.assertNotIn("followup",card)
 def test_missing_revision_or_same_groups_no_followup(self):
  end=self.advance(body="Жалоба одобрена.");card,_,_=self.view(end);self.assertNotIn("followup",card)
 def test_tampered_prior_scope_and_current_refs_rejected(self):
  end=self.advance();card,_,_=self.view(end)
  for k,v in (("previous_url","https://forum.arizona-rp.com/threads/9001/post-910001"),("previous_source_revision",2),("current_evidence_refs",[]),("correction_verified",True)):
   bad=copy.deepcopy(card);bad["followup"][k]=v;bad["digest"]=digest({a:b for a,b in bad.items() if a!="digest"})
   with self.assertRaises(ValueError):dependency_map(bad)
if __name__=="__main__":unittest.main()
