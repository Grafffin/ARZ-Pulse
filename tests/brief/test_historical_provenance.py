import copy
import unittest
from cases.brief.historical import historical_reference
from cases.brief.dependencies import digest

class HistoricalGate(unittest.TestCase):
    def setUp(self):
        # Fabricated values demonstrate denial paths only; no approved registry.
        self.obs=dict(source_url="https://forum.arizona-rp.com/threads/9000/post-910000",
                      event_id="forum:9000",source_token="a"*64,captured_at=1798104600,
                      revision=1,archive_sha256="b"*64,origin="synthetic_fixture")
        self.registry=[dict(self.obs,allowed_use="historical_case_reference_only",attestation_ref="c"*64)]
    def test_default_no_registry(self):
        with self.assertRaisesRegex(ValueError,"not_approved"):historical_reference(self.obs)
    def test_self_supplied_manifest_without_pin(self):
        with self.assertRaisesRegex(ValueError,"not_approved"):historical_reference(self.obs,registry=self.registry)
    def test_wrong_pin(self):
        with self.assertRaisesRegex(ValueError,"mismatch"):historical_reference(self.obs,registry=self.registry,trusted_registry_sha256="d"*64)
    def test_synthetic_never_promoted_even_with_test_pin(self):
        with self.assertRaisesRegex(ValueError,"scope_or_origin"):historical_reference(self.obs,registry=self.registry,trusted_registry_sha256=digest(self.registry))
    def test_relabel_does_not_match_attestation(self):
        with self.assertRaisesRegex(ValueError,"not_attested"):historical_reference(dict(self.obs,origin="retained_public_observation"),registry=self.registry,trusted_registry_sha256=digest(self.registry))
    def test_raw_or_extra_rejected(self):
        with self.assertRaisesRegex(ValueError,"shape"):historical_reference(dict(self.obs,body="hidden"),registry=self.registry,trusted_registry_sha256=digest(self.registry))
    def test_registry_mutation_rejected(self):
        pin=digest(self.registry); self.registry[0]["source_token"]="e"*64
        with self.assertRaisesRegex(ValueError,"mismatch"):historical_reference(self.obs,registry=self.registry,trusted_registry_sha256=pin)
    def test_wrong_topic_rejected(self):
        with self.assertRaisesRegex(ValueError,"scope_or_origin"):historical_reference(dict(self.obs,event_id="forum:9001"),registry=self.registry,trusted_registry_sha256=digest(self.registry))

if __name__=="__main__":unittest.main()
