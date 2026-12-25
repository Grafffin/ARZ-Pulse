"""Actual local case, draft, queue and HTTP tests for exact notice corrections."""
import base64,copy,json,os,runpy,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.brief.dependencies import digest
from cases.brief.observed_drafts import build_observed_draft,observed_dependency_map
from cases.research.observed_basis import verify_basis
from cases.research.observed_queue import ObservedQueue
from cases.research.observed_pilot import pilot_cycle
from cases.brief.observed_public_references import read_case_public_references
from cases.research.reference_scan_result import make_reference_scan_result,same_case_projection
from editorial_ui.official_notice import notice_key
from editorial_ui.official_notice_corrections import NoticeCorrectionIndex
from cases.brief.official_notice import read_notice_card

F=runpy.run_path("tests/test_workspace_official_notice_pilot.py")
PEER=F["PEER"];PROMO=F["PROMO"];CAR=F["CAR"];MSG=F["F"]["F"]["message"]
KEY=notice_key(PEER,10)
OLD=PROMO+"\nДедлайн: 2026-12-26 20:00 UTC+04:00"
NEW=PROMO+"\nДедлайн: 2026-12-27 20:00 UTC+04:00"
HEADER="Исправление к сообщению: https://t.me/arizona_rpcom/10\n"

class CorrectionReview(unittest.TestCase):
    def setUp(self):
        self.p=F["NoticePilot"]();self.p.setUp()
        self.m=self.p.m;self.now=self.p.now
        with self.m.db() as c:MSG(c,PEER,10,self.now-100,OLD)
    def tearDown(self):self.p.tearDown()
    def read(self,key=KEY):return self.p.read(key,self.now)
    def add(self,mid=11,text=HEADER+NEW):
        with self.m.db() as c:MSG(c,PEER,mid,self.now,text)
    def test_exact_comparison_blocks_draft_and_binds_work(self):
        a=self.read();self.assertEqual(build_observed_draft(a["card"],a["dependencies"])["state"],"research_summary")
        self.add();b=self.read();c=b["card"];self.assertEqual(verify_basis(b),b)
        self.assertEqual(a["revision"],b["revision"]);self.assertNotEqual(a["projection"],b["projection"])
        self.assertEqual(c["state"],"conflict_review");self.assertEqual(len(c["timeline"]),2)
        self.assertEqual(c["notice_correction_review"]["state"],"review_required")
        self.assertEqual(c["conflicts"][0]["kind"],"notice_explicit_correction_review")
        self.assertEqual(c["conflicts"][0]["field"],"deadline")
        r=c["notice_correction_review"]["rows"][0]
        self.assertEqual(r["old_revision"],1);self.assertEqual(r["current_revision"],1)
        self.assertEqual(r["old_source_token"],a["card"]["notice_source"]["source_token"])
        self.assertEqual(len(b["dependencies"]["source_tokens"]),2)
        self.assertFalse(c["authority_verified"]);self.assertFalse(c["publication_ready"])
        old=next(x for x in c["facts"] if x["section"]=="notice_deadline")
        new=next(x for x in c["facts"] if x["section"]=="notice_correction_deadline")
        self.assertIn("2026-12-26T16:00:00+00:00",old["attributed_text"])
        self.assertIn("2026-12-27T16:00:00+00:00",new["attributed_text"])
        self.assertEqual(set(c["conflicts"][0]["refs"]),{old["ref"],new["ref"]})
        draft=build_observed_draft(c,b["dependencies"]);self.assertEqual(draft["state"],"blocked");self.assertEqual(draft["sentences"],[])
        rules={x["rule"] for x in b["readiness"]["rules"]};self.assertTrue({"K08","F09","I01"}<=rules)
        task=b["plan"]["tasks"][0];self.assertEqual(task["operation"],"review_notice_correction")
        self.assertEqual(set(task["source_urls"]),{old["source_url"],new["source_url"]});self.assertFalse(task["external_execution_allowed"])
        self.assertFalse(b["plan"]["publication_ready"]);self.assertIsNone(self.read(notice_key(PEER,11)))
    def test_conflicting_multiple_corrections_no_latest_winner(self):
        self.add(11);self.add(12,HEADER+NEW.replace("12-27","12-28"));self.add(13)
        b=self.read();self.assertEqual(len(b["card"]["notice_correction_review"]["rows"]),3)
        self.assertEqual(b["card"]["conflicts"][0]["kind"],"notice_corrections_disagree")
        self.assertEqual(len(b["dependencies"]["source_tokens"]),4);self.assertEqual(build_observed_draft(b["card"],b["dependencies"])["sentences"],[])
        self.assertFalse(any(f["status"]!="source_statement_only" for f in b["card"]["facts"]))
    def test_wrong_subject_offset_only_and_bad_order_do_not_create_change(self):
        a=self.read()
        self.add(11,HEADER+NEW.replace("Drake","Mesa"));self.add(12,HEADER+OLD.replace("20:00 UTC+04:00","16:00 UTC+00:00"))
        with self.m.db() as c:MSG(c,PEER,9,self.now,HEADER+NEW)
        self.assertEqual(self.read()["projection"],a["projection"])
    def test_unknown_prior_version_and_unsupported_wording_hold(self):
        self.add()
        with self.m.db() as c:c.execute("UPDATE message_lifecycle SET revision=2,edit_ts=? WHERE chat=? AND id=10",(self.now-1,PEER))
        b=self.read();self.assertEqual(b["card"]["notice_correction_review"]["unresolved"][0]["reason"],"target_edited_after_correction")
        self.assertEqual(b["card"]["conflicts"][0]["kind"],"notice_correction_unresolved")
        self.assertEqual(build_observed_draft(b["card"],b["dependencies"])["state"],"blocked")
        self.assertFalse(any(x["section"]=="notice_correction_deadline" for x in b["card"]["facts"]))
        with self.m.db() as c:c.execute("UPDATE messages SET text=? WHERE chat=? AND id=11",(HEADER+"Условия уточняются.",PEER))
        b=self.read();self.assertEqual(b["card"]["notice_correction_review"]["unresolved"][0]["reason"],"current_wording_unsupported")
    def test_queue_generation_changes_on_correction_edit_and_withdrawal(self):
        q=ObservedQueue(self.p.path)
        a=self.read();self.assertEqual(q.sync(a,self.now,0)["generation"],1)
        self.add();pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        self.assertEqual(q.current(KEY)["generation"],2)
        self.assertTrue(all(x["state"]=="superseded" for x in q.generation_rows(KEY,1)))
        self.assertEqual(next(x for x in q.generation_rows(KEY,2) if x["operation"]=="review_notice_correction")["state"],"blocked")
        with self.m.db() as c:
            c.execute("UPDATE messages SET text=? WHERE chat=? AND id=11",(HEADER+NEW.replace("12-27","12-28"),PEER))
            c.execute("UPDATE message_lifecycle SET revision=2,edit_ts=? WHERE chat=? AND id=11",(self.now-1,PEER))
        pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        self.assertEqual(q.current(KEY)["generation"],3)
        self.assertEqual(self.read()["card"]["notice_correction_review"]["rows"][0]["current_revision"],2)
        with self.m.db() as c:c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=11",(PEER,))
        pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        self.assertEqual(q.current(KEY)["generation"],4)
        b=self.read();self.assertEqual(b["card"]["notice_correction_review"]["rows"],[])
        self.assertFalse(b["card"]["publication_ready"])
        self.assertTrue(all(x["state"]=="superseded" for x in q.generation_rows(KEY,3)))
    def test_cap_alert_fairness_and_bounded_coverage(self):
        with self.m.db() as c:
            MSG(c,PEER,20,self.now-200,OLD)
            for i in range(30,46):MSG(c,PEER,i,self.now,HEADER+NEW)
            MSG(c,PEER,29,self.now,HEADER.replace("/10","/20")+NEW)
        def lookup(app,c,now):
            ix=NoticeCorrectionIndex(app,c,now)
            a=read_notice_card(app,c,KEY,None,now,correction_index=ix)
            b=read_notice_card(app,c,notice_key(PEER,20),None,now,correction_index=ix)
            return a,b,ix.lookups
        a,b,count=self.p.snapshot(lookup,self.now);self.assertEqual(count,12)
        self.assertEqual(len(b["notice_correction_review"]["rows"]),1)
        self.assertEqual(a["notice_correction_review"]["unresolved"][0]["reason"],"correction_lookup_limited")
        self.assertTrue(a["conflicts"])
        with self.m.db() as c:
            for i in range(100,301):MSG(c,PEER,i,self.now,CAR)
        b=self.read();self.assertEqual(b["card"]["notice_correction_review"]["state"],"bounded_coverage")
        self.assertFalse(b["card"]["conflicts"]);self.assertEqual(build_observed_draft(b["card"],b["dependencies"])["state"],"blocked")
        self.assertEqual(b["plan"]["tasks"][0]["reason"],"notice_correction_coverage_limited")
    def test_tampering_and_cross_snapshot_index_rejected(self):
        self.add();a=self.read()
        for change in (lambda c:c["notice_correction_review"]["rows"][0].update(old_revision=99),
                       lambda c:c["notice_correction_review"]["rows"][0].update(current_url="https://t.me/arizona_rpcom/999"),
                       lambda c:c["notice_correction_review"]["rows"][0]["changed_fields"][0].update(current_value={"utc":1,"offset_minutes":0}),
                       lambda c:c.update(conflicts=[])):
            card=copy.deepcopy(a["card"]);change(card);card["digest"]=digest({k:v for k,v in card.items() if k!="digest"})
            with self.assertRaises(ValueError):observed_dependency_map(card)
        with self.m.workspace_read_db() as a,self.m.workspace_read_db() as b:
            for c in (a,b):c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
            ix=NoticeCorrectionIndex(self.m,a,self.now)
            with self.assertRaises(ValueError):read_notice_card(self.m,b,KEY,None,self.now,correction_index=ix)
    def test_case_reference_not_self_citation_or_correction_new_target(self):
        self.add()
        with self.m.db() as c:
            peer=PEER-1;F["F"]["F"]["source"](self.m,c,"fixture_blog",peer,self.now)
            MSG(c,peer,5,self.now,"https://t.me/arizona_rpcom/10")
            MSG(c,peer,6,self.now,"https://t.me/arizona_rpcom/11")
        b=self.read();r=self.p.snapshot(read_case_public_references,b["card"],b["dependencies"],self.now)
        self.assertEqual(r["matching_messages"],1)
        self.assertEqual(r["rows"][0]["url"],"https://t.me/fixture_blog/5")
        s=make_reference_scan_result(r,b,self.now);self.assertTrue(same_case_projection(s,b))
    def test_24h_correction_trigger_reopens_old_notice_outside_radar(self):
        with self.m.db() as c:
            c.execute("UPDATE messages SET ts=? WHERE chat=? AND id=10",(self.now-36*3600,PEER))
            MSG(c,PEER,11,self.now-2*3600,HEADER+NEW)
        leads=self.p.discovery(set(),self.now,6)
        lead=next(x for x in leads if x["case_key"]==KEY)
        self.assertEqual(lead["trigger"]["kind"],"official_notice_correction")
        self.assertEqual(lead["trigger"]["source_url"],"https://t.me/arizona_rpcom/11")
        self.assertTrue(self.p.admission(lead,self.now))
        from editorial_ui.read import read_workspace
        selection=self.p.snapshot(read_workspace,{"section":"selection"},self.now)["selection"]["official_notice_shelf"]
        row=next(x for x in selection["rows"] if x["case_key"]==KEY)
        self.assertIn("explicit_recent_correction",row["reasons"])
        self.assertEqual(row["correction_review_state"],"review_required")
        bad=copy.deepcopy(lead);bad["trigger"]["source_url"]="https://t.me/arizona_rpcom/999"
        with self.assertRaises(ValueError):self.p.admission(bad,self.now)
        later=self.now+23*3600
        with self.m.db() as c:
            c.execute("UPDATE official_tg_identity SET observed=?",(later,))
            c.execute("UPDATE sources SET success=? WHERE name='arizona_rpcom'",(later,))
        with patch.object(self.m.time,"time",return_value=later):
            self.assertIsNotNone(self.p.read(KEY,later))
            self.assertIsNone(self.p.admission(lead,later))
    def test_active_case_priority_without_wait_for_rotation(self):
        q=ObservedQueue(self.p.path)
        other=self.read(notice_key(PEER,1));q.sync(other,self.now,0)
        q.sync(self.read(),self.now,0)
        self.add()
        old=q.current(KEY);self.assertEqual(old["generation"],1)
        result=pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,refresh_limit=1,read_admission=self.p.admission)
        self.assertGreaterEqual(result["admitted"],1);self.assertEqual(q.current(KEY)["generation"],2)
        self.assertEqual(q.admitted(KEY,2)["kind"],"official_notice_correction")
        self.assertTrue(all(j["state"]=="superseded" for j in q.generation_rows(KEY,1)))
        new=q.current(KEY)
        result=pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,refresh_limit=1,read_admission=self.p.admission)
        self.assertEqual(q.current(KEY)["generation"],new["generation"])
    def test_revalidate_both_sources_and_no_admission_without_exact_gate(self):
        self.add()
        lead=next(x for x in self.p.discovery(set(),self.now,6) if x["case_key"]==KEY)
        self.assertEqual(lead["trigger"]["kind"],"official_notice_correction")
        q=ObservedQueue(self.p.path)
        result=pilot_cycle(q,lambda excluded,now,limit:[lead],self.p.read,lambda:self.now)
        self.assertEqual(result["admission_states"]["source_changed_before_admission"],1)
        with self.m.db() as c:
            c.execute("UPDATE message_lifecycle SET revision=2,edit_ts=? WHERE chat=? AND id=11",(self.now-1,PEER))
        self.assertIsNone(self.p.admission(lead,self.now))
        current=next(x for x in self.p.discovery(set(),self.now,6) if x["case_key"]==KEY)
        self.assertEqual(current["trigger"]["source_revision"],2)
        with self.m.db() as c:c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=10",(PEER,))
        self.assertIsNone(self.p.admission(current,self.now))
    def test_shared_scan_view_analytics_and_fail_closed_on_scan_error(self):
        import sqlite3
        from editorial_ui.investigations import read_view
        from quality.observed_analytics import read_observed_analytics
        self.add()
        q=ObservedQueue(self.p.path)
        for key in (notice_key(PEER,1),notice_key(PEER,2),KEY):q.sync(self.read(key),self.now,0)
        calls=[]
        original=NoticeCorrectionIndex._build
        def count(ix):
            calls.append(ix)
            return original(ix)
        with patch.object(NoticeCorrectionIndex,"_build",count):
            v=self.p.snapshot(read_view,self.p.path,self.now,True)
            self.assertEqual(len(v["cases"]),3);self.assertEqual(len(calls),1)
            calls.clear()
            a=self.p.snapshot(read_observed_analytics,self.now,self.p.path,True)
            self.assertEqual(len(calls),1)
        def fail(app,c,now):
            ix=NoticeCorrectionIndex(app,c,now)
            with patch.object(ix,"_build",side_effect=sqlite3.OperationalError("fixture")):
                with self.assertRaises(sqlite3.OperationalError):read_notice_card(app,c,KEY,None,now,correction_index=ix)
            with self.assertRaisesRegex(ValueError,"snapshot_failed"):read_notice_card(app,c,KEY,None,now,correction_index=ix)
        self.p.snapshot(fail,self.now)
    def test_retained_correction_persists_beyond_preview_window(self):
        with self.m.db() as c:
            c.execute("UPDATE messages SET ts=? WHERE chat=? AND id=10",(self.now-48*3600,PEER))
            MSG(c,PEER,11,self.now-36*3600,HEADER+NEW)
        b=self.read();self.assertEqual(b["card"]["notice_correction_review"]["state"],"review_required")
        self.assertEqual(build_observed_draft(b["card"],b["dependencies"])["state"],"blocked")
        self.assertNotIn(KEY,{x["case_key"] for x in self.p.discovery(set(),self.now,6)})
    def _chain(self,child=None):
        with self.m.db() as c:
            c.execute("UPDATE messages SET ts=? WHERE chat=? AND id=10",(self.now-48*3600,PEER))
            MSG(c,PEER,11,self.now-36*3600,HEADER+NEW)
            MSG(c,PEER,12,self.now-2*3600,child if child is not None else HEADER.replace("/10\n","/11\n")+NEW.replace("12-27","12-28"))
    def test_exact_second_level_chain_pointer_only_and_admission(self):
        self._chain()
        b=self.read();c=b["card"];r=c["notice_correction_review"]
        self.assertEqual(len(r["rows"]),1);self.assertEqual(len(r["unresolved"]),1)
        p=r["unresolved"][0];self.assertEqual(p["reason"],"linked_followup_review")
        self.assertEqual(p["via"]["url"],"https://t.me/arizona_rpcom/11");self.assertEqual(p["current_url"],"https://t.me/arizona_rpcom/12")
        self.assertEqual(p["via"]["source_token"],r["rows"][0]["current_source_token"])
        self.assertEqual(len(c["timeline"]),3);self.assertEqual(len(b["dependencies"]["source_tokens"]),3)
        values=[x["attributed_text"] for x in c["facts"]]
        self.assertFalse(any("2026-12-28" in x for x in values)) # chain pointer, not a new factual value
        self.assertEqual(build_observed_draft(c,b["dependencies"])["sentences"],[])
        self.assertEqual(len(b["plan"]["tasks"][0]["source_urls"]),3);self.assertEqual(verify_basis(b),b)
        self.assertIsNone(self.read(notice_key(PEER,11)));self.assertIsNone(self.read(notice_key(PEER,12)))
        leads=self.p.discovery(set(),self.now,6);lead=next(x for x in leads if x["case_key"]==KEY)
        self.assertEqual(lead["trigger"]["kind"],"official_notice_linked_followup")
        self.assertEqual(lead["trigger"]["source_url"],"https://t.me/arizona_rpcom/12");self.assertTrue(self.p.admission(lead,self.now))
        from editorial_ui.read import read_workspace
        shelf=self.p.snapshot(read_workspace,{"section":"selection"},self.now)["selection"]["official_notice_shelf"]
        self.assertIn("linked_recent_followup",next(x for x in shelf["rows"] if x["case_key"]==KEY)["reasons"])
        q=ObservedQueue(self.p.path)
        result=pilot_cycle(q,self.p.discovery,self.p.read,lambda:self.now,read_admission=self.p.admission)
        self.assertEqual(q.admitted(KEY,1)["kind"],"official_notice_linked_followup")
    def test_chain_wrong_scope_same_utc_or_deeper_not_attached(self):
        self._chain(HEADER.replace("/10\n","/11\n")+NEW.replace("Drake","Mesa"))
        base=self.read();self.assertEqual(base["card"]["notice_correction_review"]["unresolved"],[])
        with self.m.db() as c:
            c.execute("UPDATE messages SET text=? WHERE chat=? AND id=12",(HEADER.replace("/10\n","/11\n")+NEW.replace("20:00 UTC+04:00","16:00 UTC+00:00"),PEER))
        same=self.read();self.assertEqual(same["projection"],base["projection"])
        with self.m.db() as c:
            c.execute("UPDATE messages SET text=? WHERE chat=? AND id=12",(HEADER.replace("/10\n","/11\n")+NEW.replace("12-27","12-28"),PEER))
            MSG(c,PEER,13,self.now,HEADER.replace("/10\n","/12\n")+NEW.replace("12-27","12-29"))
        b=self.read();self.assertEqual(len(b["card"]["notice_correction_review"]["unresolved"]),1)
        self.assertNotIn("https://t.me/arizona_rpcom/13",{x["source_url"] for x in b["card"]["timeline"]})
    def test_chain_bridge_edit_and_withdrawal_fail_closed(self):
        self._chain();lead=next(x for x in self.p.discovery(set(),self.now,6) if x["case_key"]==KEY)
        with self.m.db() as c:
            c.execute("UPDATE message_lifecycle SET revision=2,edit_ts=? WHERE chat=? AND id=11",(self.now-10,PEER))
        b=self.read();p=b["card"]["notice_correction_review"]["unresolved"][0]
        self.assertEqual(p["reason"],"linked_followup_prior_version_unknown")
        self.assertIsNone(self.p.admission(lead,self.now))
        with self.m.db() as c:c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=11",(PEER,))
        b=self.read();self.assertEqual(b["card"]["notice_correction_review"]["rows"],[])
        self.assertEqual(b["card"]["notice_correction_review"]["unresolved"],[])
        self.assertFalse(b["card"]["publication_ready"]);self.assertNotIn(KEY,{x["case_key"] for x in self.p.discovery(set(),self.now,6)})
    def test_chain_bridge_tampering_rejected_and_http_visible(self):
        self._chain();b=self.read()
        for change in (lambda c:c["notice_correction_review"]["unresolved"][0]["via"].update(revision=99),
                       lambda c:c["notice_correction_review"]["unresolved"][0]["via"].update(url="https://t.me/arizona_rpcom/999"),
                       lambda c:c["notice_correction_review"]["unresolved"][0]["via"].update(source_token="0"*64)):
            card=copy.deepcopy(b["card"]);change(card);card["digest"]=digest({k:v for k,v in card.items() if k!="digest"})
            with self.assertRaises(ValueError):observed_dependency_map(card)
        from editorial_ui.workspace import notice_correction_html
        h=notice_correction_html(b["card"]);self.assertIn("Уточнение к уже связанному уточнению",h)
        self.assertIn("https://t.me/arizona_rpcom/11",h);self.assertIn("https://t.me/arizona_rpcom/12",h)
        self.assertIn("Промежуточный пост",h)
    def test_http_radar_shelf_case_and_queue(self):
        self.add();m=self.m
        server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
        def get(path):
            with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
        direct="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=KEY,revision=1,entry="radar"))
        try:
            with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
                data=json.loads(get(direct+"&format=json"));self.assertEqual(data["draft"]["state"],"blocked")
                html=get(direct);self.assertIn("Уточнения к этому анонсу",html);self.assertIn("Сопоставить прежний анонс и явные уточнения",html)
                self.assertIn("Прежний пост",get("/editorial-workspace-v1?section=radar"))
                self.assertIn("Есть явное уточнение",get("/editorial-workspace-v1?section=selection"))
                body=urllib.parse.urlencode(dict(csrf=m.CSRF,action="pilot")).encode()
                with urllib.request.urlopen(urllib.request.Request(base+"/editorial-workspace-queue",data=body,headers={"Authorization":auth,"Content-Type":"application/x-www-form-urlencoded"}),timeout=10) as r:r.read()
                report=json.loads(get("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]
                self.assertIn(KEY,{x["case_key"] for x in report["cases"]})
                self.assertIn("Сопоставить прежний анонс",get("/editorial-workspace-v1?section=investigations"))
        finally:server.shutdown();server.server_close();t.join()

if __name__=="__main__":unittest.main()
