import tempfile,unittest,runpy,sqlite3
from events import EventStore
from events.persistence import LocalEventJournal
f=runpy.run_path("tests/signals/test_aggregate.py");NOW=f["NOW"];S=f["signal"]
def signal(i,**kw):return S(i,source="fixture:channel"+str(i),**kw)
def ref(s):return {k:s[k] for k in ("source_id","message_id","revision")}

class Durable(unittest.TestCase):
    def test_restart_stable_id_and_stale_writer(self):
        with tempfile.TemporaryDirectory() as root:
            path=root+"/events.db";j=LocalEventJournal(path);g,s=j.load()
            a=signal(1,hype_score=10);b=signal(2,hype_score=90)
            first=s.ingest(a,now=NOW)["event_id"];s.ingest(b,now=NOW)
            s.merge(ref(a),ref(b),relationship="native_link",verified=True,evidence_refs=["evd:test"],now=NOW)
            self.assertEqual(j.save(s,g),1)
            g2,t=LocalEventJournal(path).load();self.assertEqual(g2,1);self.assertEqual(t.dump(),s.dump())
            self.assertEqual(t.events(False)[0]["event_id"],first)
            self.assertIsNone(j.save(s,0))
            self.assertEqual(j.save(t,g2),1)
            edit=dict(b,revision=2,status="edited",hype_score=100,observed_at=NOW)
            t.ingest(edit,now=NOW)
            self.assertEqual(j.save(t,g2),2)
            self.assertEqual(LocalEventJournal(path).load()[1].dump(),t.dump())
            with self.assertRaises(ValueError):j.save(EventStore(),2)
    def test_corrupt_storage_fails_closed(self):
        with tempfile.TemporaryDirectory() as root:
            path=root+"/events.db";j=LocalEventJournal(path)
            with sqlite3.connect(path) as c:c.execute("UPDATE fixture_event_store SET payload='{}'")
            with self.assertRaisesRegex(ValueError,"integrity"):j.load()
if __name__=="__main__":unittest.main()
