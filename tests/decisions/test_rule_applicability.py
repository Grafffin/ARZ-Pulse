import copy
import unittest

from cases.decisions.rule_applicability import compare

NOW=1798104600
TOKEN="a"*64


def event():
    return dict(rule_id="2.3",world="pc:world",server_key="pc:fixture_x",occurred_at=NOW,
                time_precision="second",case_ref="case:fixture",subject_ref="sub:affected",kind="ban",duration_value=30,duration_unit="days",repeat_offense=None)


def row():
    return dict(rule_id="2.3",version="rule:v1",world="pc:world",server_key="pc:fixture_x",
                effective_from=NOW-86400,effective_to=None,doc_key="fixture:rules1",source_token=TOKEN,
                evidence_ref="evd:rule1",kind="ban",unit="days",minimum=3,maximum=7,
                exception={"type":"repeat_offense","minimum":7,"maximum":30,"unit":"days"})


def run(e=None,r=None,tokens=None):
    return compare(event() if e is None else e,[row()] if r is None else r,
                   {"fixture:rules1":TOKEN,"fixture:case2":"c"*64} if tokens is None else tokens)


class RuleApplicability(unittest.TestCase):
    def test_unknown_repeat_never_disproportionality(self):
        r=run()
        self.assertEqual(r["comparison"],"unclear")
        self.assertEqual(r["reason"],"repeat_offense_unknown")
        self.assertEqual(r["ordinary_relation"],"above")
        self.assertFalse(r["violation_verified"])

    def test_explicit_repeat_status_and_units(self):
        e=event();e["repeat_offense"]=False
        self.assertEqual(run(e)["reason"],"repeat_offense_unknown")
        e["repeat_offense_proof"]=dict(doc_key="fixture:case2",source_token="c"*64,evidence_ref="evd:case2",case_ref="case:fixture",subject_ref="sub:affected",server_key="pc:fixture_x")
        self.assertEqual(run(e)["comparison"],"apparent_discrepancy")
        self.assertEqual(run(e)["source_refs"],["evd:rule1","evd:case2"])
        self.assertEqual(run(e,tokens={"fixture:rules1":TOKEN})["reason"],"repeat_offense_unknown")
        bad=copy.deepcopy(e);bad["repeat_offense_proof"]["subject_ref"]="sub:other"
        self.assertEqual(run(bad)["reason"],"repeat_offense_unknown")
        e["repeat_offense"]=True
        self.assertEqual(run(e)["comparison"],"consistent")
        e.update(duration_value=24*7,duration_unit="hours",repeat_offense=False)
        self.assertEqual(run(e)["comparison"],"consistent")
        self.assertFalse(run(e)["duration_verified"])

    def test_overlapping_versions_and_scope(self):
        a,b=row(),row()
        b.update(version="rule:v2",doc_key="fixture:rules2",source_token="b"*64,evidence_ref="evd:rule2",server_key=None)
        t={"fixture:rules1":TOKEN,"fixture:rules2":"b"*64}
        self.assertEqual(run(r=[a,b],tokens=t)["reason"],"overlapping_versions")
        self.assertEqual(run(r=[b,a],tokens=t),run(r=[a,b],tokens=t))
        b["server_key"]="pc:fixture_y"
        self.assertEqual(run(r=[a,b],tokens=t)["version"],"rule:v1")

    def test_exact_time_interval_boundary(self):
        a,b=row(),row()
        a["effective_to"]=NOW
        b.update(version="rule:v2",doc_key="fixture:rules2",source_token="b"*64,evidence_ref="evd:rule2",effective_from=NOW)
        t={"fixture:rules1":TOKEN,"fixture:rules2":"b"*64}
        self.assertEqual(run(r=[a,b],tokens=t)["version"],"rule:v2")

    def test_wrong_rule_world_kind_and_stale(self):
        for change in (dict(rule_id="2.30"),dict(world="mobile:world"),dict(kind="mute"),dict(server_key="pc:other")):
            r=dict(row(),**change)
            self.assertEqual(run(r=[r])["reason"],"applicable_version_not_found")
        self.assertEqual(run(tokens={"fixture:rules1":"b"*64})["reason"],"version_evidence_incomplete")

    def test_conflicting_same_token_and_missing_evidence(self):
        a=row();b=dict(a,maximum=8)
        self.assertEqual(run(r=[a,b])["reason"],"version_evidence_incomplete")
        self.assertEqual(run(r=[b,a]),run(r=[a,b]))
        del a["evidence_ref"]
        self.assertEqual(run(r=[a])["reason"],"version_evidence_incomplete")

    def test_unknown_time_and_permanent(self):
        e=event();e["time_precision"]="day"
        self.assertEqual(run(e)["reason"],"event_time_unknown")
        e=event();e.update(duration_unit="permanent",duration_value=None)
        self.assertEqual(run(e)["reason"],"duration_unknown_or_unsupported")

    def test_unsupported_exception_and_invalid_range(self):
        r=row();r["exception"]["type"]="special_permission"
        self.assertEqual(run(r=[r])["reason"],"exception_unsupported")
        self.assertEqual(run(r=[dict(row(),maximum=2)])["reason"],"version_evidence_incomplete")

    def test_duplicate_identical_version(self):
        a=row()
        self.assertEqual(run(r=[a,a]),run(r=[a]))


if __name__=="__main__":
    unittest.main()
