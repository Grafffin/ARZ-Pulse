import json,tempfile,unittest,zipfile
from pathlib import Path
from ops.build_local_candidate import build,check,stage,MANIFEST
from ops.local_release_manifest import verify
class Bundle(unittest.TestCase):
 def test_deterministic_source_only(self):
  with tempfile.TemporaryDirectory() as root:
   a=Path(root)/"a.zip";b=Path(root)/"b.zip";dest=Path(root)/"isolated"
   manifest=Path("research/local-release-manifest.json")
   r=build(".",manifest,a);self.assertEqual(r,build(".",manifest,b));self.assertEqual(a.read_bytes(),b.read_bytes());self.assertEqual(r,check(a))
   stage(a,dest);self.assertTrue(verify(dest,json.loads((dest/MANIFEST).read_text())))
   self.assertTrue(all(v is False for v in r["flags_default_off"].values()))
   with self.assertRaises(FileExistsError):stage(a,dest)
   with self.assertRaises(FileExistsError):build(".",manifest,a)
 def test_tampering_and_path(self):
  with tempfile.TemporaryDirectory() as root:
   p=Path(root)/"bad.zip";q=Path(root)/"duplicate.zip"
   with zipfile.ZipFile(p,"w") as z:z.writestr("../outside",b"unsafe")
   with self.assertRaises(ValueError):check(p)
   with zipfile.ZipFile(q,"w") as z:z.writestr(MANIFEST,"{}")
   with self.assertRaises(ValueError):check(q)
   good=Path(root)/"good.zip";bad=Path(root)/"tampered.zip";build(".","research/local-release-manifest.json",good)
   with zipfile.ZipFile(good) as src,zipfile.ZipFile(bad,"w") as dst:
    for name in src.namelist():dst.writestr(name,b"tamper" if name=="app.py" else src.read(name))
   with self.assertRaises(ValueError):check(bad)
   with self.assertRaises(ValueError):stage(p,Path(root)/"unsafe_stage")
   self.assertFalse((Path(root)/"unsafe_stage").exists())
if __name__=="__main__":unittest.main()
