import importlib.util,json,pathlib,sqlite3,shlex,tempfile,unittest,hashlib
from contextlib import closing
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('pilot',pathlib.Path('ops/install_forum_v8_pilot.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class PilotOperator(unittest.TestCase):
 def test_reviewed_app_sha(self):
  self.assertEqual(hashlib.sha256(m.payload(pathlib.Path('app.py'))).hexdigest(),m.NEW)
  with tempfile.TemporaryDirectory() as td:
   p=pathlib.Path(td)/'app.py';p.write_text('print("bad")')
   with self.assertRaisesRegex(ValueError,'candidate_sha_mismatch'):m.payload(p)
 def test_exact_bounded_service_environment(self):
  l,b=m.lease_and_drop(1798174000,sorted(m.SOURCES));self.assertEqual(l['end']-l['start'],21600);self.assertEqual(l['max_rows'],128);self.assertEqual(len(l['sources']),8)
  lines=b.decode().splitlines()
  self.assertEqual(lines[:2],['[Service]','Environment=ARZPULSE_FORUM_SHADOW_V8=local-shadow-v8-leased-v1'])
  self.assertEqual(json.loads(shlex.split(lines[2].removeprefix('Environment='))[0].split('=',1)[1]),l)
  for v in ([],['forum.3767'],['forum.3630','unknown']):
   with self.assertRaises(ValueError):m.lease_and_drop(1798174000,v)
 def test_wal_copy_closed_independent(self):
  with tempfile.TemporaryDirectory() as td:
   a=pathlib.Path(td)/'live.db';b=pathlib.Path(td)/'backup.db'
   with closing(sqlite3.connect(a)) as c:
    c.execute('pragma journal_mode=wal');c.execute('create table t(v)');c.execute('insert into t values(42)');c.commit()
    m.db_backup(a,b)
    self.assertEqual(c.execute('pragma journal_mode').fetchone()[0],'wal')
    with closing(sqlite3.connect(b)) as x:self.assertEqual(x.execute('select v from t').fetchall(),[(42,)])
    self.assertFalse(any(pathlib.Path(str(b)+s).exists() for s in ('-wal','-shm','-journal')))
 def test_health_and_policy_mismatch(self):
  l,_=m.lease_and_drop(1798174000,['forum.3630'])
  good=dict(enabled=True,publication_ready=False,lease=dict(active=True,policy_sha256=m.sha(json.dumps(l,sort_keys=True,separators=(',',':')).encode()),source_count=1,max_rows=128))
  def http(path,auth=False):
   if path=='/editorial-workspace-v1' and auth:return 200,'рабочие данные · только чтение'.encode()
   if path=='/?page=feed' and auth:return 200,b''
   return 401,b''
  with patch.object(m,'prop',return_value='active'),patch.object(m,'http',side_effect=http):
   with patch.object(m,'diag',return_value={'forum_shadow_v8':good}):self.assertEqual(m.check_health(l)['forum_shadow_v8'],good)
   for changes in (dict(enabled=False),dict(publication_ready=True),dict(lease=dict(good['lease'],max_rows=129)),dict(recorded_cohort={'policy_sha256':'different'})):
    with patch.object(m,'diag',return_value={'forum_shadow_v8':dict(good,**changes)}):
     with self.assertRaises(RuntimeError):m.check_health(l)
if __name__=='__main__':unittest.main()
