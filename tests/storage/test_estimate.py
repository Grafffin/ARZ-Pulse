import json,sqlite3,unittest
from storage.estimate import estimate_message_batch,archive_admission_preview
from storage.policy import Snapshot,DATA_CAP,FREE_FLOOR,MIB

class EstimateTests(unittest.TestCase):
 def setUp(self):
  self.c=sqlite3.connect(':memory:');self.c.execute('CREATE TABLE messages(chat INTEGER,id INTEGER,ts INTEGER,text TEXT,media INTEGER)')
 def tearDown(self):self.c.close()
 def test_conservative_json_bound_and_no_bodies(self):
  rows=[(1,2,10,'изолированный\\\n\x01😀',0),(1,3,11,None,1),(1,4,99,'not due',0)];self.c.executemany('INSERT INTO messages VALUES(?,?,?,?,?)',rows)
  o=estimate_message_batch(self.c,20);self.assertEqual(o['row_count'],2);actual=sum(len((json.dumps(r,ensure_ascii=False)+'\n').encode()) for r in rows[:2]);self.assertGreaterEqual(o['raw_upper_bound_bytes'],actual);self.assertNotIn('изолированный',str(o))
 def test_unknown_growth_blocks(self):
  self.c.execute('INSERT INTO messages VALUES(1,2,10,\'fixture\',0)');p=archive_admission_preview(self.c,Snapshot(0,FREE_FLOOR+MIB*100),20);self.assertFalse(p['archive_allowed']);self.assertIn('growth_bound_unknown',p['reasons']);self.assertFalse(p['can_mutate'])
 def test_near_cap_no_predicted_savings(self):
  self.c.execute('INSERT INTO messages VALUES(1,2,10,\'fixture\',0)');p=archive_admission_preview(self.c,Snapshot(DATA_CAP-200,FREE_FLOOR+100*MIB),20,db_growth_bytes=0,other_inflight_bytes=0);self.assertFalse(p['archive_allowed']);self.assertIn('data_cap',p['reasons']);self.assertGreater(p['projected_data_bytes'],DATA_CAP);self.assertFalse(p['can_mutate'])
 def test_allowed_estimate_never_grants_mutation(self):
  self.c.execute('INSERT INTO messages VALUES(1,2,10,\'fixture\',0)');p=archive_admission_preview(self.c,Snapshot(10*MIB,FREE_FLOOR+1000*MIB),20,db_growth_bytes=MIB,other_inflight_bytes=MIB);self.assertTrue(p['archive_allowed']);self.assertFalse(p['can_mutate'])
 def test_oversized_oldest_pauses_instead_of_skipping(self):
  self.c.execute('INSERT INTO messages VALUES(1,2,10,?,0)',('я'*100000,));self.c.execute('INSERT INTO messages VALUES(1,3,11,\'fixture\',0)');p=estimate_message_batch(self.c,20);self.assertEqual(p['row_count'],0);self.assertEqual(p['reason'],'oversize_row');self.assertTrue(p['batch_truncated'])
 def test_limit_and_order(self):
  self.c.executemany('INSERT INTO messages VALUES(?,?,?,?,?)',[(1,i,10+i,'fixture',0) for i in range(4)]);p=estimate_message_batch(self.c,20,limit=2);self.assertEqual(p['row_count'],2);self.assertTrue(p['batch_truncated'])
if __name__=='__main__':unittest.main()
