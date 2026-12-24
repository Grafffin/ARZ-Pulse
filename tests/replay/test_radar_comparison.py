import hashlib,json,unittest
from pathlib import Path
from radar_v1.compare import compare_fixture
N=1798104600
def row(i,text,scope,event):
    return dict(text=text,fixture_event=event,signal=dict(schema_version="signal.v1",source_id="fixture:source"+str(i),message_id="1",revision=1,status="active",published_at=N-10,observed_at=N-5,
          server=dict(world="pc",key=scope),origin_group="fixture:origin"+str(i),text_hash=hashlib.sha256(text.encode()).hexdigest(),evidence_refs=["evd:row"+str(i)],hype_score=0,modality="reported"))
def run():
    short="Бан"
    text="Сбой, сервер не работает, новый баг после обновления"
    rows=[row(1,short,"one","single"),row(2,text,"one","outage1"),row(3,text,"two","outage2"),row(4,text,"one","outage1")]
    links=[dict(left=["fixture:source2","1",1],right=["fixture:source4","1",1],kind="native_link",object_id=None,verified=True)]
    return compare_fixture(rows,links,now=N),compare_fixture(rows,links,now=N,mode="local_shadow")
class Compare(unittest.TestCase):
    def test_pair(self):
        default,x=run()
        self.assertIsNone(default["candidate"])
        self.assertGreater(x["legacy"]["missed"],0)
        self.assertGreater(x["legacy"]["false_merges"],0)
        self.assertEqual(x["candidate"],dict(visible=4,missed=0,false_merges=0,missed_links=0))
        self.assertEqual(x["main_stream_writes"],0)
    def test_registry(self):
        r=json.loads(Path("research/master-rule-registry.json").read_text())
        self.assertEqual(len({x["id"] for x in r["rules"]}),126)
        self.assertFalse(any(x["production_enabled"] for x in r["rules"]))
        self.assertEqual(sum(x["state"]=="fixture_five_scenarios" for x in r["rules"]),126)
        qualified=[x for x in r["rules"] if x.get("qualification")]
        self.assertEqual(len(qualified),126)
        for x in qualified:
            q=x["qualification"]
            self.assertEqual(q["scenarios"],5);self.assertEqual(q["scope"],"synthetic_only")
            self.assertIn("def "+q["method"],Path(q["suite"]).read_text())
if __name__=="__main__":unittest.main()
