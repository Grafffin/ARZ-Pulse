"""G05 explicit scoped public game table; no person/account linkage."""
import base64,copy,datetime as dt,json,os,runpy,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.brief.dependencies import digest
from cases.brief.observed_drafts import observed_dependency_map,build_observed_draft
from cases.research.observed_basis import verify_basis
from editorial_ui.official_notice import parse_notice,notice_key,read_official_notices
from editorial_ui.notice_ranking import summary,card_values
from editorial_ui.workspace import ranking_table_html

F=runpy.run_path("tests/test_workspace_official_notice_pilot.py")
PEER=F["PEER"];MSG=F["F"]["F"]["message"];KEY=notice_key(PEER,10)
LEAD="На сервере Drake опубликован рейтинг «Fixture Winter Race»."
TABLE="Таблица: 1. Fixture_Alpha [игровой ID 123] — 100; 2. Fixture_Beta [игровой ID 456] — 90; 3. Fixture_Gamma [игровой ID 789] — 50"
BODY=LEAD+"\nПериод рейтинга: 2026-12-24 00:00 UTC+03:00 → 2026-12-28 00:00 UTC+03:00\nСостояние рейтинга: промежуточный\nМетрика рейтинга: очки\nОхват таблицы: 3 из 50\n"+TABLE

def values(body=BODY):return {k:f["value"] for k,f in parse_notice(body,{"Drake"})["reported_fields"].items()}

class RankingTests(unittest.TestCase):
    def setUp(self):
        self.p=F["NoticePilot"]();self.p.setUp();self.m=self.p.m;self.now=self.p.now
    def tearDown(self):self.p.tearDown()
    def add(self,text=BODY,mid=10,age=1):
        with self.m.db() as c:MSG(c,PEER,mid,self.now-age,text)
    def read(self):return self.p.read(KEY,self.now)
    def test_scoped_table_intermediate_and_partial_coverage(self):
        r=summary(values(),self.now);self.assertEqual(r["state"],"stated_intermediate_table")
        self.assertEqual(r["first_in_stated_table"]["game_id"],123);self.assertEqual((r["shown"],r["total_reported"]),(3,50))
        self.assertFalse(r["rank_verified"]);self.assertFalse(r["award_verified"]);self.assertFalse(r["real_identity_inferred"])
    def test_final_label_before_cutoff_vs_after(self):
        v=values(BODY.replace("промежуточный","итоговый"));cut=v["rank_period"]["end"]["utc"]
        self.assertEqual(summary(v,cut-1)["state"],"stated_final_before_cutoff")
        self.assertEqual(summary(v,cut)["state"],"stated_final_table")
        self.assertFalse(summary(v,cut)["rank_verified"])
    def test_partial_conditions_no_placement_summary(self):
        self.add(LEAD+"\n"+TABLE);c=self.read()["card"];r=summary(card_values(c),self.now)
        self.assertEqual(r["state"],"table_statement_only");self.assertNotIn("first_in_stated_table",r)
        html=ranking_table_html(c);self.assertIn("не хватает",html);self.assertNotIn("Fixture_Alpha",html)
        d=build_observed_draft(c,self.read()["dependencies"]);self.assertNotIn("Fixture_Beta",json.dumps(d,ensure_ascii=False))
    def test_no_ties_dupes_invalid_rank_or_profile_data(self):
        for bad in (BODY.replace("Drake","Unknown"),"Слух: "+BODY,BODY.replace("3 из 50","2 из 50"),
                    BODY.replace("ID 456","ID 123"),BODY.replace("Fixture_Beta","Fixture_Alpha"),BODY.replace("— 90","— 100"),
                    BODY.replace("2. Fixture_Beta","3. Fixture_Beta"),BODY.replace("2026-12-28","2026-12-23"),
                    BODY+"\nРеал: private fixture",BODY.replace("очки","богатство человека")):
            self.assertIsNone(parse_notice(bad,{"Drake"}))
    def test_actual_case_plan_and_draft_without_other_player_names(self):
        self.add();b=self.read();c=b["card"];self.assertEqual(verify_basis(b),b)
        self.assertEqual(c["notice_rule"],"G05");self.assertEqual(card_values(c),values())
        self.assertEqual({x["operation"] for x in b["plan"]["tasks"]},{"verify_rank_period","verify_rank_coverage","verify_rank_metric","verify_rank_result"})
        self.assertTrue(all(x["state"]=="needs_proof" and not x["external_execution_allowed"] for x in b["plan"]["tasks"]))
        d=build_observed_draft(c,b["dependencies"]);self.assertEqual(d["state"],"research_summary")
        self.assertNotIn("Fixture_Beta",json.dumps(d,ensure_ascii=False));self.assertNotIn("Fixture_Alpha",json.dumps(d,ensure_ascii=False))
        self.assertTrue(any(x["modality"]=="ranking_table_statement_not_placement" for x in d["sentences"]))
        self.assertEqual(self.p.snapshot(read_official_notices,self.now)["matched_rules"]["G05"],1)
    def test_tamper_coverage_and_table(self):
        self.add();c=copy.deepcopy(self.read()["card"]);f=next(x for x in c["facts"] if x["section"]=="notice_rank_coverage")
        f["attributed_text"]=f["attributed_text"].replace("3 из 50","2 из 50")
        c["digest"]=digest({k:v for k,v in c.items() if k!="digest"})
        with self.assertRaises(ValueError):observed_dependency_map(c)
    def test_correction_suppresses_result_summary(self):
        self.add(age=50);self.add("Уточнение к публикации: https://t.me/arizona_rpcom/10\n"+BODY.replace("3 из 50","3 из 51"),11,10)
        c=self.read()["card"];self.assertEqual(c["state"],"conflict_review")
        html=ranking_table_html(c);self.assertIn("Вывод о месте скрыт",html);self.assertNotIn("Первая строка",html)
    def test_http_and_queue(self):
        self.add(age=0);m=self.m;server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t1=threading.Thread(target=server.serve_forever,daemon=True);t1.start()
        base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
        def get(path):
            with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
        direct="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=KEY,revision=1,entry="radar"))
        try:
            with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
                data=json.loads(get(direct+"&format=json"));self.assertEqual(data["card"]["notice_rule"],"G05")
                html=get(direct);self.assertIn("Первая строка опубликованной таблицы",html);self.assertIn("Частичная таблица",html);self.assertIn("это не итог сезона",html)
                radar=get("/editorial-workspace-v1?section=radar");self.assertIn("Игровой рейтинг",radar);self.assertNotIn("Fixture_Beta",radar)
                self.assertIn("Игровой рейтинг",get("/editorial-workspace-v1?section=selection"))
                self.assertIn("Игровые рейтинги",get("/editorial-workspace-v1?section=analytics"))
                body=urllib.parse.urlencode(dict(csrf=m.CSRF,action="pilot")).encode()
                for _ in range(3):
                    with urllib.request.urlopen(urllib.request.Request(base+"/editorial-workspace-queue",data=body,headers={"Authorization":auth,"Content-Type":"application/x-www-form-urlencoded"}),timeout=10) as r:r.read()
                view=json.loads(get("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]
                self.assertIn(KEY,{x["case_key"] for x in view["cases"]})
        finally:server.shutdown();server.server_close();t1.join()
if __name__=="__main__":unittest.main()
