"""Actual local G03 preview/card/basis/queue regression; no network except loopback."""
import base64,copy,json,os,runpy,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.brief.dependencies import digest
from cases.brief.observed_drafts import observed_dependency_map,build_observed_draft
from cases.research.observed_basis import verify_basis
from cases.research.observed_pilot import pilot_cycle
from cases.research.observed_queue import ObservedQueue
from editorial_ui.official_notice import parse_notice,notice_key,read_official_notices
from editorial_ui.notice_item_change import parse_field,field_value,valid_field_text
from editorial_ui.read import read_workspace
from editorial_ui.radar_render import official_notice_html

F=runpy.run_path("tests/test_workspace_official_notice_pilot.py")
PEER=F["PEER"];MSG=F["F"]["F"]["message"]
KEY=notice_key(PEER,10)
LEAD="На сервере Drake изменено свойство предмета «Fixture Ring»."
BODY=LEAD+"\nВерсии: 1.0 → 1.1\nСвойство: бонус опыта; до: 0%; после: 15%\nАктивация: при использовании\nОграничение: игрокам от 15 уровня"
HEADER="Уточнение к публикации: https://t.me/arizona_rpcom/10\n"

class ItemChange(unittest.TestCase):
    def setUp(self):
        self.p=F["NoticePilot"]();self.p.setUp();self.m=self.p.m;self.now=self.p.now
    def tearDown(self):self.p.tearDown()
    def add(self,text=BODY,mid=10,age=20,**kwargs):
        with self.m.db() as c:MSG(c,PEER,mid,self.now-age,text,**kwargs)
    def read(self,key=KEY):return self.p.read(key,self.now)
    def preview(self):return self.p.snapshot(read_official_notices,self.now)
    def test_strict_positive_families_and_roundtrip(self):
        for line,kind in (
              ("Бонус опыта: 0% → 15%","xp_bonus"),
              ("Шанс срабатывания: 5% -> 10%","proc_chance"),
              ("Время восстановления: 60 с → 45 с","cooldown"),
              ("Длительность эффекта: 0 с → 30 с","duration"),
              ("Восстановление здоровья: 20 ед. → 50 ед.","health_restore"),
              ("Вместимость: 1 ед → 2 ед","capacity")):
            with self.subTest(line=line):
                p=parse_notice(LEAD+"\n"+line,{"Drake"});self.assertEqual(p["rule_id"],"G03")
                v=p["reported_fields"]["property_change"]["value"];self.assertEqual(v["kind"],kind)
                self.assertTrue(valid_field_text("property_change",field_value("property_change",v)))
                self.assertFalse(p["verified"]);self.assertEqual(len(p["missing"]),3)
        p=parse_notice(BODY,{"Drake"});self.assertEqual(p["missing"],[]);self.assertEqual(len(p["needs_verification"]),4)
        new=BODY.replace(LEAD,"На сервере Drake предмет «Fixture Ring» получил новое свойство.")
        self.assertIsNotNone(parse_notice(new,{"Drake"}))
        self.assertIsNone(parse_notice(new.replace("до: 0%","до: 5%"),{"Drake"}))
    def test_negative_ambiguous_malformed_or_unsupported(self):
        malformed=(LEAD, "Слух: "+BODY, "Если "+BODY, "«"+BODY+"»",BODY.replace("Drake","Unknown"),
                   BODY.replace("Drake","drake"),BODY.replace("Fixture Ring","Nick_Name[123]"),
                   BODY.replace("15%","15 с"),BODY.replace("15%","0%"),BODY.replace("15%","1001%"),
                   BODY.replace("15%","-15%"),BODY.replace("15%","15-20%"),BODY.replace("15%","0015%"),
                   BODY.replace("бонус опыта","шанс срабатывания").replace("15%","101%"),
                   BODY.replace("1.0 → 1.1","1.0 → 1.0"),BODY.replace("1.0 → 1.1","v1 → v2"),
                   BODY.replace("при использовании","возможно при использовании"),
                   BODY.replace("игрокам от 15 уровня","игрокам от 15 или 20 уровня"),
                   BODY+"\nАктивация: при экипировке",BODY.replace("Активация: при использовании","Ограничение: без ограничения уровня"),
                   BODY.replace("бонус опыта","неизвестное свойство"),
                   LEAD+"\nСвойство: бонус опыта; до: 0%; после: 15% (слух)")
        for b in malformed:
            with self.subTest(b=b):self.assertIsNone(parse_notice(b,{"Drake"}))
        for bad in ({"kind":"xp_bonus","before":False,"after":15},{"kind":"xp_bonus","before":0,"after":1001},
                    {"kind":"health_restore","before":0,"after":1,"extra":True}):
            with self.assertRaises(ValueError):field_value("property_change",bad)
    def test_source_preview_and_research_only_pointer(self):
        self.add()
        self.add("Возможно, у предмета изменился бонус опыта SECRET_FIXTURE",11,10)
        d=self.preview();r=next(x for x in d["rows"] if x["rule_id"]=="G03")
        self.assertEqual(r["case_key"],KEY);self.assertEqual(r["server"],"Drake");self.assertEqual(len(r["research_tasks"]),4)
        self.assertFalse(any(t["executable"] for t in r["research_tasks"]))
        self.assertEqual(d["matched_rules"]["G03"],1)
        self.assertIn("item_property_wording",next(x for x in d["unresolved"] if x["url"].endswith("/11"))["topics"])
        self.assertNotIn("SECRET_FIXTURE",repr(d))
        self.assertIsNone(self.read(notice_key(PEER,11)))
        h=official_notice_html(d);self.assertIn("Сценарий проверки, не результат",h);self.assertIn("0% → 15%",h)
        self.assertIn("Изменение свойства предмета",h)
    def test_card_draft_readiness_plan_and_queue(self):
        self.add(age=0);b=self.read();self.assertEqual(verify_basis(b),b)
        c=b["card"];self.assertEqual(c["notice_rule"],"G03")
        self.assertEqual(c["server_source_labels"],["Drake"]);self.assertFalse(c["server_verified"])
        self.assertEqual(len(c["facts"]),5);self.assertEqual(len(c["timeline"]),1)
        self.assertEqual(len(b["dependencies"]["source_tokens"]),1)
        self.assertEqual([x["rule"] for x in b["readiness"]["rules"]],["G03"])
        self.assertIn("item_comparable_versioned_observations_missing",c["missing"])
        d=build_observed_draft(c,b["dependencies"]);self.assertEqual(d["state"],"research_summary")
        prop=next(x for x in d["sentences"] if x["group"]=="notice_property_change")
        self.assertEqual(prop["modality"],"item_property_comparison_stated_not_observed")
        self.assertIn("0% → 15%",prop["text"]);self.assertFalse(d["publication_ready"])
        self.assertEqual({x["operation"] for x in b["plan"]["tasks"]},
            {"verify_item_versions","verify_item_property","verify_item_conditions","verify_item_scenario"})
        self.assertTrue(all(x["state"]=="needs_proof" and not x["external_execution_allowed"] for x in b["plan"]["tasks"]))
        lead=next(x for x in self.p.discovery(set(),self.now,6) if x["case_key"]==KEY)
        self.assertEqual(lead["trigger"]["kind"],"official_notice");self.assertEqual(self.p.admission(lead,self.now),b)
        q=ObservedQueue(self.p.path)
        for _ in range(3):pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        rows=q.generation_rows(KEY,1);self.assertEqual(len(rows),5)
        self.assertEqual(sum(x["state"]=="done" for x in rows),1)
        self.assertEqual(sum(x["state"]=="blocked" for x in rows),4)
        with self.m.db() as conn:self.assertEqual(conn.execute("SELECT COUNT(*) FROM editorial_events").fetchone()[0],0)
    def test_partial_property_stays_research(self):
        self.add(LEAD+"\nБонус опыта: 0% → 15%")
        b=self.read();self.assertEqual(b["card"]["notice_fields"],["property_change"])
        self.assertIn("notice_missing_version_pair",b["card"]["missing"]);self.assertIn("notice_missing_activation",b["card"]["missing"])
        self.assertIn("notice_missing_restriction",b["card"]["missing"])
        self.assertFalse(build_observed_draft(b["card"],b["dependencies"])["independent_confirmation"])
    def test_forged_facts_or_missing_gates_rejected(self):
        self.add();b=self.read()
        def bad_prop(c):
            next(x for x in c["facts"] if x["section"]=="notice_property_change")["attributed_text"]="В публикации указано: заявленное изменение свойства — бонус опыта: 0% → 9000%."
        for mutate in (bad_prop,lambda c:c["missing"].remove("item_comparable_versioned_observations_missing"),
                       lambda c:c.update(server_source_labels=["Mesa"]),lambda c:c.update(notice_rule="I01"),
                       lambda c:c.update(notice_fields=["activation","restriction","version_pair"])):
            c=copy.deepcopy(b["card"]);mutate(c);c["digest"]=digest({k:v for k,v in c.items() if k!="digest"})
            with self.assertRaises(ValueError):observed_dependency_map(c)
    def test_edit_withdrawal_stale_admission_and_generation(self):
        self.add(age=0);q=ObservedQueue(self.p.path)
        lead=next(x for x in self.p.discovery(set(),self.now,6) if x["case_key"]==KEY)
        for _ in range(3):pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        with self.m.db() as c:
            c.execute("UPDATE messages SET text=? WHERE chat=? AND id=10",(BODY.replace("15%","25%"),PEER))
            c.execute("UPDATE message_lifecycle SET revision=2,edit_ts=? WHERE chat=? AND id=10",(self.now,PEER))
        self.assertIsNone(self.p.admission(lead,self.now))
        pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        self.assertEqual(q.current(KEY)["generation"],2)
        self.assertTrue(all(x["state"]=="superseded" for x in q.generation_rows(KEY,1)))
        with self.m.db() as c:c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=10",(PEER,))
        self.assertIsNone(self.read());pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        self.assertTrue(all(x["state"]=="superseded" for x in q.generation_rows(KEY,2)))
    def test_exact_correction_same_property_and_different_property_pointer(self):
        self.add(age=100);self.add(HEADER+BODY.replace("15%","25%"),11,1)
        b=self.read();c=b["card"];r=c["notice_correction_review"]["rows"][0]
        self.assertEqual(r["changed_fields"][0]["field"],"property_change")
        self.assertEqual(r["changed_fields"][0]["current_value"]["after"],25)
        self.assertEqual(len(b["dependencies"]["source_tokens"]),2)
        self.assertEqual(build_observed_draft(c,b["dependencies"])["state"],"blocked")
        self.assertEqual(b["plan"]["tasks"][0]["operation"],"review_notice_correction")
        self.assertEqual(verify_basis(b),b)
        with self.m.db() as conn:conn.execute("UPDATE messages SET text=? WHERE chat=? AND id=11",(HEADER+BODY.replace("бонус опыта","шанс срабатывания"),PEER))
        c=self.read()["card"];self.assertEqual(c["notice_correction_review"]["rows"],[])
        self.assertEqual(c["notice_correction_review"]["unresolved"][0]["reason"],"current_wording_unsupported")
        self.assertFalse(any(x["section"]=="notice_correction_property_change" for x in c["facts"]))
    def test_http_radar_case_shelf_analytics_queue(self):
        self.add(age=0);m=self.m
        server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
        def get(path):
            with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
        direct="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=KEY,revision=1,entry="radar"))
        try:
            with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
                data=json.loads(get(direct+"&format=json"));self.assertEqual(data["draft"]["state"],"research_summary")
                h=get(direct);self.assertIn("Изменение свойства предмета",h);self.assertIn("Практический сценарий проверки",h)
                self.assertIn("Сверить числовые свойства",h);self.assertIn("0% → 15%",h)
                self.assertIn("Изменение свойства предмета",get("/editorial-workspace-v1?section=radar"))
                self.assertIn("Изменение свойства предмета",get("/editorial-workspace-v1?section=selection"))
                self.assertIn("Изменения свойств предметов",get("/editorial-workspace-v1?section=analytics"))
                body=urllib.parse.urlencode(dict(csrf=m.CSRF,action="pilot")).encode()
                for _ in range(3):
                    with urllib.request.urlopen(urllib.request.Request(base+"/editorial-workspace-queue",data=body,headers={"Authorization":auth,"Content-Type":"application/x-www-form-urlencoded"}),timeout=10) as r:r.read()
                view=json.loads(get("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]
                self.assertIn(KEY,{x["case_key"] for x in view["cases"]})
                self.assertIn("Сверить числовые свойства",get("/editorial-workspace-v1?section=investigations"))
        finally:server.shutdown();server.server_close();t.join()

if __name__=="__main__":unittest.main()
