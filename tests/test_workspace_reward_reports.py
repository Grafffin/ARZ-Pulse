"""G04 report vs possible list, exact local case path and no probability."""
import base64,copy,json,os,runpy,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.brief.dependencies import digest
from cases.brief.observed_drafts import observed_dependency_map,build_observed_draft
from cases.research.observed_basis import verify_basis
from cases.research.observed_pilot import pilot_cycle
from cases.research.observed_queue import ObservedQueue
from cases.brief.observed_public_references import read_case_public_references
from editorial_ui.official_notice import notice_key
from editorial_ui.notice_reward_observations import parse_report

F=runpy.run_path("tests/test_workspace_reward_lists.py")
PEER=F["PEER"];KEY=F["KEY"];BODY=F["BODY"];MSG=F["MSG"]
REPORT="Наблюдение к публикации: https://t.me/arizona_rpcom/10\nНа сервере Drake заявлено выпадение из кейса «Fixture Case».\nID кейса: 123\nВерсия: 1.0\nID игрового результата: 1001\nНаграда: «Fixture Ring» (ID 456)"

class RewardReports(unittest.TestCase):
    def setUp(self):
        self.p=F["RewardLists"]();self.p.setUp();self.m=self.p.m;self.now=self.p.now
    def tearDown(self):self.p.tearDown()
    def read(self):return self.p.read()
    def add(self,text=REPORT,mid=11,age=10):self.p.add(text,mid,age)
    def source(self,age=100):self.p.add(BODY,10,age)
    def review(self):return self.read()["card"]["notice_reward_review"]
    def test_strict_report_no_guess_or_account_identity(self):
        p=parse_report(REPORT,{"Drake"});self.assertEqual(p["result_id"],1001);self.assertEqual(p["reward"]["item_id"],456)
        for text in (REPORT.replace("Drake","Unknown"),REPORT.replace("ID игрового результата","ID игрока"),
                     REPORT.replace("Fixture Ring","Nick_Name[123]"),REPORT.replace(" (ID 456)",""),
                     REPORT.replace("ID 456","ID 0"),REPORT+"\nШанс: 10%",REPORT.replace("Версия: 1.0","Версия: возможно 1.0"),
                     REPORT.replace("https://t.me/arizona_rpcom/10","https://t.me/other/10")):
            self.assertIsNone(parse_report(text,{"Drake"}))
    def test_unique_reported_result_not_receipts_or_denominator(self):
        self.source();self.add();self.add(REPORT,12,5);self.add(REPORT.replace("1001","1002"),13,1)
        b=self.read();c=b["card"];self.assertEqual(verify_basis(b),b)
        r=c["notice_reward_review"];self.assertEqual(len(r["rows"]),3);self.assertEqual(r["reported_result_id_count"],2)
        self.assertEqual([x["report_count"] for x in r["groups"]],[2,1])
        self.assertFalse(r["actual_receipt_verified"]);self.assertFalse(r["independent_confirmation"])
        self.assertIsNone(r["denominator"]);self.assertIsNone(r["probability"])
        self.assertTrue(all(x["list_relation"]=="listed_id_and_name" for x in r["rows"]))
        self.assertEqual(len(b["dependencies"]["source_tokens"]),4);self.assertEqual(len(c["timeline"]),4)
        self.assertNotIn("reward_observation_missing",c["missing"]);self.assertIn("reward_observation_independent_verification_missing",c["missing"])
        d=build_observed_draft(c,b["dependencies"]);self.assertEqual(d["state"],"research_summary")
        self.assertEqual(sum(x["modality"]=="reward_reported_occurrence_not_confirmed" for x in d["sentences"]),3)
        self.assertFalse(d["publication_ready"])
        refs=self.p.p.snapshot(read_case_public_references,c,b["dependencies"],self.now)
        self.assertFalse(refs["independent_confirmation"]);self.assertEqual(refs["matching_messages"],0) # self-links not corroboration
    def test_report_id_conflict_blocks_without_latest_winner(self):
        self.source();self.add();self.add(REPORT.replace("Fixture Ring","Fixture Badge").replace("456","789"),12,1)
        b=self.read();c=b["card"];r=c["notice_reward_review"];self.assertEqual(r["state"],"conflicting_reports")
        self.assertEqual(r["reported_result_id_count"],1);self.assertEqual(len(r["groups"]),1)
        self.assertEqual(r["groups"][0]["state"],"conflicting_reports")
        self.assertEqual(c["state"],"conflict_review");self.assertEqual(c["conflicts"][0]["kind"],"reward_report_disagreement")
        self.assertEqual(len(c["conflicts"][0]["refs"]),2)
        self.assertEqual(build_observed_draft(c,b["dependencies"])["sentences"],[])
        self.assertEqual(b["plan"]["tasks"][0]["operation"],"review_reward_report_conflict")
        self.assertEqual(len(b["plan"]["tasks"][0]["source_urls"]),2)
        self.assertFalse(b["plan"]["tasks"][0]["external_execution_allowed"])
    def test_wrong_scope_and_name_only_do_not_confirm(self):
        self.source()
        for i,b in enumerate((REPORT.replace("Drake","Mesa"),REPORT.replace("123","124"),REPORT.replace("1.0","1.1"),
                              REPORT.replace("Fixture Case","Other Case")),11):self.add(b,i,1)
        self.assertEqual(self.review()["rows"],[])
        self.add(REPORT.replace("Fixture Ring","Fixture Box"),15,1)
        r=self.review();self.assertEqual(r["rows"][0]["list_relation"],"listed_id_name_differs")
        self.add(REPORT.replace("Fixture Ring","Fixture Box").replace("456","999").replace("1001","1003"),16,1)
        self.add(REPORT.replace("Fixture Ring","Fixture Other").replace("456","987").replace("1001","1004"),17,1)
        self.assertEqual({x["list_relation"] for x in self.review()["rows"]},{"listed_id_name_differs","same_name_id_unknown","not_in_retained_list"})
        b=self.read();self.assertIn("reward_list_relation_unresolved",b["card"]["missing"])
        self.assertFalse(b["card"]["publication_ready"]);self.assertIsNone(b["card"]["notice_reward_review"]["probability"])
    def test_unknown_prior_list_and_inexact_report_as_pointer(self):
        self.source();self.add()
        with self.m.db() as c:c.execute("UPDATE message_lifecycle SET revision=2,edit_ts=? WHERE chat=? AND id=10",(self.now-1,PEER))
        r=self.review();self.assertEqual(r["rows"],[]);self.assertEqual(r["unresolved"][0]["reason"],"prior_list_revision_unknown")
        with self.m.db() as c:c.execute("UPDATE message_lifecycle SET revision=2,edit_ts=? WHERE chat=? AND id=10",(self.now-50,PEER))
        self.assertEqual(len(self.review()["rows"]),1)
        with self.m.db() as c:c.execute("UPDATE messages SET text=? WHERE chat=? AND id=11",("Наблюдение к публикации: https://t.me/arizona_rpcom/10\nНеясно что выпало.",PEER))
        r=self.review();self.assertEqual(r["rows"],[]);self.assertEqual(r["unresolved"][0]["reason"],"report_wording_unsupported")
        self.assertEqual(len(build_observed_draft(self.read()["card"],self.read()["dependencies"])["sentences"]),4)
    def test_recent_report_revives_old_case_and_stale_admission_invalidates(self):
        self.source(age=36*3600);self.add(age=2);p=self.p.p
        lead=next(x for x in p.discovery(set(),self.now,6) if x["case_key"]==KEY)
        self.assertEqual(lead["trigger"]["kind"],"official_notice_reward_report")
        self.assertTrue(p.admission(lead,self.now))
        q=ObservedQueue(p.path);pilot_cycle(q,p.discovery,p.read,lambda:self.now,read_admission=p.admission)
        self.assertEqual(q.admitted(KEY,1)["kind"],"official_notice_reward_report")
        with self.m.db() as c:c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=11",(PEER,))
        self.assertIsNone(p.admission(lead,self.now));self.assertEqual(self.review()["rows"],[])
        pilot_cycle(q,p.discovery,p.read,lambda:self.now,read_admission=p.admission)
        self.assertEqual(q.current(KEY)["generation"],2)
        self.assertTrue(all(x["state"]=="superseded" for x in q.generation_rows(KEY,1)))
    def test_fair_bounded_reports_distinct_ids_not_opening_count(self):
        self.source()
        for i in range(13):self.add(REPORT.replace("1001",str(2000+i)),11+i,1)
        r=self.review();self.assertEqual(len(r["rows"]),12);self.assertEqual(r["reported_result_id_count"],12)
        self.assertTrue(r["scan_limited"]);self.assertEqual(len(r["unresolved"]),1)
        self.assertEqual(r["unresolved"][0]["reason"],"report_lookup_limited")
        self.assertIsNone(r["denominator"]);self.assertIsNone(r["probability"])
        p=self.p.preview();self.assertEqual(p["reward_report_count"],12);self.assertEqual(p["reward_report_case_count"],1)
        self.assertTrue(p["reward_report_lookup_limited"])
    def test_mutated_report_flags_group_or_identity_rejected(self):
        self.source();self.add();base=self.read()["card"]
        for mutate in (lambda c:c["notice_reward_review"].update(probability=0.1),
                       lambda c:c["notice_reward_review"].update(denominator=1),
                       lambda c:c["notice_reward_review"]["rows"][0].update(result_id=1234),
                       lambda c:c["notice_reward_review"]["rows"][0].update(reward_container_id=124),
                       lambda c:c["notice_reward_review"]["rows"][0].update(source_token="0"*64),
                       lambda c:c["notice_reward_review"]["rows"][0].update(list_relation="not_in_retained_list"),
                       lambda c:c["notice_reward_review"]["groups"][0].update(actual_receipt_verified=True),
                       lambda c:c["missing"].remove("reward_denominator_unverified")):
            c=copy.deepcopy(base);mutate(c);c["digest"]=digest({k:v for k,v in c.items() if k!="digest"})
            with self.assertRaises(ValueError):observed_dependency_map(c)
    def test_http_detailed_reports_and_old_case_queue(self):
        self.source(age=36*3600);self.add(age=1)
        m=self.m;server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
        def get(path):
            with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
        direct="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=KEY,revision=1,entry="radar"))
        try:
            with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
                data=json.loads(get(direct+"&format=json"));self.assertIsNone(data["card"]["notice_reward_review"]["probability"])
                html=get(direct);self.assertIn("Отдельные сообщения о наградах",html);self.assertIn("Знаменатель и вероятность неизвестны",html)
                self.assertIn("Совпадение ID и названия со списком",html)
                self.assertIn("Связанные сообщения о наградах",get("/editorial-workspace-v1?section=radar"))
                self.assertIn("Новое связанное сообщение о награде",get("/editorial-workspace-v1?section=selection"))
                self.assertIn("Связанных сообщений о наградах",get("/editorial-workspace-v1?section=analytics"))
                body=urllib.parse.urlencode(dict(csrf=m.CSRF,action="pilot")).encode()
                with urllib.request.urlopen(urllib.request.Request(base+"/editorial-workspace-queue",data=body,headers={"Authorization":auth,"Content-Type":"application/x-www-form-urlencoded"}),timeout=10) as r:r.read()
                view=json.loads(get("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]
                self.assertIn(KEY,{x["case_key"] for x in view["cases"]})
                self.assertIn("связанное сообщение о награде",get("/editorial-workspace-v1?section=investigations"))
        finally:server.shutdown();server.server_close();t.join()

if __name__=="__main__":unittest.main()
