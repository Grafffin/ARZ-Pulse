"""F05 shortlist from the actual retained official listing pipeline."""
import base64,copy,datetime,hashlib,json,os,runpy,tempfile,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.brief.dependencies import digest
from cases.brief.observed import _card
from cases.brief.observed_drafts import observed_dependency_map,build_observed_draft
from cases.brief.patch_change_review import build_review,validate_review,selected_claims
from cases.research.observed_basis import read_current_basis,verify_basis
from cases.research.observed_pilot import discover_candidates,read_admission_basis,pilot_cycle
from cases.research.observed_queue import ObservedQueue,refresh_cases
from quality.observed_ranking import score_observed

F=runpy.run_path("tests/performance/bench_history.py")
KEY="official:123456"

class PatchChangeReview(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.m=F["fixture_app"](self.tmp.name);self.now=F["NOW"]
        self.path=self.m.DATA/"workspace-observed-queue-fixture.db"
        with self.m.db() as c:c.execute("UPDATE external_sources SET enabled=1 WHERE id='official.patchnotes'")
        self.save()
    def tearDown(self):self.m.c.close();self.tmp.cleanup()
    def page(self,amount=10):
        day=datetime.datetime.fromtimestamp(self.now-86400,datetime.timezone.utc).strftime("%d.%m.%Y")
        updated=datetime.datetime.fromtimestamp(self.now,datetime.timezone.utc).strftime("%b %d, %Y")
        bullets=["Добавлен новый зимний скин.","Исправлены скины из коллекции.",
                 "Добавлен снег в регионе.","Улучшены новые наборы.","Исправлены наборы подарков.",
                 f"Повышен лимит суммы на аукционе SIM-карт до {amount} млрд VC$.",
                 "Улучшена работа боевого пропуска.","Исправлена производительность клиента.",
                 "Уменьшен бонус опыта до 15%.","Добавлен новый автомобиль.",
                 "Исправлена работа Item Market."]
        return (f'<a href="/hc/arizona-rp/articles/123456-fixture"><h3>Исправления и улучшения от {day}</h3>'
                f'<div>PRIVATE_PATCH_MARKER. Список изменений, которые доступны на всех серверах с {day}.</div><p>'
                +" ".join(f"{i}. {x}" for i,x in enumerate(bullets,1))+f'</p><small>Обновлено {updated}</small></a>').encode()
    def save(self,amount=10):
        entries,evidence=self.m.external_parse_help_listing(self.page(amount),self.now)
        self.assertTrue(self.m.external_save("official.patchnotes",entries,{},self.now,help_evidence=evidence))
        self.m.editorial_reconcile(self.now)
    def snapshot(self,fn,*args):
        with self.m.workspace_read_db() as c:
            self.m.workspace_read_yt_attach(c);c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
            return fn(self.m,c,*args)
    def read(self,key=KEY,now=None):return self.snapshot(read_current_basis,key,self.now if now is None else now)
    def packet(self):
        with self.m.db() as c:return self.m.official_help_packet(c,KEY,self.now)
    def test_select_full_retained_pool_not_first_five_and_no_raw(self):
        packet=self.packet();b=self.read();self.assertEqual(verify_basis(b),b)
        c=b["card"];r=c["patch_change_review"];self.assertGreaterEqual(r["candidate_count"],9)
        self.assertEqual(len(r["selected"]),4)
        self.assertEqual({x["focus"] for x in r["selected"]},{"economy","gameplay","service","content"})
        by={x["source_hash"]:x for x in r["candidate_rows"]}
        selected=[by[x["source_hash"]] for x in r["selected"]]
        self.assertTrue(any(x["offset"][0]>packet["claims"][4]["offset"][0] for x in selected))
        self.assertEqual(len({x["evidence_ref"] for x in r["selected"]}),4)
        self.assertEqual(len([f for f in c["facts"] if f["section"]=="patch_selection"]),4)
        self.assertTrue(any("10 000 000 000 VC$" in f["attributed_text"] for f in c["facts"] if f["section"]=="patch_selection"))
        self.assertFalse(r["article_coverage_known"]);self.assertFalse(r["implementation_verified"])
        self.assertEqual(len(b["dependencies"]["source_tokens"]),1)
        self.assertNotIn("PRIVATE_PATCH_MARKER",repr(c));self.assertNotIn("PRIVATE_PATCH_MARKER",repr(r))
        self.assertEqual(validate_review(c),r)
    def test_legacy_outline_draft_and_global_score_unchanged(self):
        b=self.read();c=b["card"]
        oldfacts=[f for f in c["facts"] if f["section"] not in ("patch_selection","patch_fix_statement","patch_fix_version")]
        old=_card(c["key"],c["revision"],c["kind"],oldfacts,c["missing"],c["conflicts"],c["as_of"],c["server_source_labels"],c["video_pointers"])
        before=build_observed_draft(old,observed_dependency_map(old));after=build_observed_draft(c,b["dependencies"])
        self.assertEqual(before["sentences"],after["sentences"])
        self.assertEqual(before["unsupported_facts"],after["unsupported_facts"])
        self.assertEqual(before["missing"],after["missing"])
        a,z=score_observed(old,self.now),score_observed(c,self.now)
        for k in ("N_lower_bound","C_lower_bound","H","priority","typed_statement_count","source_count_in_projection","N_features","C_claims"):
            if k in a:self.assertEqual(a[k],z[k],k)
        legacy=self.m.editorial_brief(KEY,c["revision"])["local_editorial_outline"]
        self.assertEqual([x["ref"] for x in legacy["facts"]],[x["ref"] for x in oldfacts])
    def test_bounded_claims_and_overlap_duplicate_fail_closed(self):
        packet=copy.deepcopy(self.packet());raw=packet["claims"]
        dup=copy.deepcopy(raw[0]);dup["offset"]=[120000,120012]
        overlap=copy.deepcopy(raw[1]);overlap["source_hash"]="a"*64;overlap["offset"]=raw[1]["offset"]
        bad=copy.deepcopy(raw[2]);bad["source_hash"]="garbage"
        conflict=copy.deepcopy(raw[3]);conflict["action"]="fixed" if conflict["action"]!="fixed" else "added"
        packet["claims"]=raw+[dup,overlap,bad,conflict]
        r,extra=build_review(packet,[])
        self.assertEqual(r["duplicate_claim_count"],1);self.assertEqual(r["invalid_claim_count"],5)
        self.assertEqual(r["retained_claim_count"],r["candidate_count"]+r["duplicate_claim_count"]+r["invalid_claim_count"])
        self.assertEqual(len(extra),min(r["candidate_count"],4))
        self.assertNotIn("garbage",repr(r))
    def test_60_claim_bound_and_stable_diversity(self):
        packet=copy.deepcopy(self.packet());raw=[]
        for i in range(60):
            raw.append(dict(action="added",subjects=["market" if i<57 else ("inventory","performance","skin")[i-57]],numerics=[],
                            offset=[i*30,i*30+20],source_hash=hashlib.sha256(str(i).encode()).hexdigest()))
        packet["claims"]=raw;r,extra=build_review(packet,[])
        self.assertTrue(r["retained_limit_reached"]);self.assertFalse(r["article_coverage_known"])
        self.assertEqual(r["candidate_count"],60);self.assertEqual(len(r["selected"]),4)
        self.assertEqual({x["focus"] for x in r["selected"]},{"economy","gameplay","service","content"})
        self.assertEqual(build_review(dict(packet,claims=list(reversed(raw))),[]),(r,extra))
        with self.assertRaises(ValueError):build_review(dict(packet,claims=raw+[raw[-1]]),[])
    def test_mutated_selection_source_and_fragment_rejected(self):
        b=self.read();base=b["card"]
        for mutation in (
          lambda c:c["patch_change_review"]["source"].update(revision=99),
          lambda c:c["patch_change_review"]["selected"].reverse(),
          lambda c:c["patch_change_review"]["selected"][0].update(question="Факт доказан"),
          lambda c:c["patch_change_review"]["candidate_rows"][0].update(source_hash="0"*64),
          lambda c:c["patch_change_review"].update(article_coverage_known=True),
          lambda c:c["patch_change_review"].update(candidate_count=400),
          lambda c:c["patch_change_review"]["selected"][0].update(evidence_ref="0"*24),
          lambda c:c.pop("patch_change_review")):
            c=copy.deepcopy(base);mutation(c);c["digest"]=digest({k:v for k,v in c.items() if k!="digest"})
            with self.assertRaises(ValueError):observed_dependency_map(c)
    def test_worklist_queue_and_revision_fencing(self):
        b=self.read();selected=b["card"]["patch_change_review"]["selected"]
        task=next(x for x in b["plan"]["tasks"] if x["operation"]=="review_patch_selected_changes")
        self.assertEqual(set(task["evidence_refs"]),{x["evidence_ref"] for x in selected})
        self.assertFalse(task["external_execution_allowed"])
        q=ObservedQueue(self.path);q.sync(b,self.now,0)
        self.assertEqual(next(x for x in q.generation_rows(KEY,1) if x["operation"]=="review_patch_selected_changes")["state"],"blocked")
        self.save(11);new=self.read();self.assertNotEqual(b["projection"],new["projection"])
        self.assertNotEqual(b["card"]["patch_change_review"]["source"]["revision"],new["card"]["patch_change_review"]["source"]["revision"])
        refresh_cases(q,self.read,lambda:self.now)
        self.assertEqual(q.current(KEY)["generation"],2)
        self.assertTrue(all(x["state"]=="superseded" for x in q.generation_rows(KEY,1)))
        with self.m.db() as c:c.execute("UPDATE external_sources SET enabled=0 WHERE id='official.patchnotes'")
        self.assertIsNone(self.read());refresh_cases(q,self.read,lambda:self.now)
        self.assertTrue(all(x["state"]=="superseded" for x in q.generation_rows(KEY,2)))
    def test_actual_http_shortlist_and_automatic_parent_queue_only(self):
        b=self.read();m=self.m;server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
        def get(path):
            with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
        direct="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=KEY,revision=b["revision"],entry="radar",kind="official_update",lane="all"))
        try:
            with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
                data=json.loads(get(direct+"&format=json"));self.assertEqual(len(data["card"]["patch_change_review"]["selected"]),4)
                html=get(direct);self.assertIn("Приоритеты проверки патчноута",html);self.assertIn("Выбрано 4 из",html)
                self.assertIn("Экономика",html);self.assertIn("Работа сервиса и правила",html);self.assertNotIn("PRIVATE_PATCH_MARKER",html)
                self.assertIn("Проверить приоритетные изменения патчноута",html)
                body=urllib.parse.urlencode(dict(csrf=m.CSRF,action="pilot")).encode()
                with urllib.request.urlopen(urllib.request.Request(base+"/editorial-workspace-queue",data=body,headers={"Authorization":auth,"Content-Type":"application/x-www-form-urlencoded"}),timeout=10) as r:r.read()
                view=json.loads(get("/editorial-workspace-v1?section=investigations&format=json"))["investigations"]
                self.assertEqual({x["case_key"] for x in view["cases"]},{KEY})
                self.assertIn("Проверить приоритетные изменения патчноута",get("/editorial-workspace-v1?section=investigations"))
                with m.db() as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM editorial_events").fetchone()[0],1)
        finally:server.shutdown();server.server_close();t.join()

if __name__=="__main__":unittest.main()
