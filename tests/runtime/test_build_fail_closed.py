"""C2 builder corruption tests, only on disposable copies; no model import."""
import hashlib, pathlib, shutil, subprocess, sys, tempfile, unittest
ROOT=pathlib.Path(__file__).resolve().parents[2]
class BuilderFailClosed(unittest.TestCase):
 def fixture(self,tmp):
  d=pathlib.Path(tmp);(d/'research').mkdir();shutil.copytree(ROOT/'research/model-eval',d/'research/model-eval',ignore=shutil.ignore_patterns('*.b64','__pycache__'))
  shutil.copy2(ROOT/'semantic.py',d/'semantic.py');return d,d/'research/model-eval/build_runtime.py'
 def run_fail(self,d,b):
  original=(d/'semantic.py').read_bytes();r=subprocess.run([sys.executable,str(b)],capture_output=True,text=True)
  self.assertNotEqual(r.returncode,0);self.assertEqual((d/'semantic.py').read_bytes(),original)
 def test_missing_shadow_fragment(self):
  with tempfile.TemporaryDirectory() as t:
   d,b=self.fixture(t);(b.parent/'runtime_parts/story_shadow.pyfrag').write_text('# removed\n');self.run_fail(d,b)
 def test_budget_guard_removed(self):
  with tempfile.TemporaryDirectory() as t:
   d,b=self.fixture(t);p=b.parent/'model_budget_ledger.py';s=p.read_text();old=' or not global_model_reservation_allowed(c,now,reserve)';self.assertIn(old,s);p.write_text(s.replace(old,''));self.run_fail(d,b)
 def test_cap_and_route_drift(self):
  for old,new in [('GLOBAL_MODEL_ROLLING_MICRO=1000000','GLOBAL_MODEL_ROLLING_MICRO=2000000'),(",('forum_shadow','forum_shadow_runs','started')",'')]:
   with self.subTest(old=old),tempfile.TemporaryDirectory() as t:
    d,b=self.fixture(t);p=b.parent/'model_budget_ledger.py';s=p.read_text();self.assertIn(old,s);p.write_text(s.replace(old,new));self.run_fail(d,b)
 def test_all_story_caps_fail_closed(self):
  for filename,old,new in (
   ('story_benchmark.pyfrag','STORY_BENCH_TOTAL_MICRO=20000','STORY_BENCH_TOTAL_MICRO=40000'),
   ('story_shadow.pyfrag','STORY_SHADOW_DAY_MICRO=15000','STORY_SHADOW_DAY_MICRO=30000'),
   ('story_shadow.pyfrag','STORY_SHADOW_LIFETIME_MICRO=50000','STORY_SHADOW_LIFETIME_MICRO=100000')):
   with self.subTest(old=old),tempfile.TemporaryDirectory() as t:
    d,b=self.fixture(t);p=b.parent/'runtime_parts'/filename;s=p.read_text();self.assertIn(old,s);p.write_text(s.replace(old,new));self.run_fail(d,b)
 def test_check_reports_drift_without_write(self):
  with tempfile.TemporaryDirectory() as t:
   d,b=self.fixture(t);p=d/'semantic.py';p.write_bytes(p.read_bytes()+b'\n# drift\n');raw=p.read_bytes();r=subprocess.run([sys.executable,str(b),'--check'],capture_output=True,text=True);self.assertEqual(r.returncode,1);self.assertEqual(p.read_bytes(),raw)
if __name__=='__main__':unittest.main()
