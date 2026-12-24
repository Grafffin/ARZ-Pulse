"""P60/T35 actual disposable SQLite app copy, repeated startup and crash recovery."""
import hashlib,runpy,sqlite3,subprocess,sys,tempfile,unittest,os
from pathlib import Path
from ops.local_release_manifest import manifest,verify
F=runpy.run_path("tests/performance/bench_history.py")
def snapshot(path):
    with sqlite3.connect(path) as c:
        schema=[tuple(r) for r in c.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name")]
        counts={t:c.execute('SELECT count(*) FROM "'+t+'"').fetchone()[0] for t in ("external_entries","editorial_events","forum_details","knowledge_forum_observations","editorial_dirty")}
        return dict(schema=schema,counts=counts,integrity=c.execute("PRAGMA integrity_check").fetchone()[0])
def backup(src,dst):
    with sqlite3.connect(src) as a,sqlite3.connect(dst) as b:a.backup(b)

class Release(unittest.TestCase):
    def test_manifest_and_quality_package(self):
        r=manifest(Path.cwd())
        self.assertTrue(verify(Path.cwd(),r))
        self.assertTrue(any(x["path"]=="quality/ranking.py" for x in r["files"]))
        self.assertFalse(any(x["path"].startswith("data/") for x in r["files"]))
        self.assertFalse(any(r["flags_default_off"].values()))
    def test_copy_repeat_and_hard_crash_recovery(self):
        with tempfile.TemporaryDirectory() as root:
            a=Path(root)/"a";b=Path(root)/"b";a.mkdir();b.mkdir()
            base=os.environ.get("ARZ_TEST_BASE_APP","app.py")
            if base!="app.py" and hashlib.sha256(Path(base).read_bytes()).hexdigest()!="a1988a70552da1e06d9e3d0a8c52ea5d5c0349cbcbb079a2de473dfb1861fe71":raise ValueError("unexpected Git base")
            m=F["fixture_app"](a,source=base);F["setup"](m,3,10)
            m.c.close();src=a/"data/pulse.db"
            before=snapshot(src);bak=Path(root)/"backup.db";backup(src,bak)
            # New install/start on a copy only, current code reuses existing
            # table migrations, no production data and no migration to original.
            (b/"data").mkdir();target=b/"data/pulse.db";backup(bak,target)
            new=F["fixture_app"](b);new.c.close();once=snapshot(target)
            repeat=F["fixture_app"](b);repeat.c.close();twice=snapshot(target)
            self.assertEqual(once,twice);self.assertEqual(before["counts"],once["counts"]);self.assertEqual(once["integrity"],"ok")
            code="""import sqlite3,os,sys
c=sqlite3.connect(sys.argv[1]);c.execute('BEGIN IMMEDIATE');c.execute('CREATE TABLE fixture_uncommitted_migration(id INTEGER)');c.execute('DELETE FROM editorial_events');os._exit(23)
"""
            proc=subprocess.run([sys.executable,"-c",code,str(target)],capture_output=True)
            self.assertEqual(proc.returncode,23)
            self.assertEqual(snapshot(target),once)
            restored=Path(root)/"restored.db";backup(bak,restored)
            self.assertEqual(snapshot(restored),before);self.assertEqual(snapshot(src),before)
if __name__=="__main__":unittest.main()
