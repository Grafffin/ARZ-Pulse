import unittest
from radar_v1.rules.incidents import incidents
from cases.brief.dependencies import digest
N=1798104600;S=["pc:one","pc:two","pc:three"]
def r(kind,i,origin="one",scope=S[0]):
    d=dict(scope=scope,origin=origin,kind=kind,at=N-100+i,source_ref="fixture:"+str(i)+kind,mode="synthetic");d["digest"]=digest(d);return d
class Incidents(unittest.TestCase):
    def test_scenario6_collector_outage_not_game(self):
        rows=[r("report_down",i) for i in range(5)]
        x=incidents(rows,now=N,collector_healthy=False,configured_scopes=S)
        self.assertTrue(x["collector_warning"]);self.assertEqual(x["affected"],0);self.assertEqual(x["cards"][0]["report_origins"],1)
        rows.append(r("official_down",6))
        y=incidents(rows,now=N,collector_healthy=False,configured_scopes=S)
        self.assertEqual(y["affected"],1);self.assertFalse(y["project_wide_verified"])
    def test_two_probes_recovery(self):
        rows=[r("probe_down",1),r("probe_down",2,"two"),r("probe_ok",3),r("probe_ok",4)]
        self.assertTrue(incidents(rows,now=N,collector_healthy=True,configured_scopes=S)["cards"][0]["recovered"])
        self.assertFalse(incidents(rows[:-1],now=N,collector_healthy=True,configured_scopes=S)["cards"][0]["recovered"])
    def test_official_outage_requires_end(self):
        rows=[r("official_down",1),r("probe_ok",2),r("probe_ok",3)]
        self.assertFalse(incidents(rows,now=N,collector_healthy=True,configured_scopes=S)["cards"][0]["recovered"])
        rows.append(r("official_end",4));self.assertTrue(incidents(rows,now=N,collector_healthy=True,configured_scopes=S)["cards"][0]["recovered"])
    def test_maintenance_and_compensation_not_receipt(self):
        rows=[r("official_maintenance",1),r("official_compensation",2),r("report_progress_loss",3)]
        x=incidents(rows,now=N,collector_healthy=True,configured_scopes=S)["cards"][0]
        self.assertEqual(x["state"],"planned_maintenance");self.assertTrue(x["compensation_announced"]);self.assertFalse(x["compensation_received_reported"]);self.assertFalse(x["rollback_official"])
    def test_no_project_wide_assumption(self):
        rows=[r("official_down",1,scope=S[0]),r("official_down",2,scope=S[1])]
        x=incidents(rows,now=N,collector_healthy=True,configured_scopes=S)
        self.assertEqual((x["affected"],x["observed"],x["configured"]),(2,2,3));self.assertFalse(x["project_wide_verified"])
if __name__=="__main__":unittest.main()
