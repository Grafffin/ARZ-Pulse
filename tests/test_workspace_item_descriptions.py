"""G03 exact versioned description comparison, fixture through actual local paths."""
import base64,copy,json,os,runpy,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.brief.dependencies import digest
from cases.brief.observed_drafts import observed_dependency_map,build_observed_draft
from cases.brief.observed_public_references import read_case_public_references
from cases.research.observed_basis import verify_basis
from cases.research.observed_pilot import pilot_cycle
from cases.research.observed_queue import ObservedQueue
from editorial_ui.official_notice import parse_notice,notice_key,read_official_notices
from editorial_ui.notice_item_descriptions import parse_description,parse_measurement

F=runpy.run_path("tests/test_workspace_item_change.py")
PEER=F["PEER"];KEY=F["KEY"];BODY=F["BODY"];MSG=F["MSG"]
ANCHOR=BODY+"\nID предмета: 321\nОписания: https://t.me/arizona_rpcom/8 → https://t.me/arizona_rpcom/9"
D8="На сервере Drake описание предмета «Fixture Ring».\nID предмета: 321\nВерсия: 1.0\nБонус опыта: 0%\nАктивация: при использовании\nОграничение: игрокам от 15 уровня"
D9=D8.replace("1.0","1.1").replace("0%","15%")

