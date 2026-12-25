"""G04 exact public-channel reports across verified peer scopes, fixture only."""
import base64,copy,json,os,runpy,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.brief.dependencies import digest
from cases.brief.observed_drafts import observed_dependency_map,build_observed_draft
from cases.brief.observed_public_references import read_case_public_references
from cases.research.observed_basis import verify_basis,read_current_basis
from cases.research.observed_pilot import pilot_cycle
from cases.research.observed_queue import ObservedQueue
from editorial_ui.official_notice import notice_key
from editorial_ui.official_notice_corrections import NoticeCorrectionIndex
from editorial_ui import notice_reward_public

F=runpy.run_path("tests/test_workspace_reward_reports.py")
PEER=F["PEER"];KEY=F["KEY"];BODY=F["BODY"];REPORT=F["REPORT"];MSG=F["MSG"]
SOURCE=F["F"]["F"]["F"]["F"]["source"]

class RewardPublicReports(unittest.TestCase):
    def setUp(self):
        self.p=F["RewardReports"]();self.p.setUp();self.m=self.p.m;self.now=self.p.now
    def tearDown(self):self.p.tearDown()
    def read(self,key=KEY):return self.p.p.p.read(key,self.now)
    def source(self,age=100):self.p.source(age)
    def add_public(self,text=REPORT,handle="fixture_reward_blog",peer=PEER-1,mid=1,age=1,status="active_verified",rev=1,deleted=0,edit=0):
        with self.m.db() as c:
            if not c.execute("SELECT 1 FROM sources WHERE peer=?",(peer,)).fetchone():SOURCE(self.m,c,handle,peer,self.now,status=status)
            MSG(c,peer,mid,self.now-age,text,rev=rev,deleted=deleted,edit=edit)
    def test_exact_cross_peer_duplicate_result_no_independence_or_odds(self):
        self.source();self.p.add();self.add_public();self.add_public(handle="fixture_reward_two",peer=PEER-2)
        b=self.read();c=b["card"];self.assertEqual(verify_basis(b),b);r=c["notice_reward_review"]
        self.assertEqual(len(r["rows"]),3);self.assertEqual(r["reported_result_id_count"],1)
        self.assertEqual(r["public_report_count"],2);self.assertEqual(r["public_channel_count"],2)
        self.assertEqual(r["groups"][0]["report_count"],3);self.assertFalse(r["independent_confirmation"])
        self.assertFalse(r["actual_receipt_verified"]);self.assertIsNone(r["probability"]);self.assertIsNone(r["denominator"])
        self.assertEqual({x["source_class"] for x in r["rows"]},{"official_peer","public_channel_report"})
        self.assertEqual(len(b["dependencies"]["source_tokens"]),4);self.assertEqual(len(c["timeline"]),4)
        self.assertIn("https://t.me/fixture_reward_blog/1",{f["source_url"] for f in c["facts"]})
        # Same exact event ID across three publications is not three drops.
        d=build_observed_draft(c,b["dependencies"]);self.assertFalse(d["independent_confirmation"])
        refs=self.p.p.p.snapshot(read_case_public_references,c,b["dependencies"],self.now)
        self.assertEqual(refs["matching_messages"],0);self.assertFalse(refs["independent_confirmation"])
    def test_disagreeing_public_report_conflict_separate_from_list(self):
        self.source();self.p.add();self.add_public(REPORT.replace("Fixture Ring","Fixture Badge").replace("456","789"))
        b=self.read();c=b["card"];self.assertEqual(c["notice_reward_review"]["state"],"conflicting_reports")
        self.assertEqual(c["notice_reward_review"]["reported_result_id_count"],1)
        self.assertEqual(c["state"],"conflict_review");self.assertEqual(build_observed_draft(c,b["dependencies"])["sentences"],[])
        task=b["plan"]["tasks"][0];self.assertEqual(task["operation"],"review_reward_report_conflict")
        self.assertEqual(len(task["source_urls"]),2);self.assertFalse(task["external_execution_allowed"])
    def test_exact_citing_new_report_revives_old_case_and_source_proof_loss(self):
        self.source(age=36*3600);self.add_public(mid=1)
        p=self.p.p.p;lead=next(x for x in p.discovery(set(),self.now,6) if x["case_key"]==KEY)
        self.assertEqual(lead["trigger"]["kind"],"exact_reference");self.assertTrue(p.admission(lead,self.now))
        b=self.read();self.assertEqual(b["card"]["notice_reward_review"]["public_report_count"],1)
        q=ObservedQueue(p.path);pilot_cycle(q,p.discovery,p.read,lambda:self.now,read_admission=p.admission)
        self.assertEqual(q.admitted(KEY,1)["kind"],"exact_reference")
        with self.m.db() as c:c.execute("UPDATE catalog SET payload=json_set(payload,'$.status','excluded') WHERE id=?",("tg:fixture_reward_blog",))
        self.assertEqual(self.read()["card"]["notice_reward_review"]["public_report_count"],0)
        self.assertIsNone(p.admission(lead,self.now))
        pilot_cycle(q,p.discovery,p.read,lambda:self.now,read_admission=p.admission)
        self.assertEqual(q.current(KEY)["generation"],2)
        self.assertTrue(all(x["state"]=="superseded" for x in q.generation_rows(KEY,1)))
    def test_excluded_stale_revision_alias_and_wrong_version_no_report(self):
        self.source()
        self.add_public(status="excluded",peer=PEER-1,handle="fixture_excluded_reward")
        self.add_public(rev=2,edit=0,peer=PEER-2,handle="fixture_stale_reward")
        self.add_public(REPORT.replace("1.0","1.1"),peer=PEER-3,handle="fixture_wrong_reward")
        self.add_public(deleted=1,peer=PEER-4,handle="fixture_deleted_reward")
        self.assertEqual(self.read()["card"]["notice_reward_review"]["rows"],[])
    def test_lazy_shared_once_and_public_row_budget(self):
        self.source();self.p.p.add(BODY.replace("Fixture Case","Other Case").replace("123","124"),20,100)
        self.add_public();self.add_public(REPORT.replace("/10","/20").replace("Fixture Case","Other Case").replace("123","124"),mid=2)
        def read(app,c,now):
            ix=NoticeCorrectionIndex(app,c,now)
            with patch.object(notice_reward_public,"collect_public_reports",wraps=notice_reward_public.collect_public_reports) as collect:
                read_current_basis(app,c,notice_key(PEER,1),now,notice_index=ix);self.assertEqual(collect.call_count,0)
                a=read_current_basis(app,c,KEY,now,notice_index=ix)
                b=read_current_basis(app,c,notice_key(PEER,20),now,notice_index=ix)
                self.assertEqual(collect.call_count,1)
                self.assertEqual(a["card"]["notice_reward_review"]["public_report_count"],1)
                self.assertEqual(b["card"]["notice_reward_review"]["public_report_count"],1)
        self.p.p.p.snapshot(read,self.now)
        with self.m.db() as c:
            for i in range(3,1030):MSG(c,PEER-1,i,self.now,"Fixture filler")
        r=self.read()["card"]["notice_reward_review"]
        self.assertEqual(r["public_report_count"],0);self.assertTrue(r["scan_limited"])
    def test_mutated_source_proof_and_scope_rejected(self):
        self.source();self.add_public();base=self.read()["card"]
        for mutate in (lambda c:c["notice_reward_review"]["rows"][0].update(source_class="official_peer"),
                       lambda c:c["notice_reward_review"]["rows"][0].update(source_scope="0"*32),
                       lambda c:c["notice_reward_review"]["rows"][0].update(url="https://t.me/arizona_rpcom/1"),
                       lambda c:c["notice_reward_review"].update(public_channel_count=15),
                       lambda c:c["notice_reward_review"].update(independent_confirmation=True)):
            c=copy.deepcopy(base);mutate(c);c["digest"]=digest({k:v for k,v in c.items() if k!="digest"})
            with self.assertRaises(ValueError):observed_dependency_map(c)
    def test_http_public_source_report_and_exact_reference_queue(self):
        self.source(age=36*3600);self.add_public();m=self.m
        server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
        def get(path):
            with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
        direct="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=KEY,revision=1,entry="radar"))
        try:
            with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
                data=json.loads(get(direct+"&format=json"));self.assertEqual(data["card"]["notice_reward_review"]["public_report_count"],1)
                html=get(direct);self.assertIn("Публичный канал, независимость неизвестна",html)
                self.assertIn("https://t.me/fixture_reward_blog/1",html);self.assertIn("Публичных каналов с отдельными отчётами: 1",html)
                self.assertIn("Возможные награды",get("/editorial-workspace-v1?section=selection"))
                body=urllib.parse.urlencode(dict(csrf=m.CSRF,action="pilot")).encode()
                with urllib.request.urlopen(urllib.request.Request(base+"/editorial-workspace-queue",data=body,headers={"Authorization":auth,"Content-Type":"application/x-www-form-urlencoded"}),timeout=10) as r:r.read()
                view=json.loads(get("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]
                self.assertIn(KEY,{x["case_key"] for x in view["cases"]})
        finally:server.shutdown();server.server_close();t.join()

if __name__=="__main__":unittest.main()
