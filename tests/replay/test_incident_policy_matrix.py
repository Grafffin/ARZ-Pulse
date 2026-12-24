import unittest
from cases.brief.dependencies import digest
from radar_v1.rules.incident_evidence import incident_policy
N=1798104600;S=["pc:one","pc:two","mobile:three"];I="fixture:incident"
def r(kind,i,origin="fixture:one",scope=S[0],payload=None,authority=None,incident=I,at=None):
 d=dict(mode="synthetic",scope=scope,incident_id=incident,kind=kind,at=N-100+i if at is None else at,origin_group=origin,
  source_ref=f"fixture:{scope}:{kind}:{i}",authority_ref=("fixture:role" if kind.startswith("official_") else None) if authority is None else authority,payload=payload or {})
 d["digest"]=digest(d);return d
def run(rows,healthy=True):return incident_policy(rows,now=N,collector_healthy=healthy,configured_scopes=S)
def card(rows,healthy=True):return run(rows,healthy)["cards"][0]
class IncidentMatrix(unittest.TestCase):
 def test_H01_five(self):
  a=r("report_down",1);b=r("probe_down",2);c=r("probe_down",3,"fixture:two")
  for rows,healthy,expected,name in [([a],True,"watch","one short signal"),([b,c],True,"outage_observed","two origins"),([b,r("probe_down",3)],True,"watch","same copy origin"),([b,c],False,"collector_warning","own failure"),([r("official_down",1)],False,"outage_observed","official scoped confirmation")]:
   with self.subTest(name=name):self.assertEqual(card(rows,healthy)["state"],expected)
 def test_H02_five(self):
  a=r("official_down",1);b=r("official_down",2,scope=S[1])
  probes=[r("probe_down",1),r("probe_down",2,"fixture:two"),r("probe_down",3,scope=S[1]),r("probe_down",4,"fixture:two",scope=S[1])]
  good=probes[:2]+[r("probe_down",3,"fixture:three",scope=S[1]),r("probe_down",4,"fixture:four",scope=S[1])]
  for rows,expected,name in [([a,b],True,"explicit scopes"),([a],False,"one scope"),(probes,False,"shared infrastructure"),(good,True,"independent probes"),([a,r("official_down",2,scope=S[1],incident="fixture:other")],False,"different episode")]:
   with self.subTest(name=name):self.assertEqual(bool(run(rows)["multi_scope"]),expected)
  self.assertEqual(run([a,b])["multi_scope"][0]["affected_count"],2);self.assertFalse(run([a,b])["multi_scope"][0]["project_wide_verified"])
 def test_H03_five(self):
  a=r("probe_down",1);b=r("probe_down",2,"fixture:two");ok1=r("probe_ok",3);ok2=r("probe_ok",4)
  official=r("official_down",1);end=r("official_end",5,payload={"incident_ref":I})
  for rows,expected,name in [([a,b,ok1,ok2],True,"two healthy"),([a,b,ok1],False,"one"),([a,b,ok1,ok2,r("probe_down",5)],False,"new failure"),([official,ok1,ok2],False,"official end missing"),([official,ok1,ok2,end],True,"official end")]:
   with self.subTest(name=name):self.assertEqual(card(rows)["recovered"],expected)
  self.assertIsNone(card([a,b,ok1,ok2])["duration_bounds"]["max_seconds"])
 def test_H04_five(self):
  a=r("report_progress_loss",1,payload={"restart_ref":"fixture:restart"})
  def rollback(restart="fixture:restart",scope=S[0],authority=None):return r("official_rollback",3,scope=scope,authority=authority,payload=dict(restart_ref=restart,period_start=N-100,period_end=N-99))
  for rows,expected,name in [([a,rollback()],True,"matched restart"),([a],False,"report only"),([a,rollback("fixture:other")],False,"different restart"),([a,rollback(scope=S[1])],False,"different scope"),([a,rollback(authority="")],False,"no authority")]:
   with self.subTest(name=name):self.assertEqual(any(c["rollback_official"] for c in run(rows)["cards"]),expected)
 def test_H05_five(self):
  future=r("official_maintenance",1,payload=dict(start=N+10,end=N+100,timezone_offset_min=180))
  current=r("official_maintenance",1,payload=dict(start=N-10,end=N+100,timezone_offset_min=180))
  expired=r("official_maintenance",1,payload=dict(start=N-100,end=N-1,timezone_offset_min=180))
  end=r("official_end",5,payload={"incident_ref":I},at=N-1)
  wrong=r("official_end",5,payload={"incident_ref":"fixture:other"},at=N-1)
  for rows,expected,name in [([future],"planned_maintenance","planned"),([current],"maintenance_window","ongoing"),([expired],"maintenance_end_unconfirmed","past deadline"),([expired,end],"maintenance_ended","confirmed end"),([expired,wrong],"maintenance_end_unconfirmed","wrong end")]:
   with self.subTest(name=name):self.assertEqual(card(rows)["state"],expected)
  self.assertFalse(card([current])["confirmed"])
 def test_H06_five(self):
  def comp(ref=I,eligibility="Игровой уровень 3+",scope=S[0]):return r("official_compensation",2,scope=scope,payload=dict(incident_ref=ref,period_start=N-100,period_end=N-99,eligibility=eligibility,delivery="Игровая почта"))
  a=comp();receipt=r("compensation_received",3,payload={"compensation_ref":a["source_ref"]})
  wrong=r("compensation_received",3,payload={"compensation_ref":"fixture:other"})
  for rows,exists,received,name in [([a],True,False,"announced"),([a,receipt],True,True,"receipt reported"),([a,wrong],True,False,"wrong receipt"),([comp("fixture:other")],False,False,"wrong incident"),([comp(eligibility="")],False,False,"terms missing")]:
   with self.subTest(name=name):
    cs=run(rows)["cards"];found=next((x["compensation"] for x in cs if x["compensation"]),None)
    self.assertEqual(found is not None,exists);self.assertEqual(bool(found and found["received_reported"]),received)
    if found:self.assertFalse(found["global_receipt_verified"])
if __name__=="__main__":unittest.main()
