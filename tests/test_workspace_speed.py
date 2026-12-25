"""G02 source-attributed speed claim versus reported protocol; local entry points."""
import base64,copy,json,os,runpy,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.brief.dependencies import digest
from cases.brief.observed_drafts import observed_dependency_map,build_observed_draft
from cases.research.observed_basis import verify_basis
from editorial_ui.official_notice import parse_notice,notice_key,read_official_notices
from editorial_ui.notice_speed import summary,card_values,parse_field
from editorial_ui.workspace import speed_protocol_html

F=runpy.run_path("tests/test_workspace_official_notice_pilot.py")
PEER=F["PEER"];MSG=F["F"]["F"]["message"];KEY=notice_key(PEER,10)
LEAD="На сервере Drake заявлен рекорд скорости автомобиля «Fixture Racer»."
CLAIM=LEAD+"\nЗаявленная скорость: 320 км/ч"
BODY=CLAIM+"\nТрасса: «Fixture Track»\nМодификации: конфигурация №53\nВерсия: 1.2\nМетод измерения: максимум по игровому спидометру\nПовторные замеры: 318,5 км/ч; 320 км/ч; 319 км/ч"

def values(body=BODY):return {k:f["value"] for k,f in parse_notice(body,{"Drake"})["reported_fields"].items()}

class SpeedTests(unittest.TestCase):
    def setUp(self):
        self.p=F["NoticePilot"]();self.p.setUp();self.m=self.p.m;self.now=self.p.now
    def tearDown(self):self.p.tearDown()
    def add(self,text=BODY,mid=10,age=1):
        with self.m.db() as c:MSG(c,PEER,mid,self.now-age,text)
    def read(self):return self.p.read(KEY,self.now)
    def test_exact_record_and_decimal_range(self):
        v=values();self.assertEqual(v["speed_configuration"],53);r=summary(v)
        self.assertEqual((r["claim"],r["minimum"],r["maximum"],r["run_count"]),(3200,3185,3200,3))
        self.assertTrue(r["exact_claim_in_runs"]);self.assertFalse(r["record_verified"]);self.assertFalse(r["protocol_verified"])
        self.assertEqual(values(BODY.replace("конфигурация №53","без модификаций"))["speed_configuration"],"stock")
    def test_no_scope_inference_or_mixed_units(self):
        for bad in (BODY.replace("Drake","Unknown"),"Слух: "+BODY,BODY.replace("320 км/ч","320 mph"),
                    BODY.replace("318,5 км/ч","318-320 км/ч"),BODY.replace("1.2","вероятно 1.2"),
                    BODY.replace("максимум по игровому спидометру","средняя скорость"),
                    BODY.replace("конфигурация №53","обычный тюнинг"),BODY+"\nИгрок: Nick_Name[5]",BODY.replace("319 км/ч","1700 км/ч")):
            self.assertIsNone(parse_notice(bad,{"Drake"}))
    def test_incomplete_protocol_plain_statement_only(self):
        self.add(CLAIM);b=self.read();c=b["card"];r=summary(card_values(c))
        self.assertEqual(r["state"],"claim_only");self.assertIn("speed_runs",r["missing"]);self.assertNotIn("maximum",r)
        self.assertIn("Для протокола не хватает",speed_protocol_html(c))
        self.assertEqual(len(build_observed_draft(c,b["dependencies"])["sentences"]),2)
    def test_claim_not_in_reported_series_never_proven_defect(self):
        self.add(BODY.replace("Заявленная скорость: 320","Заявленная скорость: 321"))
        b=self.read();c=b["card"];r=summary(card_values(c))
        self.assertEqual(r["claim_relation"],"above_reported_range");self.assertFalse(r["exact_claim_in_runs"])
        self.assertFalse(r["record_verified"]);self.assertEqual(c["state"],"research_only")
        self.assertIn("не встречается в перечисленных повторах",speed_protocol_html(c))
    def test_actual_case_plan_and_draft(self):
        self.add();b=self.read();c=b["card"];self.assertEqual(verify_basis(b),b)
        self.assertEqual(c["notice_rule"],"G02");self.assertEqual(card_values(c),values())
        self.assertEqual({x["operation"] for x in b["plan"]["tasks"]},{"verify_speed_protocol","verify_speed_scope","verify_speed_repeats","verify_speed_record"})
        self.assertTrue(all(x["state"]=="needs_proof" and not x["external_execution_allowed"] for x in b["plan"]["tasks"]))
        d=build_observed_draft(c,b["dependencies"]);self.assertEqual(d["state"],"research_summary")
        self.assertTrue(all(x["modality"] in ("speed_record_claim_not_verified","speed_protocol_statement_not_measurement") for x in d["sentences"]))
        self.assertEqual(len(d["sentences"]),7)
        self.assertEqual(self.p.snapshot(read_official_notices,self.now)["matched_rules"]["G02"],1)
    def test_edit_and_correction_no_silent_replacement(self):
        self.add(age=50);self.add("Уточнение к публикации: https://t.me/arizona_rpcom/10\n"+BODY.replace("Заявленная скорость: 320","Заявленная скорость: 321"),11,10)
        c=self.read()["card"];self.assertEqual(c["state"],"conflict_review")
        self.assertIn("Сопоставление скрыто",speed_protocol_html(c));self.assertNotIn("Диапазон заявленных повторов",speed_protocol_html(c))
        self.assertEqual(c["notice_correction_review"]["unresolved"][0]["reason"],"current_wording_unsupported")
    def test_tampered_invalid_measurements(self):
        self.add();c=copy.deepcopy(self.read()["card"]);f=next(x for x in c["facts"] if x["section"]=="notice_speed_runs")
        f["attributed_text"]=f["attributed_text"].replace("318,5 км/ч","318,5 mph")
        c["digest"]=digest({k:v for k,v in c.items() if k!="digest"})
        with self.assertRaises(ValueError):observed_dependency_map(c)
    def test_http_and_queue(self):
        self.add(age=0);m=self.m;server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t1=threading.Thread(target=server.serve_forever,daemon=True);t1.start()
        base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
        def get(path):
            with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
        direct="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=KEY,revision=1,entry="radar"))
        try:
            with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
                data=json.loads(get(direct+"&format=json"));self.assertEqual(data["card"]["notice_rule"],"G02")
                html=get(direct);self.assertIn("Протокол заявленного рекорда скорости",html);self.assertIn("318,5 км/ч",html);self.assertIn("Рекорд не подтверждён",html)
                self.assertIn("Заявленный рекорд скорости",get("/editorial-workspace-v1?section=radar"))
                self.assertIn("Заявленный рекорд скорости",get("/editorial-workspace-v1?section=selection"))
                self.assertIn("Заявленные рекорды скорости",get("/editorial-workspace-v1?section=analytics"))
                body=urllib.parse.urlencode(dict(csrf=m.CSRF,action="pilot")).encode()
                for _ in range(3):
                    with urllib.request.urlopen(urllib.request.Request(base+"/editorial-workspace-queue",data=body,headers={"Authorization":auth,"Content-Type":"application/x-www-form-urlencoded"}),timeout=10) as r:r.read()
                view=json.loads(get("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]
                self.assertIn(KEY,{x["case_key"] for x in view["cases"]})
        finally:server.shutdown();server.server_close();t1.join()
if __name__=="__main__":unittest.main()
