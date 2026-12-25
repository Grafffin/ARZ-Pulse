"""Actual local reference-attention tie-breaking, no quantified hype claim."""
import runpy,tempfile,unittest,random,copy
from quality.observed_ranking import read_observed_ranking,rank_observed
from cases.brief.dependencies import digest
from cases.research.observed_pilot import discover_candidates,read_admission_basis
from editorial_ui.radar_intake import read_radar_intake
from editorial_ui.selection_render import selection_html
F=runpy.run_path("tests/test_workspace_radar_intake.py")
B=runpy.run_path("tests/performance/bench_history.py")
P1=-1001234567891;P2=-1001234567892
def native(key,reply=True):
 i=int(key.split(":")[1])-9000;return f"https://forum.arizona-rp.com/threads/{9000+i}/post-{910000+i*100+(9 if reply else 0)}"
class ReferenceAttention(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.m=B["fixture_app"](self.tmp.name);self.now=B["NOW"];B["setup"](self.m,40,10)
  # One listing is capped at 30; the independent configured Tucson listing
  # supplies the remaining ten actual current cases.
  with self.m.db() as c:
   c.execute("UPDATE external_sources SET enabled=1 WHERE id='forum.1202'")
  extra=[(str(i),f"Fixture {i}",f"https://forum.arizona-rp.com/threads/{i}/",B["stamp"](-1000),"Tucson · Жалоба: заявление, не доказанный факт · Закрыта") for i in range(9030,9040)]
  self.assertTrue(self.m.external_save("forum.1202",extra,{},self.now))
  with self.m.db() as c:
   for i in range(9030,9040):
    c.execute("UPDATE forum_details SET source_id='forum.1202' WHERE thread_id=?",(str(i),));self.m.editorial_mark_post(c,"forum_thread",str(i),self.now)
  self.m.editorial_reconcile(self.now)
  with self.m.db() as c:
   F["source"](self.m,c,"fixture_public_a",P1,self.now);F["source"](self.m,c,"fixture_public_b",P2,self.now)
   for i in range(40):c.execute("UPDATE editorial_events SET updated=? WHERE event_id=?",(self.now-i,"forum:"+str(9000+i)))
 def tearDown(self):self.m.c.close();self.tmp.cleanup()
 def read(self,limit=1000):
  with self.m.workspace_read_db() as c:
   self.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   intake=read_radar_intake(self.m,c,self.now,limit=limit)
   return read_observed_ranking(self.m,c,self.now,include_pool=True,intake=intake),intake
 def put(self,c,peer,mid,body,**kw):F["message"](c,peer,mid,self.now,body,**kw)
 def test_exact_citation_admits_case_outside_regular_pool(self):
  baseline,_=self.read();known={r["event_id"] for r in baseline["internal_qualified_pool"]}
  missing=next("forum:"+str(i) for i in range(9039,8999,-1) if "forum:"+str(i) not in known)
  with self.m.db() as c:
   self.put(c,P1,1,native(missing)+" "+native(missing,False))
  result,intake=self.read();by={r["event_id"]:r for r in result["internal_qualified_pool"]}
  row=by[missing];hint=row["reference_attention"]
  self.assertEqual(hint["message_count"],1);self.assertEqual(hint["channel_count"],1);self.assertIsNone(row["H"]);self.assertFalse(row["confirmed_event"])
  self.assertEqual(hint["eligible_for_tie_break"],not row["conflict"] and bool(hint["supported_target_urls"]));self.assertEqual(result["candidate_pool"],baseline["candidate_pool"]+1)
  activity=intake["case_reference_activity"];self.assertEqual(activity["case_count"],1);self.assertEqual(activity["rows"][0]["target_count"],2);self.assertEqual(activity["rows"][0]["message_count"],1)
  self.assertNotIn("hash",repr(activity));self.assertIn("Точные ссылки в локальном окне",selection_html(dict(result,top=[row])))
  with self.m.workspace_read_db() as c:
   self.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   lead=next(x for x in discover_candidates(self.m,c,self.now,set(),6) if x["case_key"]==missing)
   self.assertEqual(lead["trigger"]["kind"],"exact_reference");self.assertIsNotNone(read_admission_basis(self.m,c,lead,self.now))
 def test_copy_volume_does_not_increase_tie_break_and_deleted_retracts(self):
  baseline,_=self.read();pool=baseline["internal_qualified_pool"]
  comparable=sorted(x["event_id"] for x in pool if x["priority"]=="sanction_review")
  a,b=comparable[:2]
  with self.m.db() as c:self.put(c,P2,100,native(b))
  r,_=self.read();by={x["event_id"]:x for x in r["internal_qualified_pool"]}
  self.assertTrue(by[b]["reference_attention"]["eligible_for_tie_break"]);self.assertIsNone(by[a]["reference_attention"])
  self.assertEqual(rank_observed([by[a],by[b]])[0]["event_id"],b)
  with self.m.db() as c:
   for i in range(20):self.put(c,P1,200+i,native(a))
  r,_=self.read();by={x["event_id"]:x for x in r["internal_qualified_pool"]}
  self.assertEqual(by[a]["reference_attention"]["message_count"],20);self.assertEqual(by[a]["reference_attention"]["distinct_exact_text_count"],1)
  self.assertEqual(rank_observed([by[a],by[b]])[0]["event_id"],a)
  # Adding more copies to later ID cannot outrank same-priority/N exact cue.
  with self.m.db() as c:
   for i in range(80):self.put(c,P2,300+i,native(b))
  r,_=self.read();by={x["event_id"]:x for x in r["internal_qualified_pool"]}
  self.assertEqual(by[b]["reference_attention"]["message_count"],81);self.assertEqual(rank_observed([by[a],by[b]])[0]["event_id"],a)
  with self.m.db() as c:c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=?",(P1,))
  r,_=self.read();by={x["event_id"]:x for x in r["internal_qualified_pool"]}
  self.assertIsNone(by[a]["reference_attention"]);self.assertEqual(rank_observed([by[a],by[b]])[0]["event_id"],b)
 def test_full_sample_exact_case_lead_survives_display_cap(self):
  baseline,_=self.read();known={r["event_id"] for r in baseline["internal_qualified_pool"]}
  missing=next("forum:"+str(i) for i in range(9039,8999,-1) if "forum:"+str(i) not in known)
  with self.m.db() as c:
   for i in range(110):self.put(c,P1,1000+i,native("forum:9000"))
   F["message"](c,P2,900,self.now-700,native(missing))
  r,intake=self.read()
  self.assertEqual(len(intake["rows"]),100);self.assertFalse(any(x["url"].endswith("/900") for x in intake["rows"]))
  self.assertIn(missing,{x["case_key"] for x in intake["case_reference_activity"]["rows"]})
  with self.m.workspace_read_db() as c:
   self.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   lead=next(x for x in discover_candidates(self.m,c,self.now,set(),6) if x["case_key"]==missing)
   self.assertEqual(lead["trigger"]["source_url"],"https://t.me/fixture_public_b/900");self.assertIsNotNone(read_admission_basis(self.m,c,lead,self.now))
 def test_bounded_original_reply_lookup_does_not_invent_missing_evidence(self):
  with self.m.db() as c:
   for i in range(13):self.put(c,P1,500+i,f"https://forum.arizona-rp.com/threads/{9000+i}/post-999999")
  _,intake=self.read()
  self.assertTrue(intake["citation_scan_truncated"])
  work=intake["missing_exact_refs"];self.assertEqual(work["target_count"],12)
  self.assertEqual(work["skipped"],{"lookup_limit":1})
  self.assertFalse(any(x["case_key"]=="forum:9012" for x in intake["case_reference_activity"]["rows"]))
 def test_sample_cap_and_wrong_scope_do_not_boost(self):
  with self.m.db() as c:
   F["message"](c,P1,1,self.now+10,native("forum:9000"));self.put(c,P1,2,"https://forum.arizona-rp.com/threads/9001/post-910009")
   self.put(c,P1,3,native("forum:9001"),rev=2,edit=0)
   self.put(c,P2,4,"Бан")
  r,intake=self.read(limit=1);self.assertTrue(intake["examined_limit_reached"])
  row=next(x for x in r["internal_qualified_pool"] if x["event_id"]=="forum:9000")
  self.assertIsNotNone(row["reference_attention"]);self.assertFalse(row["reference_attention"]["eligible_for_tie_break"])
  r,intake=self.read();by={x["event_id"]:x for x in r["internal_qualified_pool"]}
  self.assertIsNone(by["forum:9001"]["reference_attention"]);self.assertTrue(by["forum:9000"]["reference_attention"]["eligible_for_tie_break"])
  bad=copy.deepcopy(by["forum:9000"]);bad["reference_attention"]["supported_target_urls"]=["https://forum.arizona-rp.com/threads/999/"];bad["digest"]=digest({k:v for k,v in bad.items() if k!="digest"})
  with self.assertRaises(ValueError):rank_observed([bad])
  with self.m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
  r,intake=self.read();self.assertEqual(intake["case_reference_activity"]["case_count"],0);self.assertNotIn("forum:9000",{x["event_id"] for x in r["internal_qualified_pool"]})
if __name__=="__main__":unittest.main()
