"""Scheduling hints order local work, never promote evidence/merge/facts."""
import runpy,unittest,sqlite3,datetime,os
from unittest.mock import patch
from cases.research.observed_queue import ObservedQueue
from cases.research.reference_research_queue import ReferenceResearchQueue,work_reference_once,FAIR_WAIT
from cases.brief.observed_public_references import read_case_public_references
from cases.research.observed_basis import read_current_basis
P=runpy.run_path("tests/test_workspace_observed_pilot.py")

class ReferenceFairness(unittest.TestCase):
 def setUp(self):
  self.f=P["Pilot"]("test_integrated_discovery_admission_two_cycles");self.f.setUp();self.q=ObservedQueue(self.f.path);self.rq=ReferenceResearchQueue(self.q);self.now=self.f.now
 def tearDown(self):self.f.tearDown()
 def put(self,key,stamp=None,trigger=None):
  stamp=self.now if stamp is None else stamp
  b=self.f.read(key,stamp);self.assertIsNotNone(b);self.q.sync(b,stamp,0,trigger)
 def exact(self):
  lead=next(x for x in self.f.discover(set(),self.now,6) if x["case_key"]==P["KEY"])
  b=self.f.admission(lead,self.now);self.assertIsNotNone(b);return b,lead["trigger"]
 def observation(self,key,now):
  with self.f.m.workspace_read_db() as c:
   self.f.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   b=read_current_basis(self.f.m,c,key,now)
   return b,read_case_public_references(self.f.m,c,b["card"],b["dependencies"],now)
 def work(self,stamp=None):
  stamp=self.now if stamp is None else stamp
  r=work_reference_once(self.rq,self.observation,self.f.read,lambda:stamp);self.assertEqual(r["state"],"observed")
  with sqlite3.connect(self.f.path) as c:return c.execute("SELECT case_key FROM observed_reference_runs ORDER BY id DESC LIMIT 1").fetchone()[0]
 def test_exact_native_reference_ahead_of_new_ordinary_case(self):
  self.put("forum:9000");b,t=self.exact();self.q.sync(b,self.now,0,t)
  self.assertEqual(self.work(),P["KEY"]);self.assertEqual(self.work(),"forum:9000")
  self.assertFalse(self.rq.case_history(b,self.now)["current_reference_state_verified"])
 def test_actual_deadline_plan_ahead_of_new_reference_hint(self):
  b,t=self.exact();self.q.sync(b,self.now,0,t)
  m=self.f.m;deadline=datetime.datetime.fromtimestamp(self.now+3600,datetime.timezone.utc).strftime("%d.%m.%Y %H:%M")
  with patch.dict(os.environ,{"ARZPULSE_AUCTION_SCHEDULE_PREVIEW":"local-db-fixture-v1"}):
   with m.db() as c:
    provider=c.execute("SELECT provider FROM forum_details WHERE thread_id='202'").fetchone()[0]
    text="Начальная ставка: 1.000.000 SA$.\nОкончание: "+deadline+" (UTC)"
    m.knowledge_forum_ingest(c,provider,"202","21",1,"original_statement",dict(text_content=text,html_content="<p>"+text+"</p>",create_date=self.now-600),self.now)
    m.editorial_mark_post(c,provider,"202",self.now)
   m.editorial_reconcile(self.now)
   basis=self.f.read("forum:202",self.now)
   self.assertIn("verify_latest_deadline",{x["operation"] for x in basis["plan"]["tasks"]})
   self.q.sync(basis,self.now,0)
   self.assertEqual(self.work(),"forum:202")
   self.assertEqual(self.work(),P["KEY"])
 def test_old_unscanned_is_not_starved_by_new_priority(self):
  self.put("forum:9000")
  b,t=self.exact()
  # Fixture admission records a previously verified reference at a newer time;
  # it is a scheduling hint only, current source facts still get rechecked.
  self.q.sync(b,self.now+FAIR_WAIT,0,t)
  job=self.rq.lease_next(self.now+FAIR_WAIT)["run"]
  self.assertEqual(job["case_key"],"forum:9000")
 def test_every_fourth_slot_reserved_for_overdue_repeat(self):
  for key in ("forum:9000","forum:9001","forum:9002"):self.put(key)
  self.assertEqual([self.work() for _ in range(3)],["forum:9000","forum:9001","forum:9002"])
  stamp=self.now+3600+FAIR_WAIT
  self.put("forum:9003",stamp);self.put("forum:9004",stamp)
  self.assertEqual(self.work(stamp),"forum:9000")
  self.assertEqual(self.work(stamp),"forum:9003");self.assertEqual(self.work(stamp),"forum:9004")
 def test_reservation_falls_back_when_nothing_overdue(self):
  for key in ("forum:9000","forum:9001","forum:9002","forum:9003"):self.put(key)
  self.assertEqual([self.work() for _ in range(4)],["forum:9000","forum:9001","forum:9002","forum:9003"])
if __name__=="__main__":unittest.main()
