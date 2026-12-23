import tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import local_queue as w
import video_radar as v
class TestQueue(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  self.source=self.root/'test.wav'
  v.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440','-t','1',str(self.source)],20)
  self.q=w.Queue(self.root/'queue')
 def tearDown(self):self.tmp.cleanup()
 def job(self,n='x'):return self.q.enqueue('local:'+n,self.source,'owner')
 def test_restart_dedupe_and_single(self):
  a=self.job();self.assertEqual(w.Queue(self.q.root).enqueue('local:x',self.source,'owner'),a)
  self.job('y');j=self.q.claim(1000);self.assertIsNotNone(j)
  self.assertIsNone(self.q.claim(1001));self.q.cancel(j['id']);self.assertIsNone(self.q.claim(1002))
  self.q.finish(j,'cancelled');self.assertEqual(self.q.state(j['id']),'cancelled')
  self.assertIsNotNone(self.q.claim(1003))
 def test_expired_lease(self):
  a=self.job();one=self.q.claim(1000);two=w.Queue(self.q.root).claim(1000+w.LEASE)
  self.assertEqual(one['id'],two['id']);self.assertEqual(two['attempts'],2)
 def test_pause_no_attempt(self):
  a=self.job()
  with patch.object(self.q,'resource_ok',return_value=False):self.assertEqual(w.tick(self.q,'model'),'resources_paused')
  self.assertEqual(self.q.status()[0]['attempts'],0)
 def test_bad_rights_and_source(self):
  with self.assertRaises(ValueError):self.q.enqueue('https://evil',self.source,'owner')
  with self.assertRaises(ValueError):self.q.enqueue('local:x',self.source,'unknown')
 def test_retry_limit(self):
  j=self.job()
  for i in range(w.MAX_ATTEMPTS):
   row=self.q.claim(int(time.time())+1000+i*1000);self.q.finish(row,'worker_failed')
  self.assertEqual(self.q.state(j),'failed')
 def test_source_change(self):
  a=self.job();self.source.write_bytes(b'changed')
  with patch.object(self.q,'resource_ok',return_value=True):self.assertEqual(w.tick(self.q,'model'),'worker_validation_failed')
  self.assertEqual(self.q.state(a),'retry')
if __name__=='__main__':unittest.main()
