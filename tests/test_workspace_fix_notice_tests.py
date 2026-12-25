"""F11 exact version/scenario claim + separate reported tests, actual fixture routes."""
import base64,copy,json,os,runpy,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.brief.dependencies import digest
from cases.brief.observed_drafts import observed_dependency_map,build_observed_draft
from cases.research.observed_basis import verify_basis,read_current_basis
from cases.research.observed_pilot import pilot_cycle
from cases.research.observed_queue import ObservedQueue
from editorial_ui.official_notice import parse_notice,notice_key,read_official_notices
from editorial_ui.notice_patch_fix import parse_test
from editorial_ui.official_notice_corrections import NoticeCorrectionIndex
from editorial_ui import notice_fix_tests

F=runpy.run_path("tests/test_workspace_official_notice_pilot.py")
PEER=F["PEER"];MSG=F["F"]["F"]["message"];SOURCE=F["F"]["F"]["source"]
KEY=notice_key(PEER,10)
LEAD="На сервере Drake заявлено об исправлении механики «Item Market»."
BODY=LEAD+"\nВерсии: 1.0 → 1.1\nСценарий: открытие интерфейса\nОшибка: интерфейс не открывается"
REPORT="Проверка к публикации: https://t.me/arizona_rpcom/10\nНа сервере Drake сообщено о проверке механики «Item Market».\nВерсия: 1.1\nСценарий: открытие интерфейса\nОшибка: интерфейс не открывается\nПопыток: 3\nВоспроизведений ошибки: 0"

