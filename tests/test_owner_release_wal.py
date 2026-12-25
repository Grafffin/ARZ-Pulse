"""Reproduce installer staging WAL disappearance without a production DB."""
import contextlib,importlib.util,pathlib,sqlite3,tempfile,unittest
s=importlib.util.spec_from_file_location("owner_release","ops/install_owner_release.py")
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class CopyWAL(unittest.TestCase):
 def test_live_wal_snapshot_closes_destination_sidecars(self):
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);src=root/"source.db";dst=root/"pulse.db"
   with contextlib.closing(sqlite3.connect(src)) as writer:
    writer.execute("pragma journal_mode=wal");writer.execute("create table messages(id integer primary key)");writer.execute("insert into messages values(1)");writer.commit()
    self.assertTrue(pathlib.Path(str(src)+"-wal").exists())
    m.backup_db(src,dst)
    self.assertFalse(pathlib.Path(str(dst)+"-wal").exists());self.assertFalse(pathlib.Path(str(dst)+"-shm").exists())
    self.assertEqual(writer.execute("pragma journal_mode").fetchone()[0],"wal")
    writer.execute("insert into messages values(2)");writer.commit()
    with contextlib.closing(sqlite3.connect(dst,uri=False)) as copy:
     self.assertEqual(copy.execute("pragma journal_mode").fetchone()[0],"delete")
     self.assertEqual(copy.execute("select count(*) from messages").fetchone()[0],1)
     self.assertEqual(copy.execute("pragma quick_check").fetchone()[0],"ok")
 def test_repeated_copy_and_chown_walk_stable(self):
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);src=root/"source.db";stage=root/"stage";stage.mkdir()
   with contextlib.closing(sqlite3.connect(src)) as writer:
    writer.execute("pragma journal_mode=wal");writer.execute("create table t(x)");writer.commit()
    for i in range(20):
     writer.execute("insert into t values(?)",(i,));writer.commit()
     dst=stage/("pulse"+str(i)+".db");m.backup_db(src,dst)
     self.assertTrue(all(p.is_file() for p in stage.rglob("*")))
     self.assertTrue(all(p.suffix==".db" for p in stage.iterdir()))
if __name__=="__main__":unittest.main()
