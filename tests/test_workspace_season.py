"""F12 exact local seasonal-source path and conditional calendar arithmetic."""
import base64,copy,datetime as dt,json,os,runpy,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.brief.dependencies import digest
from cases.brief.observed_drafts import observed_dependency_map,build_observed_draft
from cases.research.observed_basis import verify_basis
from cases.research.observed_pilot import pilot_cycle
from cases.research.observed_queue import ObservedQueue
from editorial_ui.official_notice import parse_notice,notice_key,read_official_notices
from editorial_ui.notice_season import scenario,card_values,parse_field
from editorial_ui.workspace import season_scenario_html

F=runpy.run_path("tests/test_workspace_official_notice_pilot.py")
PEER=F["PEER"];MSG=F["F"]["F"]["message"];KEY=notice_key(PEER,10)
LEAD="На сервере Drake объявлена сезонная система прогресса «Winter Pass»."
BODY=LEAD+"\nНачало сезона: 2026-12-24 00:00 UTC+03:00\nКонец сезона: 2026-12-28 00:00 UTC+03:00\nОчки за задание: 30\nЛимит очков в сутки: 100\nОчки на каждый уровень: 50\nЕжедневный сброс: 00:00 UTC+03:00"

def t(x):return int(dt.datetime.fromisoformat(x).timestamp())
def values(body=BODY):return {k:f["value"] for k,f in parse_notice(body,{"Drake"})["reported_fields"].items()}