class ItemDescriptions(unittest.TestCase):
    def setUp(self):
        self.p=F["F"]["NoticePilot"]();self.p.setUp();self.m=self.p.m;self.now=self.p.now
    def tearDown(self):self.p.tearDown()
    def setup_pair(self,before=D8,after=D9,anchor=ANCHOR):
        with self.m.db() as c:
            if before is not None:MSG(c,PEER,8,self.now-300,before)
            if after is not None:MSG(c,PEER,9,self.now-200,after)
            MSG(c,PEER,10,self.now-100,anchor)
    def read(self):return self.p.read(KEY,self.now)
    def update(self,mid,body,rev=None,edit=None):
        with self.m.db() as c:
            c.execute("UPDATE messages SET text=? WHERE chat=? AND id=?",(body,PEER,mid))
            if rev is not None:c.execute("UPDATE message_lifecycle SET revision=?,edit_ts=? WHERE chat=? AND id=?",(rev,edit,PEER,mid))
    def assert_state(self,state):
        b=self.read();self.assertIsNotNone(b);self.assertEqual(verify_basis(b),b)
        self.assertEqual(b["card"]["notice_item_description_review"]["state"],state)
        self.assertFalse(b["card"]["publication_ready"]);self.assertFalse(b["card"]["independent_confirmation"])
        return b
    def test_strict_description_grammar_and_pointer_fields(self):
        self.assertEqual(parse_description(D8,{"Drake"})["property"],{"kind":"xp_bonus","value":0})
        self.assertEqual(parse_description(D9,{"Drake"})["version"],"1.1")
        self.assertEqual(parse_measurement("Вместимость: 2 ед."),{"kind":"capacity","value":2})
        for b in (D8.replace("Drake","Unknown"),D8.replace("ID предмета: 321","ID предмета: 9999999999"),
                  D8.replace("Бонус опыта: 0%","Бонус опыта: 0 с"),D8.replace("0%","1001%"),
                  D8+"\nКомментарий",D8.replace("Версия: 1.0","Версия: 1.0 или 1.1"),
                  D8.replace("Fixture Ring","Fixture_Name[321]"),"Слух: "+D8):
            with self.subTest(b=b):self.assertIsNone(parse_description(b,{"Drake"}))
        for bad in (ANCHOR.replace("/8 →","/9 →"),ANCHOR.replace("/9","/7"),
                    ANCHOR.replace("/9","/9999999999"),ANCHOR.replace("t.me/arizona_rpcom/9","t.me/other/9"),
                    ANCHOR.replace("ID предмета: 321","ID предмета: 0")):
            self.assertIsNone(parse_notice(bad,{"Drake"}))
    def test_pair_agreement_three_exact_sources_no_independence(self):
        self.setup_pair();b=self.assert_state("paired_statements_agree");c=b["card"]
        self.assertEqual(len(c["facts"]),9);self.assertEqual(len(b["dependencies"]["source_tokens"]),3)
        self.assertEqual([x["source_url"] for x in c["timeline"]],[f"https://t.me/arizona_rpcom/{mid}" for mid in (8,9,10)])
        review=c["notice_item_description_review"];self.assertFalse(review["implementation_verified"])
        self.assertNotIn("item_comparable_versioned_observations_missing",c["missing"])
        self.assertIn("item_independent_implementation_missing",c["missing"])
        self.assertIn("item_practical_result_unverified",c["missing"])
        d=build_observed_draft(c,b["dependencies"]);self.assertEqual(d["state"],"research_summary")
        pairs=[x for x in d["sentences"] if x["group"].startswith("notice_item_description_")]
        self.assertEqual(len(pairs),2);self.assertTrue(all(x["modality"]=="item_description_statement_not_implementation" for x in pairs))
        self.assertEqual({x["source_url"] for x in pairs},{"https://t.me/arizona_rpcom/8","https://t.me/arizona_rpcom/9"})
        tasks=b["plan"]["tasks"];self.assertEqual(tasks[0]["reason"],"item_versioned_descriptions_same_source_not_independent")
        self.assertEqual(len(tasks[0]["source_urls"]),3);self.assertFalse(any(x["external_execution_allowed"] for x in tasks))
        self.assertIsNone(self.p.read(notice_key(PEER,8),self.now));self.assertIsNone(self.p.read(notice_key(PEER,9),self.now))
        ref=self.p.snapshot(read_case_public_references,c,b["dependencies"],self.now);self.assertFalse(ref["independent_confirmation"])
    def test_value_disagreement_blocks_and_retains_all_sources(self):
        self.setup_pair(after=D9.replace("15%","10%"))
        b=self.assert_state("description_values_disagree");c=b["card"]
        self.assertEqual(c["state"],"conflict_review");self.assertEqual(len(c["conflicts"]),1)
        self.assertEqual(c["conflicts"][0]["kind"],"item_description_comparison_disagrees")
        self.assertEqual(len(c["conflicts"][0]["refs"]),3)
        self.assertEqual({x["rule"] for x in b["readiness"]["rules"]},{"G03","F10"})
        f10=next(x for x in b["readiness"]["rules"] if x["rule"]=="F10");self.assertEqual(f10["state"],"conflict_review");self.assertEqual(f10["evidence_refs"],c["conflicts"][0]["refs"]);self.assertFalse(f10["publication_ready"])
        self.assertEqual(build_observed_draft(c,b["dependencies"])["sentences"],[])
        task=b["plan"]["tasks"][0];self.assertEqual(task["operation"],"review_item_description_conflict")
        self.assertEqual(len(task["source_urls"]),3);self.assertFalse(task["external_execution_allowed"])
        q=ObservedQueue(self.p.path)
        for _ in range(3):pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        self.assertEqual({x["operation"]:x["state"] for x in q.generation_rows(KEY,1)},
            {"revalidate_case_projection":"done","review_item_description_conflict":"blocked"})
    def test_same_name_different_id_scope_version_property_conditions_not_paired(self):
        self.setup_pair()
        variants=((D9.replace("321","322"),"description_scope_mismatch"),
                  (D9.replace("Fixture Ring","Fixture Ring Plus"),"description_scope_mismatch"),
                  (D9.replace("Drake","Mesa"),"description_scope_mismatch"),
                  (D9.replace("1.1","1.2"),"description_version_mismatch"),
                  (D9.replace("Бонус опыта","Шанс срабатывания"),"description_property_mismatch"),
                  (D9.replace("при использовании","при экипировке"),"description_conditions_mismatch"),
                  (D9.replace("15 уровня","16 уровня"),"description_conditions_mismatch"),
                  (D9.rsplit("\n",1)[0],"description_conditions_mismatch"))
        for text,state in variants:
            with self.subTest(state=state):
                self.update(9,text);b=self.assert_state(state);c=b["card"]
                self.assertEqual(c["notice_item_description_review"]["observations"],[])
                self.assertEqual(len(b["dependencies"]["source_tokens"]),1)
                self.assertIn("item_comparable_versioned_observations_missing",c["missing"])
    def test_explicit_links_only_no_label_search_or_cross_peer(self):
        self.setup_pair(after=None)
        with self.m.db() as c:
            F["F"]["F"]["F"]["source"](self.m,c,"other_fixture_blog",PEER-1,self.now)
            MSG(c,PEER-1,9,self.now-200,D9)
            MSG(c,PEER,7,self.now-200,D9)
        b=self.assert_state("description_not_retained")
        self.assertEqual(len(b["dependencies"]["source_tokens"]),1)
        self.update(10,ANCHOR.replace("/9","/7"))
        self.assertIsNone(self.read()) # reversed pointers fail closed
    def test_late_edit_and_withdrawal_invalidate_projection(self):
        self.setup_pair();base=self.assert_state("paired_statements_agree")
        q=ObservedQueue(self.p.path)
        for _ in range(3):pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        excluded={(notice_key(PEER,i),self.p.read(notice_key(PEER,i),self.now)["projection"]) for i in (1,2)}
        lead=next(x for x in self.p.discovery(excluded,self.now,6) if x["case_key"]==KEY)
        self.update(9,D9.replace("15%","20%"),2,self.now-10)
        b=self.assert_state("description_chronology_unestablished");self.assertNotEqual(base["projection"],b["projection"])
        self.assertIsNone(self.p.admission(lead,self.now))
        pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        self.assertEqual(q.current(KEY)["generation"],2)
        self.assertTrue(all(x["state"]=="superseded" for x in q.generation_rows(KEY,1)))
        # A recorded later edit to the anchor allows comparison of current
        # descriptions, but not a claim about the prior anchor wording.
        self.update(10,ANCHOR.replace("15%","20%"),2,self.now)
        self.assert_state("paired_statements_agree")
        with self.m.db() as c:c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=9",(PEER,))
        self.assert_state("description_unavailable_or_stale")
    def test_invalid_prior_time_and_partial_links(self):
        self.setup_pair(anchor=ANCHOR.replace("\nID предмета: 321",""))
        self.assert_state("missing_exact_id_or_links")
        self.update(10,ANCHOR.replace("\nАктивация: при использовании",""))
        self.assert_state("missing_comparison_conditions")
        self.update(10,ANCHOR)
        with self.m.db() as c:c.execute("UPDATE messages SET ts=? WHERE chat=? AND id=8",(self.now-150,PEER))
        self.assert_state("description_chronology_unestablished")
        with self.m.db() as c:c.execute("UPDATE messages SET ts=? WHERE chat=? AND id=8",(self.now-3*86400,PEER))
        self.assert_state("description_unavailable_or_stale")
    def test_equal_edit_clock_and_bounded_exact_reads(self):
        self.setup_pair()
        from cases.brief.official_notice import read_notice_card
        with self.m.workspace_read_db() as c:
            self.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
            traces=[];c.set_trace_callback(traces.append)
            card=read_notice_card(self.m,c,KEY,1,self.now)
            c.set_trace_callback(None)
            self.assertEqual(card["notice_item_description_review"]["state"],"paired_statements_agree")
            targets=[x for x in traces if "LEFT JOIN message_lifecycle" in x and "WHERE m.chat=" in x and "AND m.id=" in x]
            self.assertEqual(len(targets),2)
        self.update(9,D9,2,self.now-100)
        self.assert_state("description_chronology_unestablished")
    def test_tampered_pair_metadata_values_or_gates_rejected(self):
        self.setup_pair();base=self.assert_state("paired_statements_agree")
        for mutation in (
            lambda c:c["notice_item_description_review"]["observations"][0].update(item_id=322),
            lambda c:c["notice_item_description_review"]["observations"][0].update(url="https://t.me/arizona_rpcom/7"),
            lambda c:c["notice_item_description_review"]["observations"][0].update(source_token="0"*64),
            lambda c:c["notice_item_description_review"]["observations"][0]["property"].update(value=9),
            lambda c:c["notice_item_description_review"]["observations"][0].update(revision=2),
            lambda c:c["notice_item_description_review"]["observations"][0].update(revision=2,edit_date=self.now-250),
            lambda c:c["notice_item_description_review"].update(independent_confirmation=True),
            lambda c:c["missing"].remove("item_independent_implementation_missing"),
            lambda c:c["notice_item_description_review"].update(state="description_values_disagree"),
            lambda c:c["notice_item_description_review"]["observations"].reverse()):
            c=copy.deepcopy(base["card"]);mutation(c);c["digest"]=digest({k:v for k,v in c.items() if k!="digest"})
            with self.assertRaises(ValueError):observed_dependency_map(c)
    def test_combined_correction_and_pair_conflict_two_review_tasks(self):
        self.setup_pair(after=D9.replace("15%","10%"))
        with self.m.db() as c:MSG(c,PEER,11,self.now-1,F["HEADER"]+ANCHOR.replace("15%","20%"))
        b=self.assert_state("description_values_disagree")
        self.assertEqual({x["operation"] for x in b["plan"]["tasks"]},{"review_notice_correction","review_item_description_conflict"})
        self.assertEqual(len(b["dependencies"]["source_tokens"]),4)
        self.assertEqual(build_observed_draft(b["card"],b["dependencies"])["state"],"blocked")
    def test_actual_http_pair_evidence_and_queue(self):
        self.setup_pair(after=D9.replace("15%","10%"));m=self.m
        server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
        def get(path):
            with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
        direct="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=KEY,revision=1,entry="radar"))
        try:
            with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
                data=json.loads(get(direct+"&format=json"));self.assertEqual(data["draft"]["state"],"blocked")
                html=get(direct);self.assertIn("Сравнение двух описаний",html);self.assertIn("расходятся с заявленными числами",html);self.assertIn("Что заявлено",html);self.assertIn("Что сообщено в сопоставимых текстах",html);self.assertIn("Открытый вопрос",html)
                self.assertIn("https://t.me/arizona_rpcom/8",html);self.assertIn("https://t.me/arizona_rpcom/9",html)
                self.assertIn("Сопоставить заявленное изменение",html)
                self.assertIn("Описание до",get("/editorial-workspace-v1?section=radar"))
                self.assertIn("Изменение свойства предмета",get("/editorial-workspace-v1?section=selection"))
                body=urllib.parse.urlencode(dict(csrf=m.CSRF,action="pilot")).encode()
                for _ in range(3):
                    with urllib.request.urlopen(urllib.request.Request(base+"/editorial-workspace-queue",data=body,headers={"Authorization":auth,"Content-Type":"application/x-www-form-urlencoded"}),timeout=10) as r:r.read()
                view=json.loads(get("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]
                self.assertIn(KEY,{x["case_key"] for x in view["cases"]})
                self.assertIn("Сопоставить заявленное изменение",get("/editorial-workspace-v1?section=investigations"))
        finally:server.shutdown();server.server_close();t.join()

if __name__=="__main__":unittest.main()
