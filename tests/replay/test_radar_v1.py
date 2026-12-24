import copy,json,unittest
from pathlib import Path
from radar_v1 import RadarSession
from radar_v1.demo import build_radar_demo
from radar_v1.render import radar_preview_html

HERE=Path(__file__).resolve().parent
SPEC=json.loads((HERE/'scenarios.json').read_text())['scenarios']
def step(name,index=0):return {k:copy.deepcopy(next(x for x in SPEC if x['id']==name)['steps'][index][k]) for k in ('now','signals','links','engagement')}
class RadarIntegration(unittest.TestCase):
 def test_fixture_alert_and_diffusion(self):
  r=build_radar_demo();burst,copies=[s['result'] for s in r['scenarios']];self.assertEqual([len(burst['alerts']),len(copies['alerts'])],[1,0]);self.assertEqual(copies['aggregates']['1h']['repeated_copy_count'],9);self.assertEqual(copies['aggregates']['1h']['known_origin_count'],1)
  self.assertTrue(all(e['confidence_score'] is None and not e['publication_ready'] for s in r['scenarios'] for e in s['result']['events']));self.assertIn('Синтетический'.lower(),radar_preview_html(r).lower())
 def test_history_and_replay(self):
  r=RadarSession(mode='synthetic');s=step('short_burst');first=r.advance(s);old=r.dump();history=r.history
  second=r.advance(s);self.assertEqual(r.history,history);self.assertFalse(second['alerts']);self.assertEqual(first['events'],second['events'])
  n=RadarSession.load(r.dump());self.assertEqual(r.dump(),n.dump());self.assertEqual(n.history,r.history)
  aged=n.advance(dict(now=s['now']+90000,signals=[],links=[],engagement=[]));self.assertFalse(aged['alerts']);self.assertEqual(aged['aggregates']['24h']['current_signal_count'],0);self.assertGreater(len(n.history),len(history));self.assertEqual(aged['events'][0]['event_id'],first['events'][0]['event_id'])
 def test_source_withdrawal_removes_stale_members(self):
  r=RadarSession(mode='synthetic');first=r.advance(step('deletion_late'));eid=first['events'][0]['event_id'];r.advance(step('deletion_late',1));x=r.advance(step('deletion_late',2));self.assertEqual(x['events'][0]['event_id'],eid);self.assertEqual(x['events'][0]['state'],'withdrawn');self.assertFalse(x['events'][0]['evidence_refs']);self.assertEqual(x['signals'][0]['status'],'deleted')
 def test_transactional_invalid_step_and_tamper(self):
  r=RadarSession(mode='synthetic');s=step('short_burst');r.advance(s);before=r.dump()
  bad=copy.deepcopy(s);bad['signals'][0]['source_id']='personal:nonfixture';
  with self.assertRaises(ValueError):r.advance(bad)
  self.assertEqual(r.dump(),before)
  bad=copy.deepcopy(s);bad['engagement']=[{'member':{'source_id':'fixture:x'},'views':-1,'observed_at':s['now']}]
  with self.assertRaises(ValueError):r.advance(bad)
  self.assertEqual(r.dump(),before)
  blob=json.loads(before);blob['payload']['signal_ops']=0
  with self.assertRaises(ValueError):RadarSession.load(json.dumps(blob))
 def test_live_rejected_and_no_confidence_from_score(self):
  with self.assertRaises(ValueError):RadarSession(mode='live')
  r=RadarSession(mode='synthetic');v=r.advance(step('high_hype_no_authority'));self.assertEqual(v['events'][0]['hype_score'],100);self.assertIsNone(v['events'][0]['confidence_score']);self.assertFalse(v['alerts'])
 def test_scope_and_unknown_origins(self):
  for key in ('server_collision','unknown_origins','similarity_only'):
   r=RadarSession(mode='synthetic');v=r.advance(step(key));self.assertFalse(v['alerts']);self.assertTrue(all(e['confidence_score'] is None for e in v['events']))
  r=RadarSession(mode='synthetic');v=r.advance(step('server_collision'));self.assertEqual(len(v['events']),2);self.assertEqual(len(v['scope_activity']['scopes']),2)
if __name__=='__main__':unittest.main()
