"""G02 comparable cited reports, snapshot sharing, exact metadata and HTTP."""
import base64,copy,json,os,runpy,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.brief.dependencies import digest
from cases.brief.observed_drafts import observed_dependency_map,build_observed_draft
from cases.research.observed_basis import verify_basis
from cases.research.observed_pilot import pilot_cycle
from cases.research.observed_queue import ObservedQueue
from editorial_ui.official_notice import notice_key
from editorial_ui.official_notice_corrections import NoticeCorrectionIndex
from editorial_ui import notice_fix_tests
from editorial_ui.notice_speed import parse_report
F=runpy.run_path("tests/test_workspace_speed.py")
P=F["F"];PEER=F["PEER"];MSG=F["MSG"];SOURCE=P["F"]["F"]["source"];BODY=F["BODY"];KEY=F["KEY"]
FIX=runpy.run_path("tests/test_workspace_fix_notice_tests.py")
REPORT="Замеры к публикации: https://t.me/arizona_rpcom/10\nНа сервере Drake опубликованы повторные замеры автомобиля «Fixture Racer»."+("\nТрасса:"+BODY.split("\nТрасса:",1)[1])
REPORT=REPORT.replace("318,5 км/ч; 320 км/ч; 319 км/ч","321 км/ч; 319 км/ч")
class Reports(unittest.TestCase):
    def setUp(self):
        self.p=P["NoticePilot"]();self.p.setUp();self.m=self.p.m;self.now=self.p.now
    def tearDown(self):self.p.tearDown()
    def add(self,text=BODY,mid=10,age=100):
        with self.m.db() as c:MSG(c,PEER,mid,self.now-age,text)
    def public(self,text=REPORT,handle="fixture_speed_blog",peer=PEER-1,mid=1,age=1,status="active_verified",rev=1,edit=0):
        with self.m.db() as c:
            if not c.execute("SELECT 1 FROM sources WHERE peer=?",(peer,)).fetchone():SOURCE(self.m,c,handle,peer,self.now,status=status)
            MSG(c,peer,mid,self.now-age,text,rev=rev,edit=edit)
    def read(self,key=KEY):return self.p.read(key,self.now)
    def test_exact_report_and_condition_cases(self):
        p=parse_report(REPORT,{"Drake"});self.assertEqual(p["speed_runs"],[3210,3190])
        for bad in (REPORT.replace("Drake","Unknown"),REPORT.replace("321 км/ч","321 mph"),REPORT.replace("319 км/ч","неизвестно"),REPORT+"\nИгрок: Nick_Name[5]"):
            self.assertIsNone(parse_report(bad,{"Drake"}))
    def test_separate_series_higher_report_not_record(self):
        self.add();self.public();self.add(REPORT.replace("321 км/ч","320 км/ч"),11,20)
        b=self.read();c=b["card"];r=c["notice_speed_review"];self.assertEqual(verify_basis(b),b)
        self.assertEqual(r["state"],"reported_higher_maximum");self.assertEqual(len(r["rows"]),2);self.assertEqual(r["public_channel_count"],1)
        self.assertFalse(r["record_verified"]);self.assertFalse(r["independent_confirmation"])
        self.assertEqual(c["state"],"research_only");self.assertEqual(len(b["dependencies"]["source_tokens"]),3)
        self.assertEqual({x["relation"] for x in r["rows"]},{"reported_above_claim","reported_equal_maximum"})
        self.assertNotIn("total_runs",r)
        d=build_observed_draft(c,b["dependencies"]);self.assertEqual(sum(x["modality"]=="speed_repeat_report_not_independent_measurement" for x in d["sentences"]),2)
        task=next(x for x in b["plan"]["tasks"] if x["operation"]=="verify_speed_repeats")
        self.assertEqual(task["reason"],"speed_higher_report_requires_review");self.assertIn("https://t.me/fixture_speed_blog/1",task["source_urls"])
    def test_wrong_version_track_configuration_method_and_incomplete_base(self):
        self.add()
        for i,bad in enumerate((REPORT.replace("1.2","1.3"),REPORT.replace("Fixture Track","Another Track"),REPORT.replace("№53","№54"),REPORT.replace("игровому спидометру","игровой телеметрии")),1):self.public(bad,mid=i)
        r=self.read()["card"]["notice_speed_review"];self.assertEqual(r["rows"],[]);self.assertEqual(len(r["unresolved"]),4);self.assertEqual({x["reason"] for x in r["unresolved"]},{"speed_conditions_mismatch"})
        with self.m.db() as c:c.execute("UPDATE messages SET text=? WHERE chat=? AND id=10",(F["CLAIM"],PEER))
        r=self.read()["card"]["notice_speed_review"];self.assertEqual({x["reason"] for x in r["unresolved"]},{"speed_conditions_missing"})
    def test_wrong_server_or_name_ignored_and_prior_edit_pointer(self):
        self.add();self.public(REPORT.replace("Fixture Racer","Another Racer"))
        self.assertEqual(self.read()["card"]["notice_speed_review"]["unresolved"],[])
        with self.m.db() as c:
            c.execute("UPDATE messages SET text=? WHERE chat=? AND id=1",(REPORT,PEER-1))
            c.execute("UPDATE message_lifecycle SET revision=2,edit_ts=? WHERE chat=? AND id=10",(self.now,PEER))
        r=self.read()["card"]["notice_speed_review"];self.assertEqual(r["rows"],[]);self.assertEqual(r["unresolved"][0]["reason"],"prior_speed_revision_unknown")
    def test_same_snapshot_shared_scan_across_f11_and_g02(self):
        self.add();self.public();self.add(FIX["BODY"],20,100);self.public(FIX["REPORT"].replace("/10","/20"),mid=2)
        def run(app,c,now):
            from cases.brief.official_notice import read_notice_card
            index=NoticeCorrectionIndex(app,c,now)
            with patch.object(notice_fix_tests,"scan_public_linked_posts",wraps=notice_fix_tests.scan_public_linked_posts) as scan:
                a=read_notice_card(app,c,KEY,1,now,correction_index=index)
                b=read_notice_card(app,c,notice_key(PEER,20),1,now,correction_index=index)
                self.assertEqual(scan.call_count,1)
                self.assertEqual(len(a["notice_speed_review"]["rows"]),1);self.assertEqual(len(b["notice_fix_review"]["rows"]),1)
                self.assertEqual(read_notice_card(app,c,KEY,1,now,correction_index=index),a)
                self.assertEqual(scan.call_count,1)
        self.p.snapshot(run,self.now)
    def test_pool_snapshot_binding_and_fair_report_bound(self):
        self.add();self.public();self.public(mid=2);self.public(mid=3)
        def run(app,c,now):
            pool=notice_fix_tests.scan_public_linked_posts(app,c,now,PEER)
            with self.assertRaises(ValueError):notice_fix_tests.collect(app,c,now+1,PEER,kind="G02",snapshot=pool)
            with patch.object(notice_fix_tests,"MAX_LOOKUPS",1):
                by,limited=notice_fix_tests.collect(app,c,now,PEER,kind="G02",snapshot=pool)
            self.assertEqual(len(by[KEY]["rows"]),1)
            self.assertTrue(by[KEY]["lookup_limited"]);self.assertIn("uninspected",by[KEY])
        self.p.snapshot(run,self.now)
    def test_old_case_exact_pointer_and_source_revocation(self):
        self.add(age=36*3600);self.public()
        lead=next(x for x in self.p.discovery(set(),self.now,6) if x["case_key"]==KEY)
        self.assertEqual(lead["trigger"]["kind"],"exact_reference");self.assertTrue(self.p.admission(lead,self.now))
        q=ObservedQueue(self.p.path);pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        self.assertEqual(q.admitted(KEY,1)["kind"],"exact_reference")
        with self.m.db() as c:c.execute("UPDATE catalog SET payload=json_set(payload,'$.status','excluded') WHERE id=?",("tg:fixture_speed_blog",))
        self.assertIsNone(self.p.admission(lead,self.now));self.assertEqual(self.read()["card"]["notice_speed_review"]["rows"],[])
        pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        self.assertEqual(q.current(KEY)["generation"],2)
    def test_tamper_metadata_or_relation(self):
        self.add();self.public();base=self.read()["card"]
        for mut in (lambda c:c["notice_speed_review"]["rows"][0].update(speed_version="1.3"),
                    lambda c:c["notice_speed_review"]["rows"][0].update(relation="reported_equal_maximum"),
                    lambda c:c["notice_speed_review"]["rows"][0].update(source_scope=c["notice_source"]["native_scope"]),
                    lambda c:c["notice_speed_review"].update(record_verified=True),
                    lambda c:c["missing"].remove("speed_independent_repeats_missing")):
            c=copy.deepcopy(base);mut(c);c["digest"]=digest({k:v for k,v in c.items() if k!="digest"})
            with self.assertRaises(ValueError):observed_dependency_map(c)
    def test_http_actual_report_and_plan(self):
        self.add();self.public(age=0);m=self.m;server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t1=threading.Thread(target=server.serve_forever,daemon=True);t1.start()
        base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
        def get(path):
            with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
        direct="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=KEY,revision=1,entry="radar"))
        try:
            with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
                data=json.loads(get(direct+"&format=json"));self.assertEqual(data["card"]["notice_speed_review"]["state"],"reported_higher_maximum")
                html=get(direct);self.assertIn("Связанные сообщения о повторных замерах",html);self.assertIn("сообщено о более высокой скорости",html)
                self.assertIn("https://t.me/fixture_speed_blog/1",html);self.assertIn("Рекорд не установлен",html)
        finally:server.shutdown();server.server_close();t1.join()
if __name__=="__main__":unittest.main()
