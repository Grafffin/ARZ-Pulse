"""F06 same-version textual difference: exact local current descriptions."""
import base64,copy,json,os,runpy,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.brief.dependencies import digest
from cases.brief.observed_drafts import observed_dependency_map,build_observed_draft
from cases.research.observed_basis import verify_basis
from cases.research.observed_pilot import pilot_cycle
from cases.research.observed_queue import ObservedQueue
from editorial_ui.official_notice import notice_key,read_official_notices
from editorial_ui.radar_render import official_notice_html

F=runpy.run_path("tests/test_workspace_item_descriptions.py")
PEER=F["PEER"];MSG=F["MSG"];D8=F["D8"];D9=F["D9"].replace("1.1","1.0")
KEY=notice_key(PEER,9)

class ItemDifferences(unittest.TestCase):
    def setUp(self):
        self.p=F["F"]["F"]["NoticePilot"]();self.p.setUp();self.m=self.p.m;self.now=self.p.now
    def tearDown(self):self.p.tearDown()
    def setup_pair(self,before=D8,after=D9,age=20):
        with self.m.db() as c:
            MSG(c,PEER,8,self.now-age-100,before)
            MSG(c,PEER,9,self.now-age,after)
    def read(self,key=KEY):return self.p.read(key,self.now)
    def preview(self):return self.p.snapshot(read_official_notices,self.now)
    def update(self,mid,body):
        with self.m.db() as c:c.execute("UPDATE messages SET text=? WHERE chat=? AND id=?",(body,PEER,mid))
    def test_exact_same_version_difference_direction_and_modality(self):
        self.setup_pair();b=self.read();self.assertEqual(verify_basis(b),b);c=b["card"]
        self.assertEqual(c["notice_rule"],"F06");self.assertEqual(len(c["facts"]),2)
        r=c["notice_item_difference_review"];self.assertFalse(r["unannounced_status_verified"]);self.assertFalse(r["implementation_verified"])
        self.assertEqual([x["property"]["value"] for x in r["observations"]],[0,15])
        self.assertEqual({x["version"] for x in r["observations"]},{"1.0"})
        self.assertEqual(len(b["dependencies"]["source_tokens"]),2)
        self.assertEqual({x["rule"] for x in b["readiness"]["rules"]},{"F06"})
        self.assertIn("item_unannounced_status_unknown",c["missing"])
        d=build_observed_draft(c,b["dependencies"]);self.assertEqual(d["state"],"research_summary")
        self.assertEqual({x["modality"] for x in d["sentences"]},{"item_description_statement_not_implementation"})
        self.assertFalse(d["independent_confirmation"])
        self.assertTrue(all(x["state"]=="needs_proof" and len(x["source_urls"])==2 and not x["external_execution_allowed"] for x in b["plan"]["tasks"]))
        self.assertIsNone(self.read(notice_key(PEER,8)))
        p=self.preview();self.assertEqual(p["matched_rules"]["F06"],1)
        self.assertIn("Расхождение описаний в одной версии",official_notice_html(p))
    def test_exact_scope_identity_property_version_and_conditions_no_merge(self):
        self.setup_pair()
        variants=(D9.replace("321","322"),D9.replace("Drake","Mesa"),D9.replace("Fixture Ring","Fixture Ring Plus"),
                  D9.replace("1.0","1.1"),D9.replace("Бонус опыта","Шанс срабатывания"),
                  D9.replace("при использовании","при экипировке"),D9.replace("15 уровня","16 уровня"),
                  D9.rsplit("\n",1)[0],D9.replace("15%","0%"),"Слух: "+D9)
        for t in variants:
            with self.subTest(t=t):
                self.update(9,t);self.assertIsNone(self.read())
                self.assertNotIn("F06",self.preview()["matched_rules"])
    def test_copy_no_new_case_latest_distinct_transition(self):
        self.setup_pair()
        with self.m.db() as c:
            MSG(c,PEER,10,self.now-15,D9);MSG(c,PEER,11,self.now-10,D9)
        p=self.preview();self.assertEqual(p["matched_rules"]["F06"],1)
        self.assertEqual(next(x for x in p["rows"] if x["rule_id"]=="F06")["case_key"],KEY)
        self.assertIsNone(self.read(notice_key(PEER,10)));self.assertIsNone(self.read(notice_key(PEER,11)))
        with self.m.db() as c:MSG(c,PEER,12,self.now-1,D8)
        p=self.preview();self.assertEqual(p["matched_rules"]["F06"],1)
        n=notice_key(PEER,12)
        self.assertEqual(next(x for x in p["rows"] if x["rule_id"]=="F06")["case_key"],n)
        self.assertIsNotNone(self.read());self.assertIsNotNone(self.read(n)) # exact older pair remains available
    def test_ambiguous_time_and_late_edit_or_targeted_correction(self):
        self.setup_pair()
        with self.m.db() as c:
            c.execute("UPDATE messages SET ts=(SELECT ts FROM messages WHERE chat=? AND id=8) WHERE chat=? AND id=9",(PEER,PEER))
        self.assertIsNone(self.read())
        with self.m.db() as c:
            c.execute("UPDATE messages SET ts=? WHERE chat=? AND id=9",(self.now-30,PEER))
            c.execute("UPDATE message_lifecycle SET revision=2,edit_ts=? WHERE chat=? AND id=8",(self.now-20,PEER))
        self.assertIsNone(self.read())
        with self.m.db() as c:
            c.execute("UPDATE message_lifecycle SET revision=2,edit_ts=? WHERE chat=? AND id=8",(self.now-80,PEER))
        self.assertIsNotNone(self.read())
        with self.m.db() as c:MSG(c,PEER,10,self.now,"Уточнение к публикации: https://t.me/arizona_rpcom/8\nОписание уточняется.")
        self.assertIsNone(self.read())
    def test_same_message_id_other_peer_no_pair(self):
        self.setup_pair()
        with self.m.db() as c:
            c.execute("UPDATE messages SET chat=? WHERE chat=? AND id=8",(PEER-1,PEER))
            c.execute("UPDATE message_lifecycle SET chat=? WHERE chat=? AND id=8",(PEER-1,PEER))
        self.assertIsNone(self.read());self.assertNotIn("F06",self.preview()["matched_rules"])
    def test_automatic_admission_stale_source_and_withdrawal(self):
        self.setup_pair(age=0);q=ObservedQueue(self.p.path)
        excluded={(notice_key(PEER,i),self.p.read(notice_key(PEER,i),self.now)["projection"]) for i in (1,2)}
        lead=next(x for x in self.p.discovery(excluded,self.now,6) if x["case_key"]==KEY)
        self.assertTrue(self.p.admission(lead,self.now))
        for _ in range(3):pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        rows=q.generation_rows(KEY,1);self.assertEqual(len(rows),5)
        self.assertEqual(sum(r["state"]=="done" for r in rows),1);self.assertEqual(sum(r["state"]=="blocked" for r in rows),4)
        with self.m.db() as c:c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=8",(PEER,))
        self.assertIsNone(self.read());self.assertIsNone(self.p.admission(lead,self.now))
        pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        self.assertTrue(all(r["state"]=="superseded" for r in q.generation_rows(KEY,1)))
    def test_bounded_scan_old_target_outside_sample_no_comparison(self):
        self.setup_pair()
        with self.m.db() as c:
            for i in range(10,211):MSG(c,PEER,i,self.now,"Fixture filler")
        self.assertIsNone(self.read())
        p=self.preview();self.assertTrue(p["scan_limited"]);self.assertNotIn("F06",p["matched_rules"])
    def test_multiple_groups_bound_and_proof_loss(self):
        with self.m.db() as c:
            for i in range(25):
                old=D8.replace("321",str(400+i)).replace("Fixture Ring","Fixture Ring "+str(i))
                new=old.replace("0%","15%")
                MSG(c,PEER,10+i*2,self.now-100,old)
                MSG(c,PEER,11+i*2,self.now-20,new)
        p=self.preview();self.assertEqual(p["matched_rules"]["F06"],25)
        self.assertTrue(p["display_limited"]);self.assertEqual(len(p["rows"]),20)
        with self.m.workspace_read_db() as c:
            self.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
            x=read_official_notices(self.m,c,self.now,include_internal_candidates=True)
        self.assertEqual(len(x["internal_candidate_pointers"]),27) # 25 differences + car and promotion
        self.assertIsNotNone(self.read(notice_key(PEER,11)))
        with self.m.db() as c:c.execute("UPDATE catalog SET payload=json_set(payload,'$.status','excluded') WHERE id=?",("tg:arizona_rpcom",))
        self.assertIsNone(self.read(notice_key(PEER,11)));self.assertFalse(self.preview()["available"])
    def test_mutated_difference_metadata_or_flags_rejected(self):
        self.setup_pair();b=self.read()
        for change in (
          lambda c:c["notice_item_difference_review"].update(unannounced_status_verified=True),
          lambda c:c["notice_item_difference_review"]["observations"][0].update(version="1.1"),
          lambda c:c["notice_item_difference_review"]["observations"][0].update(item_id=322),
          lambda c:c["notice_item_difference_review"]["observations"][0]["property"].update(value=15),
          lambda c:c["notice_item_difference_review"]["observations"][0].update(source_token="0"*64),
          lambda c:c["notice_item_difference_review"]["observations"][0].update(revision=2,edit_date=self.now-80),
          lambda c:c["missing"].remove("item_unannounced_status_unknown")):
            c=copy.deepcopy(b["card"]);change(c);c["digest"]=digest({k:v for k,v in c.items() if k!="digest"})
            with self.assertRaises(ValueError):observed_dependency_map(c)
    def test_recent_exact_pointer_recovers_old_pair_and_revalidates_both(self):
        from editorial_ui.radar_citations import CitationLookup
        from cases.brief.observed_public_references import read_case_public_references
        self.setup_pair(age=36*3600)
        self.assertNotIn("F06",self.preview()["matched_rules"])
        source=F["F"]["F"]["F"]["F"]["source"]
        with self.m.db() as c:
            source(self.m,c,"fixture_f06_blog",PEER-1,self.now)
            MSG(c,PEER-1,31,self.now,"Сравнить https://t.me/arizona_rpcom/9")
            MSG(c,PEER-1,32,self.now,"https://t.me/arizona_rpcom/8")
        def read(app,c,now):
            q=CitationLookup(app,c,now)
            return q.extract("https://t.me/arizona_rpcom/8 https://t.me/arizona_rpcom/9")
        refs=self.p.snapshot(read,self.now);by={r["target_url"]:r for r in refs}
        self.assertEqual(by["https://t.me/arizona_rpcom/9"]["case_key"],KEY)
        self.assertEqual(by["https://t.me/arizona_rpcom/9"]["relationship"],"exact_official_notice_reference")
        self.assertEqual(by["https://t.me/arizona_rpcom/8"]["relationship"],"official_post_pointer")
        leads=self.p.discovery(set(),self.now,6);lead=next(x for x in leads if x["case_key"]==KEY)
        self.assertEqual(lead["trigger"]["kind"],"exact_reference");self.assertTrue(self.p.admission(lead,self.now))
        b=self.read();r=self.p.snapshot(read_case_public_references,b["card"],b["dependencies"],self.now)
        self.assertFalse(r["independent_confirmation"]);self.assertEqual(r["matching_messages"],1)
        with self.m.db() as c:c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=8",(PEER,))
        self.assertIsNone(self.p.admission(lead,self.now));self.assertIsNone(self.read())
    def test_one_bounded_difference_scan_per_reference_snapshot(self):
        from editorial_ui.radar_citations import CitationLookup
        from editorial_ui import notice_item_differences
        self.setup_pair(age=36*3600)
        with self.m.db() as c:
            MSG(c,PEER,10,self.now-36*3600-50,D8.replace("321","444").replace("Fixture Ring","Other Ring"))
            MSG(c,PEER,11,self.now-36*3600,D9.replace("321","444").replace("Fixture Ring","Other Ring"))
            MSG(c,PEER,12,self.now,"Unrelated fixture")
        def read(app,c,now):
            q=CitationLookup(app,c,now)
            with patch.object(notice_item_differences,"find_differences",wraps=notice_item_differences.find_differences) as scan:
                self.assertEqual(q.extract("https://t.me/arizona_rpcom/1")[0]["relationship"],"exact_official_notice_reference")
                self.assertEqual(q.extract("https://t.me/arizona_rpcom/12")[0]["relationship"],"official_post_pointer")
                self.assertEqual(scan.call_count,0)
                for _ in range(10):
                    self.assertEqual(q.extract("https://t.me/arizona_rpcom/9")[0]["case_key"],KEY)
                    self.assertEqual(q.extract("https://t.me/arizona_rpcom/11")[0]["case_key"],notice_key(PEER,11))
                self.assertEqual(scan.call_count,1)
        self.p.snapshot(read,self.now)
    def test_http_actual_radar_selection_case_investigations(self):
        self.setup_pair(age=0);m=self.m;server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
        def get(path):
            with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
        direct="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=KEY,revision=1,entry="radar"))
        try:
            with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
                data=json.loads(get(direct+"&format=json"));self.assertEqual(data["card"]["notice_rule"],"F06")
                html=get(direct);self.assertIn("Два описания в одной версии",html)
                self.assertIn("https://t.me/arizona_rpcom/8",html);self.assertIn("https://t.me/arizona_rpcom/9",html)
                self.assertIn("не установлено",html.lower());self.assertNotIn("скрытый нерф",html.lower())
                self.assertIn("Расхождение описаний в одной версии",get("/editorial-workspace-v1?section=radar"))
                self.assertIn("Расхождение описаний в одной версии",get("/editorial-workspace-v1?section=selection"))
                self.assertIn("Расхождения описаний в одной версии",get("/editorial-workspace-v1?section=analytics"))
                body=urllib.parse.urlencode(dict(csrf=m.CSRF,action="pilot")).encode()
                for _ in range(3):
                    with urllib.request.urlopen(urllib.request.Request(base+"/editorial-workspace-queue",data=body,headers={"Authorization":auth,"Content-Type":"application/x-www-form-urlencoded"}),timeout=10) as r:r.read()
                view=json.loads(get("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]
                self.assertIn(KEY,{x["case_key"] for x in view["cases"]})
                self.assertIn("Проверить связанные официальные пояснения",get("/editorial-workspace-v1?section=investigations"))
        finally:server.shutdown();server.server_close();t.join()

if __name__=="__main__":unittest.main()
