"""Pure deployment planning tests; no live snapshot or service action."""
import copy,json,tempfile,unittest
from pathlib import Path
from ops.local_release_preflight import evaluate,verified_candidate,HASH_FIELDS,GIB,FLAGS,LIMITS
from ops.build_local_candidate import build

NOW=1798104600
def candidate():
 return dict(kind="source_code_only",files=136,uncompressed_bytes=2070751,archive_bytes=623128,archive_sha256="a"*64,candidate_manifest_sha256="b"*64,
             flags_default_off=dict(FLAGS),production_deploy_authorized=False)
def identity():return dict(zip(HASH_FIELDS,("c"*64,"d"*64,"e"*64)))
def snapshot():
 return dict(schema="release_aggregate_snapshot.v1",mode="synthetic_fixture",observed_at=NOW-30,**identity(),
             service_active=True,panel_unauth_http=401,health_http=200,diagnostic_http=200,legacy_contract_passed=True,
             memory_current_bytes=600*1024*1024,memory_max_bytes=2*GIB,data_bytes=GIB,free_bytes=16*GIB,reserved_install_bytes=GIB,
             preview_flags=dict(FLAGS),local_queue_counts=dict.fromkeys(LIMITS,0),retro_state="blocked_before_requests")
def backup():
 return dict(schema="release_backup_aggregate.v1",mode="synthetic_fixture",created_at=NOW-40,**identity(),archive_sha256="f"*64,
             integrity_ok=True,restore_copy_verified=True,source_unchanged=True,complete=True)

class LocalPreflight(unittest.TestCase):
 def run_plan(self,s=None,b=None,base=None,**kw):
  return evaluate(candidate(),NOW,snapshot=s,reviewed_baseline=base,backup=b,**kw)
 def test_no_live_input_unknown_not_green(self):
  r=self.run_plan();self.assertEqual(r["technical_state"],"incomplete");self.assertEqual(sum(g["state"]=="unknown" for g in r["gates"].values()),10)
  self.assertEqual(r["shadow_capacity"]["state"],"unknown_inputs");self.assertFalse(r["production_deploy_authorized"])
 def test_all_technical_gates_still_require_approval(self):
  r=self.run_plan(snapshot(),backup(),identity(),max_new_cases=28,max_new_generations=56,max_log_rows=7000)
  self.assertEqual(r["technical_state"],"technical_gates_satisfied");self.assertEqual(r["shadow_capacity"]["state"],"within_assumed_bounds")
  self.assertTrue(r["owner_go_ahead_required"]);self.assertFalse(r["shadow_activation_authorized"]);self.assertFalse(r["live_verification_performed_by_this_tool"])
  self.assertEqual(r["input_mode"],"synthetic_fixture")
 def test_stale_and_future_snapshot_block(self):
  for ts in (NOW-301,NOW+1):
   s=snapshot();s["observed_at"]=ts;r=self.run_plan(s,backup(),identity())
   self.assertEqual(r["gates"]["snapshot_freshness"]["state"],"blocked");self.assertEqual(r["technical_state"],"blocked")
 def test_identity_change_and_missing_hash(self):
  s=snapshot();s["db_schema_sha256"]="1"*64;r=self.run_plan(s,backup(),identity())
  self.assertEqual(r["gates"]["baseline_identity"]["state"],"blocked");self.assertEqual(r["gates"]["backup"]["state"],"blocked")
  s["db_schema_sha256"]=None;r=self.run_plan(s,backup(),identity())
  self.assertEqual(r["gates"]["baseline_identity"]["state"],"unknown");self.assertEqual(r["gates"]["backup"]["state"],"unknown")
 def test_http_and_flags_fail_closed(self):
  s=snapshot();s["panel_unauth_http"]=200;s["health_http"]=None;s["preview_flags"]["ARZPULSE_EDITORIAL_WORKSPACE"]=True
  r=self.run_plan(s,backup(),identity());self.assertEqual(r["gates"]["service_health"]["state"],"blocked");self.assertEqual(r["gates"]["flags_off"]["state"],"blocked")
  s=snapshot();s["preview_flags"]["ARZPULSE_EDITORIAL_WORKSPACE"]=None;r=self.run_plan(s,backup(),identity())
  self.assertEqual(r["gates"]["flags_off"]["state"],"unknown")
 def test_storage_and_memory_gate(self):
  for field,value,gate in (("memory_max_bytes",GIB,"memory"),("memory_current_bytes",2*GIB,"memory"),("free_bytes",7*GIB,"storage"),("reserved_install_bytes",1,"storage"),("data_bytes",5*GIB,"storage")):
   s=snapshot();s[field]=value;r=self.run_plan(s,backup(),identity())
   self.assertEqual(r["gates"][gate]["state"],"blocked",(field,r))
  s=snapshot();s["reserved_install_bytes"]=None;r=self.run_plan(s,backup(),identity());self.assertEqual(r["gates"]["storage"]["state"],"unknown")
 def test_capacity_existing_vs_seven_day(self):
  s=snapshot();s["local_queue_counts"]["cycles"]=900;r=self.run_plan(s,backup(),identity())
  self.assertEqual(r["gates"]["queue_row_bounds"]["state"],"blocked")
  s=snapshot();r=self.run_plan(s,backup(),identity(),shadow_interval=300,max_new_cases=28,max_new_generations=56,max_log_rows=7000)
  self.assertEqual(r["technical_state"],"technical_gates_satisfied");self.assertEqual(r["shadow_capacity"]["state"],"not_fit");self.assertFalse(r["shadow_activation_authorized"])
 def test_backup_invalid_and_missing(self):
  for field,value in (("created_at",NOW-3601),("archive_sha256",None),("restore_copy_verified",False),("complete",False)):
   b=backup();b[field]=value;r=self.run_plan(snapshot(),b,identity());self.assertNotEqual(r["gates"]["backup"]["state"],"pass")
 def test_unknown_retro_not_zero_success(self):
  s=snapshot();s["retro_state"]="unknown";r=self.run_plan(s,backup(),identity())
  self.assertEqual(r["gates"]["retro_documented"]["state"],"unknown")
 def test_secret_extra_and_boolean_counter_rejected(self):
  s=snapshot();s["api_key"]="forbidden"
  with self.assertRaises(ValueError):self.run_plan(s,backup(),identity())
  s=snapshot();s["memory_current_bytes"]=False
  with self.assertRaises(ValueError):self.run_plan(s,backup(),identity())
  c=candidate();c["flags_default_off"]["ARZPULSE_CASEV1_PREVIEW"]=0
  with self.assertRaises(ValueError):evaluate(c,NOW)
 def test_actual_candidate_parsed_from_verified_bytes(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/"candidate.zip";build(".","research/local-release-manifest.json",p)
   c=verified_candidate(p);r=evaluate(c,NOW);self.assertEqual(r["candidate_archive_sha256"],c["archive_sha256"])
   self.assertEqual(r["technical_state"],"incomplete")
   p.write_bytes(b"bad")
   with self.assertRaises(Exception):verified_candidate(p)
if __name__=="__main__":unittest.main()
