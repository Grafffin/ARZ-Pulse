import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from ops.q2_gateway import serve,COMMAND,MAX_AGE,LIMIT
NOW=1798100000
class Gateway(unittest.TestCase):
 def setUp(self):
    self.t=tempfile.TemporaryDirectory()
    self.root=Path(self.t.name)/"root";self.cache=Path(self.t.name)/"cache"
    self.root.mkdir(mode=0o755);self.cache.mkdir(mode=0o700)
    self.root.chmod(0o755);self.cache.chmod(0o700)
    self.source=self.root/"sample_plan.py";self.source.write_bytes(b"fixture sampler");self.source.chmod(0o644)
    self.expires=self.root/"expires";self.expires.write_text(str(NOW+3600));self.expires.chmod(0o644)
    self.digest=hashlib.sha256(self.source.read_bytes()).hexdigest();self.calls=0
    self.payload=json.dumps(dict(method="q2_bounded_read_only_sample_v1",publication_ready=False,selected=1,items=[{}])).encode()
 def tearDown(self):self.t.cleanup()
 def run_fixture(self,path,f,offset):
    self.calls+=1;self.assertEqual(path,self.source);f.write(self.payload)
 def call(self,**kw):
    opts=dict(command=COMMAND,now=NOW,uid=os.getuid(),sampler_sha=self.digest,runner=self.run_fixture);opts.update(kw)
    return serve(self.root,self.cache,**opts)
 def test_exact_command(self):
    for cmd in ("","bash","q2-sample-v1 --limit 100","q2-sample-v1;cat /etc/passwd","scp -f /etc/passwd"):
        with self.assertRaises(ValueError):self.call(command=cmd)
    self.assertEqual(self.calls,0)
 def test_same_snapshot_once(self):
    self.assertEqual(self.call(),self.payload)
    original=self.payload;self.payload=b"different"
    self.assertEqual(self.call(now=NOW+1),original);self.assertEqual(self.calls,1)
 def test_fixed_pages(self):
    self.call();self.call(command=COMMAND+"-2");self.call(command=COMMAND+"-2");self.assertEqual(self.calls,2)
    with self.assertRaises(ValueError):self.call(command=COMMAND+"-6")
 def test_expire(self):
    self.call()
    with self.assertRaises(ValueError):self.call(now=NOW+3600)
    self.expires.write_text(str(NOW+MAX_AGE+1))
    with self.assertRaises(ValueError):self.call()
 def test_tamper_and_symlink(self):
    self.source.write_bytes(b"different")
    with self.assertRaises(ValueError):self.call()
    self.source.unlink();self.source.symlink_to(self.expires)
    with self.assertRaises(ValueError):self.call()
 def test_invalid_output_no_cache(self):
    for data in (b"",b"bad json",b"x"*(LIMIT+1),json.dumps(dict(method="q2_bounded_read_only_sample_v1",publication_ready=False,selected=61,items=[{}]*61)).encode()):
        self.payload=data
        with self.assertRaises((ValueError,UnicodeError)):self.call()
        self.assertFalse((self.cache/"snapshot.json").exists())
 def test_permissions_and_cache_symlink(self):
    self.cache.chmod(0o755)
    with self.assertRaises(ValueError):self.call()
    self.cache.chmod(0o700)
    (self.cache/"snapshot.json").symlink_to(self.expires)
    with self.assertRaises(ValueError):self.call()
 def test_failure_does_not_cache(self):
    def fail(p,f,offset):f.write(b"partial");raise RuntimeError("fixture")
    with self.assertRaises(RuntimeError):self.call(runner=fail)
    self.assertFalse((self.cache/"snapshot.json").exists())
    self.assertEqual(self.call(),self.payload)
if __name__=="__main__":unittest.main()
