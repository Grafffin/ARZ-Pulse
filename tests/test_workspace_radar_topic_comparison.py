"""Actual SQLite adjacent retained topic windows and collector state."""
import runpy,tempfile,unittest,sqlite3
from unittest.mock import patch
from editorial_ui.radar_intake import read_radar_intake,unique_public_peers
from editorial_ui.radar_render import radar_html
F=runpy.run_path("tests/test_workspace_radar_intake.py")
B=runpy.run_path("tests/performance/bench_history.py")
P1=-1001234567891;P2=-1001234567892;P3=-1001234567893
class Comparison(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.m=B["fixture_app"](self.tmp.name);self.now=B["NOW"]
  with self.m.db() as c:
   F["source"](self.m,c,"fixture_public_a",P1,self.now);F["source"](self.m,c,"fixture_public_b",P2,self.now);F["source"](self.m,c,"fixture_excluded",P3,self.now,"excluded")
   self.put(c,P1,1,-900,"Бан") # inclusive previous end
   self.put(c,P2,2,-1200,"Аукцион")
   self.put(c,P1,3,-901,"Ничего нового")
   self.put(c,P1,4,-899,"Бан")
   self.put(c,P2,5,-10,"Бан")
   self.put(c,P1,6,0,"Сбой")
   self.put(c,P1,7,-1800,"Аукцион") # outside both
   self.put(c,P1,8,1,"Аукцион") # future
   self.put(c,P3,9,-10,"Бан PRIVATE_EXCLUDED")
 def tearDown(self):self.m.c.close();self.tmp.cleanup()
 def put(self,c,peer,mid,offset,body,rev=1,deleted=0,edit=0):
  F["message"](c,peer,mid,self.now+offset+10,body,rev=rev,deleted=deleted,edit=edit)
 def read(self,limit=1000,compare=True):
  with self.m.workspace_read_db() as c:
   c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
   return read_radar_intake(self.m,c,self.now,limit=limit,compare=compare)
 def test_equal_adjacent_windows_with_clean_current_retained_evidence(self):
  r=self.read();v=r["topic_comparison"];h=r["collector_health"]
  self.assertEqual(h["states"],{"fresh_recorded_success":2});self.assertTrue(h["all_fresh_recorded_success"]);self.assertFalse(h["continuous_coverage_proven"]);self.assertIsNone(h["game_outage_confirmed"])
  self.assertEqual(v["previous"]["start_exclusive"],self.now-1800);self.assertEqual(v["previous"]["end_inclusive"],self.now-900);self.assertEqual(v["current"]["start_exclusive"],self.now-900);self.assertEqual(v["current"]["end_inclusive"],self.now)
  self.assertEqual(v["previous"]["inspected"],3);self.assertEqual(v["current"]["inspected"],3);self.assertEqual(v["previous"]["valid_texts"],3)
  self.assertTrue(v["local_count_difference_available"]);self.assertEqual(v["reasons"],[])
  by={x["topic"]:x for x in v["rows"]}
  self.assertEqual(by["moderation"]["previous"]["messages"],1);self.assertEqual(by["moderation"]["current"]["messages"],2);self.assertEqual(by["moderation"]["current"]["distinct_exact_texts"],1);self.assertEqual(by["moderation"]["delta_observed_messages"],1)
  self.assertEqual(by["auction"]["current"]["messages"],0);self.assertEqual(by["auction"]["delta_observed_messages"],-1)
  self.assertEqual(by["outage"]["delta_observed_messages"],1)
  self.assertIsNone(v["growth_rate"]);self.assertIsNone(v["real_event_count"]);self.assertFalse(v["historical_snapshot_reconstructed"])
  self.assertNotIn("PRIVATE",repr(v));self.assertNotIn("hash",repr(v));self.assertNotIn("fixture_public",repr(v))
  html=radar_html(r);self.assertIn("Соседние окна",html);self.assertIn("Разница только среди сохранённых наблюдений",html);self.assertIn("Состояние локального сбора",html)
  self.assertIsNone(self.read(compare=False)["topic_comparison"])
 def test_late_edit_unknown_revision_withdrawal_and_nontext_block_delta(self):
  with self.m.db() as c:
   self.put(c,P1,10,-1000,"Бан",rev=2,edit=self.now-10)
   self.put(c,P2,11,-1000,"Аукцион",rev=2,edit=0)
   self.put(c,P2,12,-1000,"Бан",deleted=1)
   self.put(c,P1,13,-1000,"Сбой",rev=None)
   self.put(c,P2,14,-10,"  ")
  v=self.read()["topic_comparison"]
  self.assertFalse(v["local_count_difference_available"]);self.assertIn("previous_observation_gaps",v["reasons"]);self.assertIn("current_observation_gaps",v["reasons"])
  self.assertEqual(v["previous"]["temporal_exclusions"],{"edit_after_window":1,"edit_timestamp_unknown":1,"withdrawn_current":1,"revision_unknown":1})
  self.assertEqual(v["current"]["content_gaps"],1);self.assertEqual(v["previous"]["topic_messages"],2)
  self.assertTrue(all(x["delta_observed_messages"] is None for x in v["rows"]))
 def test_missing_window_and_independent_caps(self):
  r=self.read(limit=3)["topic_comparison"];self.assertTrue(r["local_count_difference_available"])
  with self.m.db() as c:self.put(c,P2,15,-901,"Аукцион")
  r=self.read(limit=3)["topic_comparison"]
  self.assertFalse(r["current"]["limited"]);self.assertTrue(r["previous"]["limited"]);self.assertEqual(r["reasons"],["previous_sample_limited"])
  with self.m.db() as c:c.execute("DELETE FROM messages WHERE ts<=?",(self.now-900,))
  v=self.read()["topic_comparison"];self.assertIn("previous_no_valid_observations",v["reasons"]);self.assertTrue(all(x["delta_observed_messages"] is None for x in v["rows"]))
 def test_source_error_and_stale_are_not_game_outage(self):
  with self.m.db() as c:
   c.execute("UPDATE sources SET status='FixtureFailureSecret',checked=?,success=? WHERE peer=?",(self.now,self.now-100,P1))
   c.execute("UPDATE sources SET status='Опрос OK',checked=?,success=? WHERE peer=?",(self.now-3600,self.now-3600,P2))
  r=self.read();h=r["collector_health"];v=r["topic_comparison"]
  self.assertEqual(h["states"],{"collector_error_recorded":1,"stale_success":1});self.assertIsNone(h["game_outage_confirmed"]);self.assertNotIn("FixtureFailureSecret",repr(h))
  self.assertEqual(v["reasons"],["collector_freshness_incomplete"]);self.assertTrue(all(x["delta_observed_messages"] is None for x in v["rows"]))
  with self.m.db() as c:c.execute("UPDATE sources SET status='FloodWait 900s' WHERE peer=?",(P1,))
  self.assertEqual(self.read()["collector_health"]["states"],{"provider_pause":1,"stale_success":1})
  with self.m.db() as c:c.execute("UPDATE sources SET status='Очередь: продолжение' WHERE peer=?",(P1,))
  self.assertEqual(self.read()["collector_health"]["states"],{"partial_poll":1,"stale_success":1})
 def test_alias_or_cap_blocks_comparison_and_exact_admission(self):
  with patch.object(self.m,"editorial_observed_tg_handles",return_value=["fixture_public_a","fixture_alias","fixture_public_b"]),patch.object(self.m,"editorial_tg_public_peer",side_effect=lambda c,h:P2 if h=="fixture_public_b" else P1):
   r=self.read();self.assertEqual(r["ambiguous_peer_count"],1);self.assertEqual(r["eligible_sources"],1);self.assertIn("source_selection_limited",r["topic_comparison"]["reasons"])
  handles=["fixture_public_a","fixture_public_b"]+[f"fixture_dummy_{i}" for i in range(511)]
  with patch.object(self.m,"editorial_observed_tg_handles",return_value=handles):
   r=self.read();self.assertTrue(r["source_selection_limited"]);self.assertIn("source_selection_limited",r["topic_comparison"]["reasons"])
   with self.m.workspace_read_db() as c:
    c.execute("PRAGMA query_only=ON");c.execute("BEGIN");self.assertEqual(unique_public_peers(self.m,c),{})
  with self.m.db() as c:c.execute("UPDATE catalog SET payload=json_set(payload,'$.status','excluded') WHERE platform='tg'")
  r=self.read();self.assertFalse(r["available"]);self.assertIsNone(r["topic_comparison"]["current"]);self.assertFalse(r["topic_comparison"]["local_count_difference_available"]);self.assertEqual(r["collector_health"]["eligible_channels"],0)
if __name__=="__main__":unittest.main()
