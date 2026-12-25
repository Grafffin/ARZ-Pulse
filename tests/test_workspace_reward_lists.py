"""G04 possible reward lists, exact current case/queue, no probability inference."""
import base64,copy,json,os,runpy,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.brief.dependencies import digest
from cases.brief.observed_drafts import observed_dependency_map,build_observed_draft
from cases.research.observed_basis import verify_basis
from cases.research.observed_pilot import pilot_cycle
from cases.research.observed_queue import ObservedQueue
from editorial_ui.official_notice import parse_notice,notice_key,read_official_notices
from editorial_ui.notice_rewards import field_value,valid_field_text
from editorial_ui.radar_render import official_notice_html

F=runpy.run_path("tests/test_workspace_official_notice_pilot.py")
PEER=F["PEER"];MSG=F["F"]["F"]["message"]
KEY=notice_key(PEER,10)
LEAD="На сервере Drake опубликован список возможных наград кейса «Fixture Case»."
BODY=LEAD+"\nID кейса: 123\nВерсия: 1.0\nВозможные награды: «Fixture Ring» (ID 456); «Fixture Box»; «Fixture Badge» (ID 789)"
HEADER="Уточнение к публикации: https://t.me/arizona_rpcom/10\n"

class RewardLists(unittest.TestCase):
    def setUp(self):
        self.p=F["NoticePilot"]();self.p.setUp();self.m=self.p.m;self.now=self.p.now
    def tearDown(self):self.p.tearDown()
    def add(self,text=BODY,mid=10,age=20):
        with self.m.db() as c:MSG(c,PEER,mid,self.now-age,text)
    def read(self,key=KEY):return self.p.read(key,self.now)
    def preview(self):return self.p.snapshot(read_official_notices,self.now)
    def test_strict_list_event_bullets_and_optional_ids(self):
        p=parse_notice(BODY,{"Drake"});self.assertEqual(p["rule_id"],"G04");self.assertEqual(p["reward_kind"],"case")
        self.assertEqual(p["missing"],[]);self.assertFalse(p["verified"])
        for k,r in p["reported_fields"].items():self.assertTrue(valid_field_text(k,field_value(k,r["value"])))
        self.assertIsNone(p["reported_fields"]["reward_list"]["value"][1]["item_id"])
        event=BODY.replace("кейса","события").replace("ID кейса","ID события")
        self.assertEqual(parse_notice(event,{"Drake"})["reward_kind"],"event")
        bullet=BODY.replace("Возможные награды: ","Возможные награды:\n- ").replace("; ","\n• ")
        self.assertEqual(parse_notice(bullet,{"Drake"})["reported_fields"]["reward_list"]["value"],p["reported_fields"]["reward_list"]["value"])
        partial=parse_notice(LEAD+"\nВозможные награды: «Fixture Box»",{"Drake"})
        self.assertEqual(partial["missing"],["reward_container_id","reward_version"])
    def test_no_probabilities_player_refs_or_ambiguous_list(self):
        bad=(LEAD, "Слух: "+BODY, "Если "+BODY, BODY.replace("Drake","Unknown"),
             BODY.replace("Drake","drake"),BODY.replace("Fixture Case","Nick_Name[123]"),
             BODY.replace("Fixture Ring","Nick_Name"),BODY.replace("ID 456","ID 0"),
             BODY.replace("ID 789","ID 456"),BODY.replace("Fixture Box","fixture ring"),
             BODY.replace("ID кейса: 123","ID события: 123"),
             BODY.replace("Версия: 1.0","Версия: предположительно 1.0"),
             BODY.replace("Fixture Box","Fixture Box» 20% «"),
             BODY+"\nШанс: 10%",BODY+"\nID кейса: 321",
             BODY.replace("Возможные награды: ","Гарантированные награды: "),
             LEAD+"\nВозможные награды: "+"; ".join("«Fixture "+str(i)+"»" for i in range(9)))
        for text in bad:
            with self.subTest(text=text):self.assertIsNone(parse_notice(text,{"Drake"}))
        for value in ([{"label":"Fixture","item_id":True}], [{"label":"Fixture","item_id":1,"probability":0.2}]):
            with self.assertRaises(ValueError):field_value("reward_list",value)
    def test_actual_case_draft_and_queue_no_inference(self):
        self.add(age=0);b=self.read();self.assertEqual(verify_basis(b),b);c=b["card"]
        self.assertEqual(c["notice_rule"],"G04");self.assertEqual(c["notice_reward_kind"],"case")
        self.assertEqual(c["server_source_labels"],["Drake"]);self.assertFalse(c["server_verified"])
        self.assertEqual(len(c["facts"]),4);self.assertEqual(len(b["dependencies"]["source_tokens"]),1)
        self.assertIn("reward_denominator_unverified",c["missing"]);self.assertIn("reward_observation_missing",c["missing"])
        d=build_observed_draft(c,b["dependencies"]);self.assertEqual(d["state"],"research_summary")
        self.assertIn("possible_rewards_stated_not_odds",{x["modality"] for x in d["sentences"]})
        self.assertFalse(d["publication_ready"]);self.assertFalse(d["independent_confirmation"])
        self.assertEqual({x["operation"] for x in b["plan"]["tasks"]},{"verify_reward_list","verify_reward_observations","verify_reward_scope","verify_reward_sample"})
        self.assertTrue(all(x["state"]=="needs_proof" and not x["external_execution_allowed"] for x in b["plan"]["tasks"]))
        q=ObservedQueue(self.p.path)
        for _ in range(3):pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        rows=q.generation_rows(KEY,1);self.assertEqual(sum(r["state"]=="done" for r in rows),1);self.assertEqual(sum(r["state"]=="blocked" for r in rows),4)
        with self.m.db() as conn:self.assertEqual(conn.execute("SELECT COUNT(*) FROM editorial_events").fetchone()[0],0)
    def test_watch_only_list_and_no_odds_display(self):
        self.add();self.add("Слух: награды кейса SECRET_FIXTURE неизвестны",11)
        p=self.preview();self.assertEqual(p["matched_rules"]["G04"],1)
        self.assertIn("reward_list_wording",next(r for r in p["unresolved"] if r["url"].endswith("/11"))["topics"])
        self.assertNotIn("SECRET_FIXTURE",repr(p));self.assertIsNone(self.read(notice_key(PEER,11)))
        html=official_notice_html(p);self.assertIn("Возможные награды",html);self.assertIn("Fixture Ring",html)
        self.assertIn("вероятность не подтверждены",html)
    def test_correction_identity_and_order_only(self):
        self.add(age=100)
        rearranged=BODY.replace("«Fixture Ring» (ID 456); «Fixture Box»; «Fixture Badge» (ID 789)","«Fixture Box»; «Fixture Badge» (ID 789); «Fixture Ring» (ID 456)")
        self.add(HEADER+rearranged,11,1)
        self.assertEqual(self.read()["card"]["notice_correction_review"]["rows"],[])
        with self.m.db() as c:c.execute("UPDATE messages SET text=? WHERE chat=? AND id=11",(HEADER+BODY.replace("Fixture Box","Fixture Other"),PEER))
        b=self.read();c=b["card"];r=c["notice_correction_review"]["rows"][0]
        self.assertEqual(r["changed_fields"][0]["field"],"reward_list")
        self.assertEqual(build_observed_draft(c,b["dependencies"])["state"],"blocked")
        self.assertEqual(b["plan"]["tasks"][0]["operation"],"review_notice_correction")
        with self.m.db() as conn:conn.execute("UPDATE messages SET text=? WHERE chat=? AND id=11",(HEADER+BODY.replace("123","124").replace("Fixture Box","Fixture Other"),PEER))
        c=self.read()["card"];self.assertEqual(c["notice_correction_review"]["rows"],[])
        self.assertEqual(c["notice_correction_review"]["unresolved"][0]["reason"],"current_wording_unsupported")
    def test_tampering_and_source_withdrawal(self):
        self.add();b=self.read()
        def bad(c):
            next(f for f in c["facts"] if f["section"]=="notice_reward_list")["attributed_text"]="В публикации указано: возможные награды — «Fixture Ring» (ID 456); 20%."
        for mutate in (bad,lambda c:c.update(notice_reward_kind="event"),lambda c:c["missing"].remove("reward_denominator_unverified"),
                       lambda c:c.update(server_source_labels=["Mesa"]),lambda c:c.update(notice_fields=["reward_version"])):
            c=copy.deepcopy(b["card"]);mutate(c);c["digest"]=digest({k:v for k,v in c.items() if k!="digest"})
            with self.assertRaises(ValueError):observed_dependency_map(c)
        lead=next(x for x in self.p.discovery({(notice_key(PEER,i),self.p.read(notice_key(PEER,i),self.now)["projection"]) for i in (1,2)},self.now,6) if x["case_key"]==KEY)
        with self.m.db() as c:c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=10",(PEER,))
        self.assertIsNone(self.read());self.assertIsNone(self.p.admission(lead,self.now))
    def test_http_actual_case_radar_shelf_and_worklist(self):
        self.add(age=0);m=self.m
        server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
        def get(path):
            with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
        direct="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=KEY,revision=1,entry="radar"))
        try:
            with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
                data=json.loads(get(direct+"&format=json"));self.assertEqual(data["card"]["notice_rule"],"G04")
                h=get(direct);self.assertIn("Возможные награды из списка",h);self.assertIn("Fixture Ring",h)
                self.assertIn("вероятность неизвестны",h)
                self.assertIn("Возможные награды",get("/editorial-workspace-v1?section=radar"))
                self.assertIn("Возможные награды",get("/editorial-workspace-v1?section=selection"))
                self.assertIn("Списки возможных наград",get("/editorial-workspace-v1?section=analytics"))
                body=urllib.parse.urlencode(dict(csrf=m.CSRF,action="pilot")).encode()
                for _ in range(3):
                    with urllib.request.urlopen(urllib.request.Request(base+"/editorial-workspace-queue",data=body,headers={"Authorization":auth,"Content-Type":"application/x-www-form-urlencoded"}),timeout=10) as r:r.read()
                view=json.loads(get("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]
                self.assertIn(KEY,{x["case_key"] for x in view["cases"]})
                self.assertIn("Проверить актуальный список возможных наград",get("/editorial-workspace-v1?section=investigations"))
        finally:server.shutdown();server.server_close();t.join()

if __name__=="__main__":unittest.main()
