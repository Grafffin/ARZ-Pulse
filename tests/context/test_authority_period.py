import copy
import unittest

from cases.context.authority import assess

NOW=1798104600
POST="a"*64
ROLE="b"*64


def event():
    return dict(author_ref="sub:actor",affected_ref="sub:affected",participant_ref="sub:participant",
                case_ref="case:fixture",server_key="pc:fixture_x",world="pc:world",
                post_doc_key="fixture:reply",post_token=POST,occurred_at=NOW,
                time_precision="second",capability="complaint_decision")


def binding():
    return dict(author_ref="sub:actor",game_id="fixture_game_1",case_ref="case:fixture",
                server_key="pc:fixture_x",world="pc:world",doc_key="fixture:reply",
                source_token=POST,evidence_ref="evd:author",method="stable_game_id")


def role():
    return dict(game_id="fixture_game_1",server_key="pc:fixture_x",world="pc:world",
                capability="complaint_decision",effective_from=NOW-3600,effective_to=None,
                published_at=NOW-3000,state="held",doc_key="fixture:roles",
                source_token=ROLE,evidence_ref="evd:role1")


def run(e=None,b=None,r=None,t=None):
    return assess(event() if e is None else e,binding() if b is None else b,[role()] if r is None else r,
                  {"fixture:reply":POST,"fixture:roles":ROLE} if t is None else t)


class AuthorityPeriod(unittest.TestCase):
    def test_scoped_match_candidate_only(self):
        x=run()
        self.assertTrue(x["author_role_applicable"])
        self.assertEqual(x["state"],"candidate")
        self.assertFalse(x["authority_verified"])
        self.assertEqual(x["authority_refs"],["evd:author","evd:role1"])

    def test_author_vs_affected_and_participant(self):
        for who in ("affected_ref","participant_ref"):
            e=event();e[who]=e["author_ref"]
            self.assertEqual(run(e=e)["reason"],"author_is_involved_party")
        self.assertEqual(run(b=dict(binding(),author_ref="sub:affected"))["reason"],"post_author_binding_missing")

    def test_later_appointment_and_later_roster(self):
        self.assertEqual(run(r=[dict(role(),effective_from=NOW+1)])["reason"],"no_role_at_decision_date")
        self.assertEqual(run(r=[dict(role(),published_at=NOW+1)])["reason"],"role_evidence_incomplete")

    def test_expired_role_exact_end(self):
        self.assertEqual(run(r=[dict(role(),effective_to=NOW)])["reason"],"no_role_at_decision_date")
        self.assertEqual(run(r=[dict(role(),state="revoked")])["reason"],"role_revoked_at_decision_date")

    def test_wrong_game_server_capability(self):
        for change in (dict(game_id="other"),dict(server_key="pc:other"),dict(world="mobile:world"),dict(capability="auction_result")):
            self.assertEqual(run(r=[dict(role(),**change)])["reason"],"no_role_at_decision_date")

    def test_post_revision_and_role_revision(self):
        self.assertEqual(run(t={"fixture:reply":"c"*64,"fixture:roles":ROLE})["reason"],"post_revision_not_current")
        self.assertEqual(run(t={"fixture:reply":POST,"fixture:roles":"c"*64})["reason"],"role_evidence_incomplete")

    def test_alias_or_unbound_actor_not_proof(self):
        self.assertEqual(run(b=dict(binding(),method="nickname"))["reason"],"post_author_binding_missing")
        self.assertEqual(run(b=dict(binding(),case_ref="case:other"))["reason"],"post_author_binding_missing")

    def test_overlapping_role_not_pick_strongest(self):
        a,b=role(),role()
        b.update(doc_key="fixture:roles2",source_token="c"*64,evidence_ref="evd:role2",state="revoked")
        t={"fixture:reply":POST,"fixture:roles":ROLE,"fixture:roles2":"c"*64}
        self.assertEqual(run(r=[a,b],t=t)["reason"],"overlapping_role_records")
        self.assertEqual(run(r=[a,b],t=t),run(r=[b,a],t=t))

    def test_time_precision_and_duplicate(self):
        self.assertEqual(run(e=dict(event(),time_precision="day"))["reason"],"decision_time_unknown")
        r=role()
        self.assertEqual(run(r=[r,r]),run(r=[r]))


if __name__=="__main__":
    unittest.main()
