import json,unittest
import test_q2_gateway as base
NOW=base.NOW
from ops.q2_gateway_diag import serve,DIAG_COMMAND
class Diag(unittest.TestCase):
 setUp=base.Gateway.setUp
 tearDown=base.Gateway.tearDown
 run_fixture=base.Gateway.run_fixture
 def call(self,**kw):
    opts=dict(command=DIAG_COMMAND,now=NOW,uid=__import__('os').getuid(),sampler_sha=self.digest,runner=self.run_fixture,diagnostics_reader=self.fake_diag);opts.update(kw)
    return serve(self.root,self.cache,**opts)
 def fake_diag(self):
    self.calls+=1
    return dict(forum_shadow_v7=dict(enabled=True,available=True,totals={"shadow_fact_count":8,"extra_private":999},roles={"original_statement":2},secret="no"),forum_case_reply=dict(families={"known_statement_family":5,"other_secret":2}),raw="do not export")
 def test_exact_command(self):
    for c in ("q2-diagnostics-v1 http://example.com","q2-diagnostics-v1;bash","cat /etc/passwd"):
        with self.assertRaises(ValueError):self.call(command=c)
 def test_whitelist_cache(self):
    a=json.loads(self.call())
    self.assertEqual(a["forum_shadow_v7"]["totals"],{"shadow_fact_count":8})
    self.assertNotIn("secret",repr(a));self.assertNotIn("do not export",repr(a))
    b=json.loads(self.call(now=NOW+299));self.assertEqual(a,b);self.assertEqual(self.calls,1)
    c=json.loads(self.call(now=NOW+300));self.assertEqual(c["checked_at"],NOW+300);self.assertEqual(self.calls,2)
 def test_sampling_preserved_and_expiry(self):
    self.assertEqual(self.call(command="q2-sample-v1"),self.payload)
    self.assertEqual(self.call(command="q2-sample-v1"),self.payload)
    self.assertEqual(self.calls,1)
    with self.assertRaises(ValueError):self.call(now=NOW+3600)
 def test_invalid_response_not_cached(self):
    with self.assertRaises(ValueError):self.call(diagnostics_reader=lambda:{"raw":"private"})
    self.assertFalse((self.cache/"diagnostics.json").exists())
 def test_permissions_and_cache_symlink(self):
    self.cache.chmod(0o755)
    with self.assertRaises(ValueError):self.call()
    self.cache.chmod(0o700);(self.cache/"diagnostics.json").symlink_to(self.expires)
    with self.assertRaises(ValueError):self.call()
if __name__=="__main__":unittest.main()
