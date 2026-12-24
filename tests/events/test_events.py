import copy
import hashlib
import json
import unittest
from pathlib import Path

from events import EventStore


def sig(n,revision=1,server="drake",t=100,observed=None,status="active",score=10,world="pc"):
    return {"schema_version":"signal.v1","source_id":f"src.test{n}","message_id":"1",
            "revision":revision,"status":status,"published_at":t,
            "observed_at":(t if t is not None else 100) if observed is None else observed,
            "server":None if server is None else {"world":world,"key":server},"origin_group":None,
            "text_hash":None if status=="deleted" else hashlib.sha256(b"identical synthetic").hexdigest(),
            "evidence_refs":[] if status=="deleted" else [f"evd:test{n}r{revision}"],
            "hype_score":None if status=="deleted" else score,"modality":"reported"}


def ref(s): return {k:s[k] for k in ("source_id","message_id","revision")}


def merge(store,a,b,now=200,rel="native_reply",verified=True,refs=None):
    return store.merge(ref(a),ref(b),relationship=rel,verified=verified,
                       evidence_refs=a["evidence_refs"] if refs is None else refs,now=now)


class Tests(unittest.TestCase):
    def setUp(self):
        self.s=EventStore()
        self.a=sig(1)
        self.b=sig(2,score=99)
        self.c=sig(3,t=110)
        for row in (self.a,self.b,self.c):self.s.ingest(row,now=120)

    def test_anchor_stable_higher_score_followup(self):
        eid=self.s.events()[0]["event_id"]
        aid=self.s.ingest(self.a,now=130)["event_id"]
        self.assertEqual(merge(self.s,self.a,self.b)["event_id"],aid)
        self.assertEqual(merge(self.s,self.c,self.b,201)["event_id"],aid)
        active=self.s.events(False)
        self.assertEqual(len(active),1)
        self.assertEqual(active[0]["anchor"]["source_id"],self.a["source_id"])
        self.assertEqual(active[0]["hype_score"],99)
        self.assertIsNone(active[0]["confidence_score"])
        self.assertFalse(active[0]["publication_ready"])
        self.assertEqual(len(active[0]["member_keys"]),3)

    def test_fuzzy_not_merge(self):
        for rel in ("similar_text","same_nickname"):
            self.assertEqual(merge(self.s,self.a,self.b,rel=rel)["status"],"candidate")
        self.assertEqual(len(self.s.events(False)),3)
        self.assertEqual(merge(self.s,self.a,self.b,verified=False)["status"],"candidate")

    def test_evidence_current(self):
        self.assertEqual(merge(self.s,self.a,self.b,refs=["evd:stale"])["status"],"candidate")
        self.assertEqual(merge(self.s,self.a,self.b,refs=[])["status"],"candidate")
        edited=sig(1,2,status="edited")
        self.s.ingest(edited,now=140)
        self.assertEqual(merge(self.s,self.a,self.b)["reason"],"source_revision")
        self.assertEqual(merge(self.s,edited,self.b,refs=["evd:test1r1"])["status"],"candidate")

    def test_delete_tombstone_replay(self):
        merge(self.s,self.a,self.b)
        tomb=sig(1,2,status="deleted")
        self.s.ingest(tomb,now=201)
        self.assertEqual(self.s.ingest(self.a,now=202)["status"],"stale")
        self.assertEqual(self.s.ingest(sig(1,3,status="edited"),now=203)["status"],"stale")
        self.assertEqual(len(self.s.events(False)),2)
        self.assertNotIn("evd:test1r1",str(self.s.events(False)))
        self.assertEqual(self.s.dump(),EventStore.load(self.s.dump()).dump())

    def test_edit_invalidates_native_link_and_evidence(self):
        merged=merge(self.s,self.a,self.b)
        self.s.ingest(sig(2,2,status="edited"),now=201)
        self.assertEqual(len(self.s.events(False)),3)
        self.assertNotIn("evd:test2r1",str(self.s.events(False)))
        self.assertEqual(self.s.redirects(),{})
        self.assertEqual(sum(x["state"]=="review" for x in self.s.events(False)),2)
        self.assertEqual(merge(self.s,self.a,self.b,202)["reason"],"source_revision")
        self.assertEqual(merge(self.s,self.a,sig(2,2,status="edited"),203)["event_id"],merged["event_id"])

    def test_cross_scope(self):
        other=sig(4,server="phoenix")
        self.s.ingest(other,now=130)
        result=merge(self.s,self.a,other)
        self.assertEqual(result["reason"],"scope")
        self.assertEqual(len(self.s.events(False)),4)
        self.assertTrue(any(c["kind"]=="scope" for x in self.s.events() for c in x["conflicts"]))
        self.assertEqual(self.s.dump(),EventStore.load(self.s.dump()).dump())

    def test_cross_world(self):
        other=sig(4,world="mobile")
        self.s.ingest(other,now=130)
        self.assertEqual(merge(self.s,self.a,other)["reason"],"scope")

    def test_unknown_server(self):
        row=sig(4,server=None)
        self.s.ingest(row,now=130)
        self.assertNotEqual(merge(self.s,self.a,row)["status"],"merged")

    def test_unknown_publication(self):
        row=sig(4,t=None)
        self.s.ingest(row,now=130)
        self.assertEqual(merge(self.s,self.a,row)["reason"],"unknown_time")

    def test_followup_after_three_days(self):
        row=sig(4,t=100+4*86400)
        self.s.ingest(row,now=row["published_at"])
        self.assertEqual(merge(self.s,self.a,row,now=row["published_at"])["status"],"merged")

    def test_transitive_time_guard(self):
        b=sig(4,t=100+25*86400)
        c=sig(5,t=100+40*86400)
        self.s.ingest(b,now=b["published_at"])
        self.s.ingest(c,now=c["published_at"])
        self.assertEqual(merge(self.s,self.a,b,now=c["published_at"])["status"],"merged")
        self.assertEqual(merge(self.s,b,c,now=c["published_at"])["reason"],"time")

    def test_object_guard(self):
        b,c=sig(4),sig(5)
        self.s.ingest(b,now=130,object_key="object.one")
        self.s.ingest(c,now=131,object_key="object.two")
        self.assertEqual(merge(self.s,self.a,b,rel="scoped_object")["reason"],"unknown_object")
        self.assertEqual(merge(self.s,b,c)["reason"],"object")
        self.assertEqual(merge(self.s,self.a,b,201)["status"],"merged")
        self.assertEqual(merge(self.s,self.a,c,202)["reason"],"object")

    def test_scoped_object_attestation(self):
        b,c=sig(4),sig(5)
        self.s.ingest(b,now=130,object_key="object.one")
        self.s.ingest(c,now=131,object_key="object.one")
        self.assertEqual(merge(self.s,b,c,rel="scoped_object",verified=False)["status"],"candidate")
        self.assertEqual(merge(self.s,b,c,rel="scoped_object")["status"],"merged")

    def test_split_reversible(self):
        eid=merge(self.s,self.a,self.b)["event_id"]
        merge(self.s,self.b,self.c,201)
        merge(self.s,self.a,self.c,202)
        result=self.s.split(eid,[ref(self.b)],now=203)
        self.assertEqual(len(result["removed_links"]),2)
        self.assertEqual(len(self.s.events(False)),2)
        for link in result["removed_links"]:
            self.s.merge(**link,now=204)
        self.assertEqual(len(self.s.events(False)),1)
        self.assertEqual(self.s.events(False)[0]["event_id"],eid)
        self.assertEqual(self.s.dump(),EventStore.load(self.s.dump()).dump())

    def test_idempotent_duplicate_and_restart(self):
        merge(self.s,self.a,self.b)
        initial=self.s.dump()
        self.assertEqual(self.s.ingest(self.a,now=201)["status"],"duplicate")
        self.assertEqual(merge(self.s,self.a,self.b,202)["status"],"duplicate")
        self.assertEqual(self.s.dump(),initial)
        revived=EventStore.load(initial)
        self.assertEqual(revived.events(),self.s.events())
        self.assertEqual(revived.redirects(),self.s.redirects())

    def test_same_revision_conflict(self):
        bad=copy.deepcopy(self.a)
        bad["text_hash"]="0"*64
        self.assertEqual(self.s.ingest(bad,now=130)["status"],"revision_conflict")
        self.assertEqual(self.s.ingest(self.a,now=131)["status"],"duplicate")

    def test_tamper_detected(self):
        payload=json.loads(self.s.dump())
        payload["journal"][0]["result"]["status"]="fake"
        with self.assertRaises(ValueError):EventStore.load(json.dumps(payload))

    def test_strict_validation(self):
        for field,value in (("observed_at",1000),("revision",True),("evidence_refs",["bad"]),
                            ("status","invalid"),("published_at",120)):
            row=copy.deepcopy(self.a);row[field]=value
            with self.assertRaises(ValueError):self.s.ingest(row,now=130)

    def test_late_object_proof_and_replay(self):
        kwargs={"relationship":"scoped_object","evidence_refs":self.a["evidence_refs"],
                "verified":True,"object_key":"object.late","now":200}
        before=self.s.dump()
        self.assertEqual(self.s.propose(ref(self.a),ref(self.b),**kwargs)["status"],"eligible")
        self.assertEqual(self.s.dump(),before)
        self.assertEqual(self.s.merge(ref(self.a),ref(self.b),**kwargs)["status"],"merged")
        # Same original ingest remains duplicate rather than metadata contradiction.
        self.assertEqual(self.s.ingest(self.a,now=201)["status"],"duplicate")
        self.assertEqual(self.s.merge(ref(self.a),ref(self.c),**dict(kwargs,now=202))["status"],"merged")
        loaded=EventStore.load(self.s.dump())
        self.assertEqual(loaded.dump(),self.s.dump())
        self.assertEqual(loaded.signals(),self.s.signals())
        self.assertEqual(loaded.events(),self.s.events())
        loaded.signals()[0]["revision"]=999
        self.assertNotEqual(loaded.signals()[0]["revision"],999)

    def test_late_object_no_prebind_and_conflict(self):
        kwargs={"relationship":"scoped_object","evidence_refs":self.a["evidence_refs"],
                "verified":False,"object_key":"object.one","now":200}
        before=self.s.dump()
        self.assertEqual(self.s.merge(ref(self.a),ref(self.b),**kwargs)["status"],"candidate")
        self.assertEqual(self.s.dump(),before)
        self.assertEqual(self.s.merge(ref(self.a),ref(self.b),**dict(kwargs,verified=True,object_key="object.two"))["status"],"merged")
        self.assertEqual(self.s.merge(ref(self.b),ref(self.c),**dict(kwargs,verified=True,now=201,evidence_refs=self.b["evidence_refs"]))["reason"],"object")
        self.assertEqual(len(self.s.events(False)),2)
        # Rejected bind did not poison the unjoined endpoint.
        self.assertEqual(self.s.merge(ref(self.b),ref(self.c),**dict(kwargs,verified=True,object_key="object.two",now=202,evidence_refs=self.b["evidence_refs"]))["status"],"merged")

    def test_late_object_explicit_ingest_conflict(self):
        row=sig(5)
        self.s.ingest(row,now=130,object_key="object.existing")
        result=self.s.merge(ref(self.a),ref(row),relationship="scoped_object",evidence_refs=self.a["evidence_refs"],verified=True,object_key="object.different",now=200)
        self.assertEqual(result["reason"],"object")
        self.assertEqual(len(self.s.events(False)),4)
        with self.assertRaises(ValueError):
            self.s.merge(ref(self.a),ref(row),relationship="native_link",evidence_refs=self.a["evidence_refs"],verified=True,object_key="object.existing",now=200)

    def test_late_binding_invalidated_by_edit(self):
        kwargs={"relationship":"scoped_object","evidence_refs":self.a["evidence_refs"],
                "verified":True,"object_key":"object.one","now":200}
        self.s.merge(ref(self.a),ref(self.b),**kwargs)
        tomb=sig(2,revision=2,status="deleted")
        self.s.ingest(tomb,now=201)
        self.assertIn(tomb,self.s.signals())
        self.assertEqual(self.s.merge(ref(self.a),ref(self.c),**dict(kwargs,object_key="object.new",now=202))["status"],"merged")
        self.assertEqual(self.s.dump(),EventStore.load(self.s.dump()).dump())

    def test_schema(self):
        try:import jsonschema
        except ImportError:self.skipTest("jsonschema missing")
        path=Path(__file__).resolve().parents[2]/"contracts"/"event_v1.schema.json"
        self.assertTrue(path.is_file(), "EventV1 schema missing from checkout")
        merge(self.s,self.a,self.b)
        for event in self.s.events():
            jsonschema.validate(event,json.loads(path.read_text()))
            self.assertLessEqual(event["first_seen"],event["last_changed"])

    def test_replay_result_independent_of_read_mutations(self):
        self.s.events()[0]["state"]="bad"
        self.s.journal.clear()
        self.assertEqual(EventStore.load(self.s.dump()).events(),self.s.events())

if __name__=="__main__":
    unittest.main()