class SeasonTests(unittest.TestCase):
    def setUp(self):
        self.p=F["NoticePilot"]();self.p.setUp();self.m=self.p.m;self.now=self.p.now
    def tearDown(self):self.p.tearDown()
    def add(self,text=BODY,mid=10,age=1):
        with self.m.db() as c:MSG(c,PEER,mid,self.now-age,text)
    def read(self):return self.p.read(KEY,self.now)
    def test_calendar_boundary_and_unknown_current_cap(self):
        v=values();r=scenario(v,t("2026-12-25T01:00:00+03:00"))
        self.assertEqual(r["eligible_reset_windows"],3)
        self.assertEqual(r["full_awards_points_upper"],270)
        self.assertEqual(r["full_awards_points_if_first_window_used"],180)
        self.assertEqual((r["additional_levels_lower"],r["additional_levels_theoretical_upper"],r["full_awards_levels_upper"]),(0,6,5))
        self.assertEqual(r["full_awards_levels_if_first_window_used"],3)
        self.assertEqual(scenario(v,t("2026-12-27T23:59:59+03:00"))["eligible_reset_windows"],1)
        self.assertEqual(scenario(v,t("2026-12-28T00:00:00+03:00"))["state"],"stated_period_ended")
        self.assertEqual(scenario(v,t("2026-12-23T00:00:00+03:00"))["eligible_reset_windows"],4)
        self.assertIsNone(r["actual_progress"]);self.assertFalse(r["actual_achievable_verified"])
    def test_missing_and_incompatible_dates_no_estimate(self):
        body=BODY.replace("\nЕжедневный сброс: 00:00 UTC+03:00","")
        self.assertEqual(scenario(values(body),self.now)["missing"],["season_reset"])
        for bad in (BODY.replace("2026-12-28","2026-12-23"),BODY.replace("2026-12-28","2028-12-28"),
                    BODY.replace("00:00 UTC+03:00","00:00 UTC+14:30"),BODY.replace("Очки за задание: 30","Очки за задание: 0"),
                    BODY.replace("на каждый уровень","на первый уровень"),"Слух: "+BODY,BODY+"\nИгрок: Nick_Name[5]",BODY.replace("Drake","Unknown")):
            self.assertIsNone(parse_notice(bad,{"Drake"}))
    def test_distinct_reset_timezone_and_partial_award_assumption(self):
        v=values(BODY.replace("Ежедневный сброс: 00:00 UTC+03:00","Ежедневный сброс: 04:00 UTC+00:00"))
        r=scenario(v,t("2026-12-27T06:59:59+03:00"))
        self.assertEqual(r["eligible_reset_windows"],2)
        r=scenario(v,t("2026-12-27T07:00:00+03:00"));self.assertEqual(r["eligible_reset_windows"],1)
        v["season_award"]=200;r=scenario(v,t("2026-12-27T07:00:00+03:00"))
        self.assertEqual(r["full_awards_points_upper"],0);self.assertEqual(r["additional_points_upper_if_cap_available"],100)
    def test_clock_only_changes_calculation_not_case_generation(self):
        self.add();a=self.read();first=observed_dependency_map(a["card"])["projection_token"]
        # The estimate is a view, not evidence. Advancing the clock must not
        # reschedule the case solely because a displayed forecast changed.
        b=self.p.read(KEY,self.now+60)
        self.assertEqual(observed_dependency_map(b["card"])["projection_token"],first)
        self.assertNotEqual(a["card"]["as_of"],b["card"]["as_of"])
        self.assertEqual(a["plan"]["digest"],b["plan"]["digest"])
    def test_partial_season_does_not_invent_date_or_reset(self):
        self.add(LEAD+"\nОчки за задание: 30");c=self.read()["card"]
        self.assertEqual(c["notice_rule"],"F12")
        s=season_scenario_html(c);self.assertIn("Для расчёта не хватает",s)
        self.assertNotIn("теоретический предел",s)
        self.assertIn("notice_missing_season_reset",c["missing"])
    def test_actual_case_plan_and_draft(self):
        self.add();b=self.read();c=b["card"];self.assertEqual(verify_basis(b),b)
        self.assertEqual(c["notice_rule"],"F12");self.assertEqual(card_values(c),values())
        self.assertEqual({x["operation"] for x in b["plan"]["tasks"]},{"verify_season_period","verify_season_awards","verify_season_reset","verify_season_availability"})
        self.assertTrue(all(x["state"]=="needs_proof" and not x["external_execution_allowed"] for x in b["plan"]["tasks"]))
        d=build_observed_draft(c,b["dependencies"]);self.assertEqual(d["state"],"research_summary")
        self.assertTrue(all(x["modality"] in ("season_progress_statement_not_execution","season_condition_stated_unverified") for x in d["sentences"]))
        self.assertEqual(len(d["sentences"]),7);self.assertNotIn("actual_progress",json.dumps(d))
        self.assertEqual(self.p.snapshot(read_official_notices,self.now)["matched_rules"]["F12"],1)
    def test_malformed_projection_and_cross_field_validation(self):
        self.add();c=copy.deepcopy(self.read()["card"])
        f=next(x for x in c["facts"] if x["section"]=="notice_season_end")
        f["attributed_text"]=f["attributed_text"].replace("2026-12-28","2026-12-23")
        c["digest"]=digest({k:v for k,v in c.items() if k!="digest"})
        with self.assertRaises(ValueError):observed_dependency_map(c)
    def test_correction_suppresses_calculation_instead_of_silent_replacement(self):
        self.add(age=50);self.add("Уточнение к публикации: https://t.me/arizona_rpcom/10\n"+BODY.replace("100","120"),11,10)
        c=self.read()["card"];self.assertEqual(c["state"],"conflict_review")
        self.assertIn("Расчёт скрыт",season_scenario_html(c));self.assertNotIn("теоретический предел",season_scenario_html(c))
        self.assertEqual(c["notice_correction_review"]["unresolved"][0]["reason"],"current_wording_unsupported")
    def test_actual_http_and_queue(self):
        self.add(age=0);m=self.m;server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t1=threading.Thread(target=server.serve_forever,daemon=True);t1.start()
        base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
        def get(path):
            with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
        direct="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=KEY,revision=1,entry="radar"))
        try:
            with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
                data=json.loads(get(direct+"&format=json"));self.assertEqual(data["card"]["notice_rule"],"F12")
                html=get(direct);self.assertIn("Сезон · условный расчёт прогресса",html);self.assertIn("теоретический предел",html);self.assertIn("Фактическое начисление",html)
                self.assertIn("Сезонный прогресс",get("/editorial-workspace-v1?section=radar"))
                self.assertIn("Сезонный прогресс",get("/editorial-workspace-v1?section=selection"))
                self.assertIn("Сезонный прогресс",get("/editorial-workspace-v1?section=analytics"))
                body=urllib.parse.urlencode(dict(csrf=m.CSRF,action="pilot")).encode()
                for _ in range(3):
                    with urllib.request.urlopen(urllib.request.Request(base+"/editorial-workspace-queue",data=body,headers={"Authorization":auth,"Content-Type":"application/x-www-form-urlencoded"}),timeout=10) as r:r.read()
                view=json.loads(get("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]
                self.assertIn(KEY,{x["case_key"] for x in view["cases"]})
        finally:server.shutdown();server.server_close();t1.join()

if __name__=="__main__":unittest.main()
