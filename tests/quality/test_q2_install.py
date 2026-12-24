import base64
import hashlib
import unittest
from unittest.mock import patch
from ops.install_q2_gateway import _pubkey,install
PUB="ssh-ed25519 "+base64.b64encode(b"\0\0\0\x0bssh-ed25519\0\0\0 "+b"x"*32).decode()+" arzpulse-q2-readonly-v1"
class Installer(unittest.TestCase):
 def test_key_format(self):
    self.assertEqual(len(_pubkey(PUB)),68)
    for bad in (PUB+"\n",PUB.replace("ssh-ed25519","ssh-rsa",1),"restrict "+PUB,PUB+" anything"):
        with self.assertRaises(ValueError):_pubkey(bad)
 def test_nonroot(self):
    with patch("ops.install_q2_gateway.os.geteuid",return_value=1000):
        with self.assertRaisesRegex(ValueError,"root_operator_required"):install(PUB,b"a",b"b",hashlib.sha256(b"a").hexdigest())
 def test_hash_mismatch_before_any_install(self):
    with patch("ops.install_q2_gateway.os.geteuid",return_value=0),patch("ops.install_q2_gateway._safe_dir") as paths:
        with self.assertRaisesRegex(ValueError,"hash_mismatch"):install(PUB,b"a",b"b","0"*64)
        paths.assert_not_called()
if __name__=="__main__":unittest.main()