class FixNoticeTests(unittest.TestCase):
    def setUp(self):
        self.p=F["NoticePilot"]();self.p.setUp();self.m=self.p.m;self.now=self.p.now
    def tearDown(self):self.p.tearDown()
    def add(self,text=BODY,mid=10,age=100):
        with self.m.db() as c:MSG(c,PEER,mid,self.now-age,text)
    def public(self,text=REPORT,handle="fixture_fix_blog",peer=PEER-1,mid=1,age=1,status="active_verified",rev=1,edit=0):
        with self.m.db() as c:
            if not c.execute("SELECT 1 FROM sources WHERE peer=?",(peer,)).fetchone():SOURCE(self.m,c,handle,peer,self.now,status=status)
            MSG(c,peer,mid,self.now-age,text,rev=rev,edit=edit)
    def read(self,key=KEY):return self.p.read(key,self.now)
    def preview(self):return self.p.snapshot(read_official_notices,self.now)
    def test_strict_fix_and_report_wording(self):
        p=parse_notice(BODY,{"Drake"});self.assertEqual(p["rule_id"],"F11");self.assertEqual(p["fix_state"],"claimed_fixed")
        self.assertEqual(parse_notice(BODY.replace("заявлено об исправлении","анонсировано исправление"),{"Drake"})["fix_state"],"planned")
        self.assertEqual(parse_notice(BODY.replace("\nВерсии: 1.0 → 1.1",""),{"Drake"})["missing"],["fix_versions"])
        for bad in ("Слух: "+BODY,BODY.replace("Drake","Unknown"),BODY.replace("Item Market","Nick_Name"),
                    BODY.replace("1.0 → 1.1","1.1 → 1.1"),BODY.replace("открытие интерфейса","вход в игру"),BODY+"\nИгра точно работает"):
            self.assertIsNone(parse_notice(bad,{"Drake"}))
        self.assertEqual(parse_test(REPORT,{"Drake"})["failures"],0)
        for bad in (REPORT.replace("Попыток: 3","Попыток: 0"),REPORT.replace("ошибки: 0","ошибки: 4"),
                    REPORT.replace("1.1","вероятно 1.1"),REPORT.replace("открытие интерфейса","вход в игру"),REPORT+"\nИгрок: Nick_Name[5]"):
            self.assertIsNone(parse_test(bad,{"Drake"}))
    def test_direct_case_without_test_no_implementation(self):
        self.add(age=0);b=self.read();c=b["card"];self.assertEqual(verify_basis(b),b)
        self.assertEqual(c["notice_rule"],"F11");self.assertEqual(c["notice_fix_state"],"claimed_fixed")
        self.assertEqual(c["notice_fix_review"]["rows"],[]);self.assertIn("fix_implementation_unverified",c["missing"])
        d=build_observed_draft(c,b["dependencies"]);self.assertEqual(d["state"],"research_summary")
        self.assertIn("fix_statement_not_implementation",{x["modality"] for x in d["sentences"]})
        self.assertTrue(all(x["state"]=="needs_proof" and not x["external_execution_allowed"] for x in b["plan"]["tasks"]))
        self.assertEqual(self.preview()["matched_rules"]["F11"],1)
    def test_separate_same_condition_reports_never_confirm_success(self):
        self.add();self.add(REPORT,11,20);self.public()
        b=self.read();c=b["card"];r=c["notice_fix_review"]
        self.assertEqual(r["state"],"reported_tests");self.assertEqual(len(r["rows"]),2);self.assertEqual(r["public_channel_count"],1)
        self.assertFalse(r["implementation_verified"]);self.assertFalse(r["independent_confirmation"])
        self.assertIn("fix_independent_test_missing",c["missing"])
        self.assertEqual(len(b["dependencies"]["source_tokens"]),3)
        d=build_observed_draft(c,b["dependencies"]);self.assertEqual(sum(x["modality"]=="fix_test_reported_not_independent_result" for x in d["sentences"]),2)
        self.assertEqual({x["attempts"] for x in r["rows"]},{3});self.assertNotIn("total_attempts",r)
    def test_reported_reproduction_after_fix_claim_blocks_but_not_proven_defect(self):
        self.add();self.public(REPORT.replace("ошибки: 0","ошибки: 1"))
        b=self.read();c=b["card"];r=c["notice_fix_review"];self.assertEqual(r["state"],"reported_reproduction_after_fix_claim")
        self.assertEqual(c["state"],"conflict_review");self.assertFalse(r["implementation_verified"])
        f10=next(x for x in b["readiness"]["rules"] if x["rule"]=="F10");self.assertEqual(f10["state"],"conflict_review");self.assertEqual(f10["evidence_refs"],c["conflicts"][0]["refs"]);self.assertIn("f10_independent_matching_observations_missing",f10["missing"])
        self.assertEqual(build_observed_draft(c,b["dependencies"])["sentences"],[])
        task=b["plan"]["tasks"][0];self.assertEqual(task["operation"],"review_fix_reported_reproduction");self.assertEqual(len(task["source_urls"]),2)
        self.assertFalse(task["external_execution_allowed"])
        with self.m.db() as conn:conn.execute("UPDATE messages SET text=? WHERE chat=? AND id=10",(BODY.replace("заявлено об исправлении","анонсировано исправление"),PEER))
        b=self.read();self.assertEqual(b["card"]["notice_fix_review"]["state"],"reported_tests");self.assertEqual(b["card"]["state"],"research_only");self.assertNotIn("F10",{x["rule"] for x in b["readiness"]["rules"]})
    def test_wrong_version_scenario_prior_edit_pointer_only(self):
        self.add();self.public(REPORT.replace("Версия: 1.1","Версия: 1.0"))
        r=self.read()["card"]["notice_fix_review"];self.assertEqual(r["rows"],[]);self.assertEqual(r["unresolved"][0]["reason"],"test_conditions_mismatch")
        with self.m.db() as c:c.execute("UPDATE messages SET text=? WHERE chat=? AND id=1",(REPORT,PEER-1));c.execute("UPDATE message_lifecycle SET revision=2,edit_ts=? WHERE chat=? AND id=10",(self.now,PEER))
        r=self.read()["card"]["notice_fix_review"];self.assertEqual(r["rows"],[]);self.assertEqual(r["unresolved"][0]["reason"],"prior_fix_revision_unknown")
        with self.m.db() as c:c.execute("UPDATE message_lifecycle SET revision=2,edit_ts=? WHERE chat=? AND id=10",(self.now-50,PEER));c.execute("UPDATE messages SET text=? WHERE chat=? AND id=10",(BODY.replace("\nВерсии: 1.0 → 1.1",""),PEER))
        r=self.read()["card"]["notice_fix_review"];self.assertEqual(r["unresolved"][0]["reason"],"fix_version_unverified")
    def test_exact_citing_public_report_old_case_and_loss_of_proof(self):
        self.add(age=36*3600);self.public()
        lead=next(x for x in self.p.discovery(set(),self.now,6) if x["case_key"]==KEY)
        self.assertEqual(lead["trigger"]["kind"],"exact_reference");self.assertTrue(self.p.admission(lead,self.now))
        q=ObservedQueue(self.p.path);pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        self.assertEqual(q.admitted(KEY,1)["kind"],"exact_reference")
        with self.m.db() as c:c.execute("UPDATE catalog SET payload=json_set(payload,'$.status','excluded') WHERE id=?",("tg:fixture_fix_blog",))
        self.assertIsNone(self.p.admission(lead,self.now))
        self.assertEqual(self.read()["card"]["notice_fix_review"]["rows"],[])
        pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        self.assertEqual(q.current(KEY)["generation"],2)
    def test_tamper_counts_scope_flags_and_missing(self):
        self.add();self.public();base=self.read()["card"]
        for mutate in (lambda c:c["notice_fix_review"]["rows"][0].update(attempts=1,failures=2),
                       lambda c:c["notice_fix_review"]["rows"][0].update(version="1.2"),
                       lambda c:c["notice_fix_review"]["rows"][0].update(source_scope="0"*32),
                       lambda c:c["notice_fix_review"].update(implementation_verified=True),
                       lambda c:c["notice_fix_review"].update(independent_confirmation=True),
                       lambda c:c["missing"].remove("fix_independent_test_missing")):
            c=copy.deepcopy(base);mutate(c);c["digest"]=digest({k:v for k,v in c.items() if k!="digest"})
            with self.assertRaises(ValueError):observed_dependency_map(c)
    def test_lazy_shared_once_and_bounded_candidate(self):
        self.add();self.public()
        with self.m.db() as c:MSG(c,PEER,20,self.now-100,BODY.replace("Item Market","Inventory"))
        self.public(REPORT.replace("/10","/20").replace("Item Market","Inventory"),mid=2)
        def read(app,c,now):
            ix=NoticeCorrectionIndex(app,c,now)
            with patch.object(notice_fix_tests,"collect",wraps=notice_fix_tests.collect) as scan:
                read_current_basis(app,c,notice_key(PEER,1),now,notice_index=ix);self.assertEqual(scan.call_count,0)
                for key in (KEY,notice_key(PEER,20)):self.assertEqual(len(read_current_basis(app,c,key,now,notice_index=ix)["card"]["notice_fix_review"]["rows"]),1)
                self.assertEqual(scan.call_count,1)
        self.p.snapshot(read,self.now)
        for i in range(3,17):self.public(REPORT,mid=i)
        r=self.read()["card"]["notice_fix_review"];self.assertTrue(r["scan_limited"]);self.assertLessEqual(len(r["rows"]),12)
    def test_http_actual_case_radar_shelf_and_worklist(self):
        self.add(age=0);self.public(REPORT.replace("ошибки: 0","ошибки: 1"),age=0)
        # Native report must be later in time than anchor; move anchor one second earlier.
        with self.m.db() as c:c.execute("UPDATE messages SET ts=ts-1 WHERE chat=? AND id=10",(PEER,))
        m=self.m;server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
        def get(path):
            with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
        direct="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=KEY,revision=1,entry="radar"))
        try:
            with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
                data=json.loads(get(direct+"&format=json"));self.assertEqual(data["draft"]["state"],"blocked")
                html=get(direct);self.assertIn("Отчёты о проверке исправления",html);self.assertIn("Сообщено о воспроизведении",html);self.assertIn("Сопоставление заявленных сведений · F10",html);self.assertIn("Открытый вопрос",html)
                self.assertIn("https://t.me/fixture_fix_blog/1",html);self.assertIn("Сверить заявление об исправлении",html)
                self.assertIn("Заявленное исправление",get("/editorial-workspace-v1?section=radar"))
                self.assertIn("Заявленное исправление",get("/editorial-workspace-v1?section=selection"))
                self.assertIn("Заявленные исправления",get("/editorial-workspace-v1?section=analytics"))
                body=urllib.parse.urlencode(dict(csrf=m.CSRF,action="pilot")).encode()
                for _ in range(3):
                    with urllib.request.urlopen(urllib.request.Request(base+"/editorial-workspace-queue",data=body,headers={"Authorization":auth,"Content-Type":"application/x-www-form-urlencoded"}),timeout=10) as r:r.read()
                view=json.loads(get("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]
                self.assertIn(KEY,{x["case_key"] for x in view["cases"]})
        finally:server.shutdown();server.server_close();t.join()

if __name__=="__main__":unittest.main()
