import copy
import json
from pathlib import Path
import unittest
from cases.research.plan import research_checks,plan_digest
ROOT=Path(__file__).resolve().parents[2]

def fixture():
    return json.loads((ROOT/"contracts/case_v1.synthetic.json").read_text())

def by_kind(p,caps=()):
    return {x["kind"]:x for x in research_checks(p,capabilities=caps)}

class TestPlan(unittest.TestCase):
    def test_default_off_externals(self):
        p=fixture();r=by_kind(p)
        self.assertEqual(r["verify_anchor"]["state"],"due")
        self.assertEqual(r["search_local_case_index"]["state"],"blocked")
        self.assertEqual(r["verify_game_scope"]["state"],"blocked")
        self.assertNotIn("verify_asset_reference",r)
        self.assertTrue(all("alias" not in str(x) for x in r.values()))
    def test_current_anchor_required(self):
        p=fixture()
        for e in p["evidence"]:e["state"]="withdrawn"
        r=by_kind(p,("local_index","exact_reply","case_game_scope"))
        self.assertEqual(list(r),["verify_anchor"]);self.assertEqual(r["verify_anchor"]["state"],"blocked")
    def test_reply_absence_and_capability(self):
        p=fixture();p["claims"]=[x for x in p["claims"] if x["predicate"]!="decision"]
        self.assertEqual(by_kind(p)["read_current_reply"]["state"],"blocked")
        self.assertEqual(by_kind(p,("exact_reply",))["read_current_reply"]["state"],"due")
    def test_game_context_not_broad_lookup(self):
        p=fixture();p["claims"].append(dict(predicate="asset_relation",subject=p["character_ref"]["ref"],server_key=p["server"]["key"],state="reported",evidence_refs=p["trigger"]["evidence_refs"],value={}))
        self.assertEqual(by_kind(p,("asset_reference",))["verify_asset_reference"]["state"],"blocked")
        p["character_ref"]["method"]="stable_game_id";p["character_ref"]["game_id"]="fixture:42"
        self.assertEqual(by_kind(p,("asset_reference",))["verify_asset_reference"]["state"],"due")
        p["claims"][-1]["server_key"]="pc:other"
        self.assertEqual(by_kind(p,("asset_reference",))["verify_asset_reference"]["state"],"blocked")
    def test_exact_appeal_reference_only(self):
        p=fixture();a=next(x for x in p["claims"] if x["predicate"]=="appeal")
        a["value"]["case_link"]="https://unrelated.example/profile/123"
        self.assertNotIn("follow_exact_case_reference",by_kind(p,("exact_case_reference",)))
        a["value"]["case_link"]="https://example.invalid/fixture/appeal"
        self.assertEqual(by_kind(p,("exact_case_reference",))["follow_exact_case_reference"]["state"],"due")
    def test_revision_bound_digest(self):
        p=fixture();a=research_checks(p);d=plan_digest(p,a)
        self.assertEqual(d,plan_digest(copy.deepcopy(p),a))
        p["input_digest"]="0"*64;self.assertNotEqual(d,plan_digest(p,a))
    def test_reject_unknown_routes(self):
        with self.assertRaises(ValueError):research_checks(fixture(),capabilities=("search_real_identity",))
if __name__=="__main__":unittest.main()
