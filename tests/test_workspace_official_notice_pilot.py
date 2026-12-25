"""Actual local notice admission and revalidation, including HTTP and old generations."""
import base64,json,os,runpy,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.research.observed_basis import read_current_basis,verify_basis
from cases.research.observed_pilot import discover_candidates,read_admission_basis,pilot_cycle
from cases.research.observed_queue import ObservedQueue,validate_trigger
from cases.brief.observed_drafts import build_observed_draft
from cases.brief.observed_public_references import read_case_public_references
from editorial_ui.official_notice import notice_key
F=runpy.run_path("tests/test_workspace_official_notice.py")
PEER=F["PEER"];HANDLE=F["HANDLE"];CAR=F["CAR"];PROMO=F["PROMO"]

class NoticePilot(unittest.TestCase):
 def setUp(self):
  self.fixture=F["OfficialNotice"]();self.fixture.setUp();self.m=self.fixture.m;self.now=self.fixture.now
  self.path=self.m.DATA/"workspace-observed-queue-fixture.db"
  with self.m.db() as c:
   F["F"]["message"](c,PEER,3,self.now,"Слух: новый автомобиль PRIVATE_UNKNOWN")
 def tearDown(self):self.fixture.tearDown()
 def snapshot(self,fn,*args):
  with self.m.workspace_read_db() as c:
   self.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   return fn(self.m,c,*args)
 def read(self,key,now):return self.snapshot(read_current_basis,key,now)
 def discovery(self,excluded,now,limit):return self.snapshot(discover_candidates,now,excluded,limit)
 def admission(self,row,now):return self.snapshot(read_admission_basis,row,now)
 def test_typed_case_and_plan(self):
  for key,rule in ((notice_key(PEER,1),"G01"),(notice_key(PEER,2),"I01")):
   b=self.read(key,self.now);self.assertIsNotNone(b);self.assertEqual(verify_basis(b),b)
   card=b["card"];self.assertEqual(card["notice_rule"],rule);self.assertFalse(card["publication_ready"]);self.assertFalse(card["authority_verified"])
   self.assertEqual(len(b["plan"]["tasks"]),4);self.assertFalse(any(t["external_execution_allowed"] for t in b["plan"]["tasks"]))
   d=build_observed_draft(card,b["dependencies"]);self.assertEqual(d["state"],"research_summary")
   self.assertEqual(len(d["sentences"]),1);self.assertFalse(d["publication_ready"])
  self.assertIsNone(self.read(notice_key(PEER,3),self.now))
 def test_exact_discovery_and_guard(self):
  leads=self.discovery(set(),self.now,6);self.assertEqual({x["case_key"] for x in leads},{notice_key(PEER,1),notice_key(PEER,2)})
  self.assertTrue(all(x["trigger"]["kind"]=="official_notice" for x in leads))
  for lead in leads:self.assertTrue(self.admission(lead,self.now))
  r=leads[0];bad=dict(r["trigger"],source_url="https://t.me/arizona_rpcom/999")
  with self.assertRaises(ValueError):validate_trigger(self.read(r["case_key"],self.now),bad)
  self.assertEqual(len(self.discovery({(x["case_key"],x["projection"]) for x in leads},self.now,6)),0)
 def test_generation_edit_withdrawal(self):
  q=ObservedQueue(self.path)
  def cycle():return pilot_cycle(q,self.discovery,self.read,lambda:self.now,read_admission=self.admission)
  out=cycle();self.assertEqual(out["admitted"],2);self.assertEqual(out["worker_states"],{"done":2})
  n=q.current(notice_key(PEER,1));self.assertEqual(n["generation"],1)
  self.assertEqual(q.admitted(notice_key(PEER,1),1)["kind"],"official_notice")
  with self.m.db() as c:
   c.execute("UPDATE messages SET text=? WHERE chat=? AND id=1",(CAR.replace("Fixture Racer","Fixture Sport"),PEER))
   c.execute("UPDATE message_lifecycle SET revision=2,edit_ts=? WHERE chat=? AND id=1",(self.now-1,PEER))
  self.assertEqual(cycle()["refresh_states"].get("queued"),1);self.assertEqual(q.current(notice_key(PEER,1))["generation"],2)
  self.assertTrue(all(j["state"]=="superseded" and j["result"] is None for j in q.generation_rows(notice_key(PEER,1),1)))
  with self.m.db() as c:c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=1",(PEER,))
  self.assertIsNone(self.read(notice_key(PEER,1),self.now));cycle()
  self.assertTrue(all(j["state"]=="superseded" for j in q.generation_rows(notice_key(PEER,1),2)))
  with self.m.db() as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM editorial_events").fetchone()[0],0)
 def test_reference_exact_notice_not_same_name(self):
  with self.m.db() as c:
   peer=PEER-1;F["F"]["source"](self.m,c,"fixture_blog",peer,self.now)
   F["F"]["message"](c,peer,5,self.now,"https://t.me/arizona_rpcom/1")
   F["F"]["message"](c,peer,6,self.now,"https://t.me/arizona_rpcom/2")
   F["F"]["message"](c,peer,7,self.now,CAR)
  b=self.read(notice_key(PEER,1),self.now)
  r=self.snapshot(read_case_public_references,b["card"],b["dependencies"],self.now)
  self.assertEqual(r["matching_messages"],1);self.assertEqual(r["rows"][0]["url"],"https://t.me/fixture_blog/5")
  self.assertFalse(r["independent_confirmation"])
 def test_stale_trigger_before_admission(self):
  lead=self.discovery(set(),self.now,6)[0]
  with self.m.db() as c:c.execute("UPDATE catalog SET payload=json_set(payload,'$.status','excluded') WHERE id=?",("tg:"+HANDLE,))
  self.assertIsNone(self.admission(lead,self.now))
 def test_admissions_beyond_display_cap_and_no_duplicates(self):
  with self.m.db() as c:
   for mid in range(4,29):
    F["F"]["message"](c,PEER,mid,self.now,CAR)
  q=ObservedQueue(self.path)
  seen=0
  for _ in range(15):
   out=pilot_cycle(q,self.discovery,self.read,lambda:self.now,read_admission=self.admission)
   self.assertLessEqual(out["admitted"],2);seen+=out["admitted"]
  self.assertEqual(seen,27);self.assertEqual(len(q.cases(50)),27)
  self.assertEqual(pilot_cycle(q,self.discovery,self.read,lambda:self.now,read_admission=self.admission)["admitted"],0)
  self.assertNotIn("internal_candidate_pointers",self.fixture.read())
 def test_code_and_form_pointer_changes_bound_projection(self):
  F["F"]["f"]["setup"](self.m,1,2)
  with self.m.db() as c:
   F["F"]["message"](c,PEER,4,self.now,PROMO+"\nФорма заявки: https://forum.arizona-rp.com/threads/9000/")
  a=self.read(notice_key(PEER,4),self.now)
  self.assertEqual(a["card"]["notice_form"]["local_state"],"exact_retained_listing")
  self.assertEqual(next(x for x in a["plan"]["tasks"] if x["operation"]=="verify_notice_form")["target"],"https://forum.arizona-rp.com/threads/9000/")
  with self.m.db() as c:c.execute("UPDATE external_refs SET last_seen=last_seen-10 WHERE remote_id='9000'")
  self.assertEqual(self.read(notice_key(PEER,4),self.now)["projection"],a["projection"])
  with self.m.db() as c:c.execute("UPDATE external_entries SET revision=revision+1 WHERE remote_id='9000'")
  self.assertNotEqual(self.read(notice_key(PEER,4),self.now)["projection"],a["projection"])
 def test_stale_admission_window_and_retained_case(self):
  lead=next(x for x in self.discovery(set(),self.now,6) if x["case_key"]==notice_key(PEER,1))
  future=self.now+86400
  with self.m.db() as c:
   c.execute("UPDATE official_tg_identity SET observed=?",(future,))
   c.execute("UPDATE sources SET success=? WHERE name=?",(future,HANDLE))
  with patch.object(self.m.time,"time",return_value=future):
   self.assertIsNotNone(self.read(notice_key(PEER,1),future))
   self.assertIsNone(self.admission(lead,future))
 def test_tampered_identity_and_statement_rejected(self):
  import copy
  from cases.brief.dependencies import digest
  from cases.brief.observed_drafts import observed_dependency_map
  b=self.read(notice_key(PEER,1),self.now)
  for change in (lambda c:c["notice_source"].update(source_date=self.now-111),
                 lambda c:c.update(notice_label="Fake"),
                 lambda c:c.update(notice_rule="I01"),
                 lambda c:c.update(notice_fields=["application_form"])):
   card=copy.deepcopy(b["card"]);change(card);card["digest"]=digest({k:v for k,v in card.items() if k!="digest"})
   with self.assertRaises(ValueError):observed_dependency_map(card)
 def test_full_typed_source_draft_preserves_modalities(self):
  with self.m.db() as c:
   F["F"]["message"](c,PEER,4,self.now,PROMO+"\nОтветственные: администрация сервера\nДедлайн: 2026-12-26 20:00 UTC+04:00\nУчастие: игрокам от 15 уровня\nФорма заявки: https://forum.arizona-rp.com/threads/123/")
  b=self.read(notice_key(PEER,4),self.now);self.assertIsNotNone(b)
  d=build_observed_draft(b["card"],b["dependencies"])
  self.assertEqual(len(d["sentences"]),5);self.assertEqual(d["unsupported_facts"],0)
  self.assertFalse(d["publication_ready"]);self.assertFalse(d["independent_confirmation"])
  self.assertTrue(all(x["modality"].endswith("_unverified") for x in d["sentences"]))
  self.assertTrue(any("2026-12-26T16:00:00+00:00" in x["text"] for x in d["sentences"]))
 def test_old_retained_notice_reopened_by_exact_new_reference(self):
  from editorial_ui.radar_intake import read_radar_intake
  with self.m.db() as c:
   c.execute("UPDATE messages SET ts=? WHERE chat=? AND id=1",(self.now-36*3600,PEER))
   peer=PEER-1;F["F"]["source"](self.m,c,"fixture_blog",peer,self.now)
   F["F"]["message"](c,peer,5,self.now,"https://t.me/arizona_rpcom/1")
   F["F"]["message"](c,peer,6,self.now,"https://t.me/arizona_rpcom/1")
   F["F"]["message"](c,peer,7,self.now,CAR)
   F["F"]["message"](c,peer,8,self.now,"https://t.me/arizona_rpcom/3") # rumor not a case
  self.assertNotIn("https://t.me/arizona_rpcom/1",{r["url"] for r in self.fixture.read()["rows"]})
  r=self.snapshot(read_radar_intake,self.now)
  pointers=r["notice_reference_activity"]
  self.assertEqual(pointers["exact_pointer_messages"],2);self.assertEqual(pointers["distinct_current_notices"],1)
  self.assertFalse(pointers["independent_confirmation"])
  self.assertNotIn(notice_key(PEER,1),{row["case_key"] for row in r["case_reference_activity"]["rows"]})
  lead=next(x for x in self.discovery(set(),self.now,6) if x["case_key"]==notice_key(PEER,1))
  self.assertEqual(lead["trigger"]["kind"],"exact_reference");self.assertEqual(lead["trigger"]["target_url"],"https://t.me/arizona_rpcom/1")
  self.assertTrue(self.admission(lead,self.now))
  q=ObservedQueue(self.path);out=pilot_cycle(q,self.discovery,self.read,lambda:self.now,read_admission=self.admission)
  self.assertEqual(out["admitted"],2);self.assertEqual(q.admitted(notice_key(PEER,1),1)["kind"],"exact_reference")
  self.assertIsNone(q.current(notice_key(PEER,3)))
 def test_reference_disappears_or_revision_changes_before_admission(self):
  with self.m.db() as c:
   c.execute("UPDATE messages SET ts=? WHERE chat=? AND id=1",(self.now-36*3600,PEER))
   peer=PEER-1;F["F"]["source"](self.m,c,"fixture_blog",peer,self.now)
   F["F"]["message"](c,peer,5,self.now,"https://t.me/arizona_rpcom/1")
  lead=next(x for x in self.discovery(set(),self.now,6) if x["case_key"]==notice_key(PEER,1))
  with self.m.db() as c:
   c.execute("UPDATE messages SET text=? WHERE chat=? AND id=5",("https://t.me/arizona_rpcom/2",peer))
   c.execute("UPDATE message_lifecycle SET revision=2,edit_ts=? WHERE chat=? AND id=5",(self.now-1,peer))
  self.assertIsNone(self.admission(lead,self.now))
  with self.m.db() as c:c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=1",(PEER,))
  self.assertIsNone(self.read(notice_key(PEER,1),self.now))
 def test_reference_old_or_unknown_target_stays_pointer(self):
  from editorial_ui.radar_intake import read_radar_intake
  with self.m.db() as c:
   c.execute("UPDATE messages SET ts=? WHERE chat=? AND id=1",(self.now-4*86400,PEER))
   peer=PEER-1;F["F"]["source"](self.m,c,"fixture_blog",peer,self.now)
   F["F"]["message"](c,peer,5,self.now,"https://t.me/arizona_rpcom/1")
  r=self.snapshot(read_radar_intake,self.now)
  self.assertEqual(r["notice_reference_activity"]["exact_pointer_messages"],0)
  cite=next(x["citations"][0] for x in r["rows"] if x["url"].endswith("/5"))
  self.assertEqual(cite["relationship"],"official_post_pointer");self.assertIsNone(cite["case_key"])
  self.assertNotIn(notice_key(PEER,1),{x["case_key"] for x in self.discovery(set(),self.now,6)})
 def test_copied_links_cannot_hide_second_notice(self):
  from editorial_ui.radar_intake import read_radar_intake
  with self.m.db() as c:
   c.execute("UPDATE messages SET ts=? WHERE chat=? AND id IN (1,2)",(self.now-36*3600,PEER))
   peer=PEER-1;F["F"]["source"](self.m,c,"fixture_blog",peer,self.now)
   for mid in range(10,55):F["F"]["message"](c,peer,mid,self.now,"https://t.me/arizona_rpcom/1")
   F["F"]["message"](c,peer,55,self.now-60,"https://t.me/arizona_rpcom/2")
  r=self.snapshot(read_radar_intake,self.now)["notice_reference_activity"]
  self.assertEqual(r["exact_pointer_messages"],46);self.assertEqual(r["distinct_current_notices"],2)
  self.assertEqual(len(r["rows"]),40);self.assertTrue(r["display_limited"])
  self.assertEqual(len(r["representatives"]),2)
  self.assertEqual({x["case_key"] for x in self.discovery(set(),self.now,6)},{notice_key(PEER,1),notice_key(PEER,2)})
 def test_lookup_cap_explicit_and_never_false_case(self):
  from editorial_ui.radar_intake import read_radar_intake
  with self.m.db() as c:
   peer=PEER-1;F["F"]["source"](self.m,c,"fixture_blog",peer,self.now)
   for i in range(10,25):
    F["F"]["message"](c,PEER,i,self.now-60,CAR)
    F["F"]["message"](c,peer,i,self.now,"https://t.me/arizona_rpcom/"+str(i))
  r=self.snapshot(read_radar_intake,self.now)
  self.assertTrue(r["citation_scan_truncated"])
  d=r["notice_reference_activity"]
  self.assertEqual(d["distinct_current_notices"],12);self.assertTrue(d["scan_limited"])
  self.assertEqual(len(d["representatives"]),12)
  self.assertEqual(sum(q["relationship"]=="official_post_pointer" for x in r["rows"] for q in x["citations"]),3)
 def test_shelf_separate_from_ranking_and_balanced(self):
  from editorial_ui.read import read_workspace
  from quality.observed_ranking import read_observed_ranking
  with self.m.db() as c:
   c.execute("UPDATE messages SET ts=? WHERE chat=? AND id IN (1,2)",(self.now-36*3600,PEER))
   peer=PEER-1;F["F"]["source"](self.m,c,"fixture_blog",peer,self.now)
   for i in range(10,20):
    F["F"]["message"](c,PEER,i,self.now-36*3600,CAR)
    F["F"]["message"](c,peer,i,self.now,"https://t.me/arizona_rpcom/"+str(i))
   for i in range(30,40):F["F"]["message"](c,PEER,i,self.now,CAR)
  a=self.snapshot(read_observed_ranking,self.now)
  b=self.snapshot(read_workspace,{"section":"selection"},self.now)["selection"]
  self.assertEqual(a,{k:v for k,v in b.items() if k!="official_notice_shelf"})
  shelf=b["official_notice_shelf"];self.assertTrue(shelf["available"])
  self.assertEqual(shelf["displayed_current_cases"],8);self.assertEqual(shelf["eligible_local_candidates"],20)
  self.assertTrue(shelf["display_limited"]);self.assertFalse(shelf["ranked_score_applied"])
  self.assertEqual(sum("exact_recent_pointer" in row["reasons"] for row in shelf["rows"]),4)
  self.assertEqual(sum("direct_recent_statement" in row["reasons"] for row in shelf["rows"]),4)
  self.assertTrue(all(not row["verified"] and not row["independent_confirmation"] for row in shelf["rows"]))
  with self.m.db() as c:c.execute("DELETE FROM official_tg_identity")
  shelf=self.snapshot(read_workspace,{"section":"selection"},self.now)["selection"]["official_notice_shelf"]
  self.assertFalse(shelf["available"]);self.assertIsNone(shelf["eligible_local_candidates"])
 def test_shelf_deduplicates_both_reasons_for_same_current_case(self):
  from editorial_ui.read import read_workspace
  with self.m.db() as c:
   peer=PEER-1;F["F"]["source"](self.m,c,"fixture_blog",peer,self.now)
   F["F"]["message"](c,peer,5,self.now,"https://t.me/arizona_rpcom/1")
  shelf=self.snapshot(read_workspace,{"section":"selection"},self.now)["selection"]["official_notice_shelf"]
  self.assertEqual(shelf["eligible_local_candidates"],2)
  r=next(x for x in shelf["rows"] if x["case_key"]==notice_key(PEER,1))
  self.assertEqual(r["reasons"],["exact_recent_pointer","direct_recent_statement"])
 def test_public_handle_reassignment_never_reuses_old_case_key(self):
  import types
  old=notice_key(PEER,1);newpeer=PEER-500;new=notice_key(newpeer,1)
  self.assertNotEqual(old,new)
  q=ObservedQueue(self.path)
  pilot_cycle(q,self.discovery,self.read,lambda:self.now,read_admission=self.admission)
  self.assertEqual(q.current(old)["generation"],1)
  entity=types.SimpleNamespace(username=HANDLE,usernames=[],broadcast=True)
  with self.m.db() as c:
   c.execute("UPDATE sources SET peer=? WHERE name=?",(newpeer,HANDLE))
   c.execute("INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,?,?,1)",(newpeer,"fixture",HANDLE))
   F["F"]["message"](c,newpeer,1,self.now,CAR.replace("Fixture Racer","Fixture Other"))
   self.assertFalse(self.m.official_tg_observe(c,HANDLE,PEER,newpeer,entity,self.now))
  self.assertIsNone(self.read(old,self.now));self.assertIsNone(self.read(new,self.now))
  # Simulated explicit fresh source registration (not a silent reassignment).
  with self.m.db() as c:self.assertTrue(self.m.official_tg_observe(c,HANDLE,None,newpeer,entity,self.now))
  self.assertIsNone(self.read(old,self.now))
  basis=self.read(new,self.now);self.assertEqual(basis["card"]["notice_label"],"Fixture Other")
  self.assertNotEqual(basis["card"]["notice_source"]["native_scope"],old.split(":")[1])
  pilot_cycle(q,self.discovery,self.read,lambda:self.now,read_admission=self.admission)
  self.assertEqual(q.current(new)["generation"],1)
  self.assertEqual(q.current(old)["state"],"unavailable")
  self.assertTrue(all(j["state"]=="superseded" for j in q.generation_rows(old,1)))
 def test_direct_http_and_pilot(self):
  # Older retained target, discovered from a fresh exact cross-source link.
  with self.m.db() as c:
   c.execute("UPDATE messages SET ts=? WHERE chat=? AND id=1",(self.now-36*3600,PEER))
   peer=PEER-1;F["F"]["source"](self.m,c,"fixture_blog",peer,self.now)
   F["F"]["message"](c,peer,5,self.now,"https://t.me/arizona_rpcom/1")
  m=self.m;server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
  base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
  def get(path):
   with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
  def post():
   body=urllib.parse.urlencode(dict(csrf=m.CSRF,action="pilot")).encode()
   with urllib.request.urlopen(urllib.request.Request(base+"/editorial-workspace-queue",data=body,headers={"Authorization":auth,"Content-Type":"application/x-www-form-urlencoded"}),timeout=10) as r:return r.read().decode()
  direct="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=notice_key(PEER,1),revision=1,entry="radar"))
  try:
   with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
    data=json.loads(get(direct+"&format=json"));self.assertEqual(data["card"]["notice_rule"],"G01");self.assertEqual(len(data["research_plan"]["tasks"]),4)
    h=get(direct);self.assertIn("Fixture Racer",h);self.assertIn("Подтвердить доступность автомобиля",h)
    radar=get("/editorial-workspace-v1?section=radar")
    self.assertIn("Точная ссылка на текущий анонс",radar);self.assertIn(urllib.parse.quote(notice_key(PEER,1),safe=""),radar)
    shelf=json.loads(get("/editorial-workspace-v1?section=selection&format=json"))["selection"]["official_notice_shelf"]
    self.assertEqual({x["case_key"] for x in shelf["rows"]},{notice_key(PEER,1),notice_key(PEER,2)})
    self.assertIn("Официальные анонсы · отдельная подборка",get("/editorial-workspace-v1?section=selection"))
    analytics=json.loads(get("/editorial-workspace-v1?section=analytics&format=json"))["observed_analytics"]["radar"]["official_notice_pointer_counts"]
    self.assertEqual(analytics["exact_pointer_messages"],1);self.assertEqual(analytics["distinct_current_notices"],1)
    self.assertIsNone(analytics["independent_confirmations"])
    post();report=json.loads(get("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]
    self.assertEqual({x["case_key"] for x in report["cases"]},{notice_key(PEER,1),notice_key(PEER,2)})
    self.assertTrue(all(x["source_check"]=="current" for x in report["cases"]))
    h=get("/editorial-workspace-v1?section=investigations");self.assertIn("Официальный анонс",h)
    self.assertIn("точная формулировка текущего официального поста",h)
    with m.db() as c:c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=1",(PEER,))
    self.assertIsNone(json.loads(get(direct+"&format=json"))["card"])
  finally:server.shutdown();server.server_close();t.join()

if __name__=="__main__":unittest.main()
