import copy
import unittest

from events.source_links import verify_appeal_link
from test_source_links import record,observation,NOW


class AppealLinks(unittest.TestCase):
    def setUp(self):
        self.target=record("forum","forum.synthetic","102","https://forum.arizona-rp.com/threads/101/post-102",pub=998000)
        self.source=record("forum","forum.synthetic","201","https://forum.arizona-rp.com/threads/200/post-201",pub=999000)
        self.obs=observation(self.source,self.target,"forum_appeal_reference")
        self.a=dict(episode_id="episode:appeal",role="appeal",subject_ref="sub:affected",measure_ref="measure:ban1",case_ref="case:appeal",
                    evidence_ref=self.source["signal"]["evidence_refs"][0],reported_outcome="revoked",outcome_evidence_ref=self.source["signal"]["evidence_refs"][0])
        self.b=dict(episode_id="episode:decision",role="decision",subject_ref="sub:affected",measure_ref="measure:ban1",case_ref="case:original",
                    evidence_ref=self.target["signal"]["evidence_refs"][0],reported_outcome="upheld",outcome_evidence_ref=self.target["signal"]["evidence_refs"][0])

    def check(self,status,reason):
        r=verify_appeal_link(self.source,self.target,self.obs,self.a,self.b,now=NOW)
        self.assertEqual((r["status"],r["reason"]),(status,reason),r)
        self.assertFalse(r["sanction_cancelled"] or r["authority_verified"] or r["publication_ready"])
        self.assertIsNone(r["merge_args"])
        return r

    def test_exact_appeal_separate_outcome(self):
        r=self.check("eligible","exact_case_measure_relation")["relation"]
        self.assertEqual(r["relationship"],"appeals")
        self.assertEqual(r["target_reported_outcome"],"upheld")
        self.assertEqual(r["reported_appeal_outcome"],"revoked")
        self.assertNotEqual(r["source_episode"],r["target_episode"])

    def test_different_measure_same_thread(self):
        self.source["url"]="https://forum.arizona-rp.com/threads/101/post-201"
        self.obs["source_url"]=self.source["url"]
        self.a["measure_ref"]="measure:mute1"
        self.check("blocked","different_measure")
        self.a["measure_ref"]="measure:ban1";self.a["subject_ref"]="sub:other"
        self.check("blocked","different_subject")

    def test_unknown_binding_no_merge(self):
        self.a["measure_ref"]=None
        self.check("candidate","unknown_subject_or_measure")
        self.a["measure_ref"]="measure:ban1";self.a["evidence_ref"]="evd:foreign"
        self.check("candidate","episode_binding_unverified")

    def test_updated_or_disabled(self):
        self.target["signal"]["revision"]=2
        self.check("blocked","revision_mismatch")
        self.target["signal"]["revision"]=1;self.target["current"]=False
        self.check("blocked","not_current")

    def test_thread_only_not_exact(self):
        self.obs["citation_url"]="https://forum.arizona-rp.com/threads/101/"
        self.check("candidate","target_or_source_url_not_exact")

    def test_correction_not_merged(self):
        self.a["role"]="correction";self.obs["kind"]="forum_correction_reference"
        r=self.check("eligible","exact_case_measure_relation")
        self.assertEqual(r["relation"]["relationship"],"corrects")
        self.a["outcome_evidence_ref"]="evd:foreign"
        self.check("candidate","outcome_binding_unverified")

    def test_unknown_outcome_does_not_export_unbound_string(self):
        self.a["reported_outcome"]="unknown"
        self.a["outcome_evidence_ref"]="foreign string"
        self.check("candidate","outcome_binding_unverified")
        self.a["outcome_evidence_ref"]=None
        self.assertEqual(self.check("eligible","exact_case_measure_relation")["relation"]["reported_appeal_outcome"],"unknown")

    def test_cross_server_and_direction(self):
        self.target["signal"]["server"]["key"]="other"
        self.check("blocked","server_mismatch")
        self.target["signal"]["server"]["key"]="drake"
        self.target["signal"]["published_at"]=999800
        self.check("blocked","invalid_direction")


if __name__=="__main__":
    unittest.main()
