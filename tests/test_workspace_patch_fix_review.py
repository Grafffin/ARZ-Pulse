"""F11 actual retained patch listing, literal fixes vs unknown implementation."""
import base64,copy,datetime,json,os,runpy,threading,unittest,urllib.request,urllib.parse
from unittest.mock import patch
from cases.brief.dependencies import digest
from cases.brief.observed_drafts import observed_dependency_map,build_observed_draft
from cases.brief.patch_fix_review import title_version
from cases.research.observed_basis import verify_basis
from cases.research.observed_queue import ObservedQueue,refresh_cases

F=runpy.run_path("tests/test_workspace_patch_change_review.py")
KEY=F["KEY"]

class PatchFixReview(unittest.TestCase):
    def setUp(self):
        self.p=F["PatchChangeReview"]();self.p.setUp();self.m=self.p.m;self.now=self.p.now
    def tearDown(self):self.p.tearDown()
    def read(self):return self.p.read()
    def save_title(self,suffix):
        raw=self.p.page()
        page=raw.replace(b"</h3>",suffix.encode()+b"</h3>",1)
        entries,evidence=self.m.external_parse_help_listing(page,self.now)
        self.assertTrue(self.m.external_save("official.patchnotes",entries,{},self.now,help_evidence=evidence))
        self.m.editorial_reconcile(self.now)
    def test_title_exact_version_no_date_inference(self):
        self.assertEqual(title_version("Исправления и улучшения от 24.12.2026 · версия 1.2.3"),
                         {"before":None,"after":"1.2.3","modality":"explicit_title_version_statement","verified":False})
        self.assertEqual(title_version("Обновление от 24.12.2026 — версии 1.0 → 1.1")["before"],"1.0")
        self.assertEqual(title_version("Патч версии 1.2.3")["after"],"1.2.3")
        for t in ("Обновление от 24.12.2026","Обновление от 24.12.2026, возможно 1.2.3",
                  "Обновление от 32.12.2026 · версия 1.2.3",
                  "Обновление от 24.12.2026 · версии 1.1 → 1.1","Патч версии 01.2",
                  "Патч версии 1.2 или 1.3","Патч 24.12.2026","Патч версии 1.2.3?"):
            self.assertIsNone(title_version(t),t)
    def test_actual_fixed_fragments_even_without_version(self):
        b=self.read();c=b["card"];self.assertEqual(verify_basis(b),b)
        r=c["patch_fix_review"];self.assertIsNone(r["version_claim"]);self.assertIsNone(r["version_ref"])
        self.assertGreaterEqual(r["candidate_fix_count"],4);self.assertEqual(len(r["selected"]),4)
        self.assertTrue(all(f["status"]=="source_statement_only" for f in c["facts"] if f["section"]=="patch_fix_statement"))
        rule=next(x for x in b["readiness"]["rules"] if x["rule"]=="F11")
        self.assertEqual(rule["state"],"observed_partial");self.assertIn("versioned_patch_and_result_missing",rule["missing"])
        self.assertFalse(r["implementation_verified"]);self.assertFalse(r["independent_confirmation"])
        self.assertFalse(c["publication_ready"])
        op=next(x for x in b["plan"]["tasks"] if x["operation"]=="verify_patch_fix_result")
        self.assertEqual(len(op["evidence_refs"]),4);self.assertFalse(op["external_execution_allowed"])
        d=build_observed_draft(c,b["dependencies"])
        self.assertFalse(any(x["group"].startswith("patch_fix") for x in d["sentences"]))
    def test_actual_versioned_title_one_and_two_versions(self):
        self.save_title(" · версия 1.2.3")
        b=self.read();c=b["card"];r=c["patch_fix_review"]
        self.assertEqual(r["version_claim"]["after"],"1.2.3");self.assertIsNone(r["version_claim"]["before"])
        f=next(x for x in c["facts"] if x["ref"]==r["version_ref"])
        self.assertEqual(f["section"],"patch_fix_version");self.assertEqual(f["date_kind"],"explicit_effective_date")
        self.assertIn("В заголовке карточки указана версия",f["attributed_text"])
        rule=next(x for x in b["readiness"]["rules"] if x["rule"]=="F11")
        self.assertIn("prior_patch_version_missing",rule["missing"]);self.assertIn("execution_not_verified",rule["missing"])
        self.save_title(" · версии 1.2.3 → 1.2.4");n=self.read();nr=n["card"]["patch_fix_review"]
        self.assertEqual(nr["version_claim"]["before"],"1.2.3");self.assertEqual(nr["version_claim"]["after"],"1.2.4")
        self.assertNotEqual(b["projection"],n["projection"]);self.assertFalse(nr["version_compatibility_verified"])
    def test_no_fixed_statement_no_f11_review(self):
        raw=self.p.page().replace("Исправлены".encode(),"Добавлены".encode()).replace("Исправлена".encode(),"Улучшена".encode())
        entries,ev=self.m.external_parse_help_listing(raw,self.now)
        self.assertTrue(self.m.external_save("official.patchnotes",entries,{},self.now,help_evidence=ev));self.m.editorial_reconcile(self.now)
        b=self.read();self.assertNotIn("patch_fix_review",b["card"])
        self.assertEqual(next(x for x in b["readiness"]["rules"] if x["rule"]=="F11")["state"],"blocked")
    def test_tampered_title_or_claims_rejected(self):
        self.save_title(" · версии 1.0 → 1.1");base=self.read()["card"]
        for change in (lambda c:c["patch_fix_review"]["version_claim"].update(after="1.2"),
                       lambda c:c["patch_fix_review"].update(title_hash="0"*64),
                       lambda c:c["patch_fix_review"]["selected"].reverse(),
                       lambda c:c["patch_fix_review"].update(implementation_verified=True),
                       lambda c:c["patch_fix_review"]["version_claim"].update(verified=True),
                       lambda c:c["patch_fix_review"].update(candidate_fix_count=999),
                       lambda c:c.pop("patch_fix_review")):
            c=copy.deepcopy(base);change(c);c["digest"]=digest({k:v for k,v in c.items() if k!="digest"})
            with self.assertRaises(ValueError):observed_dependency_map(c)
    def test_queue_revision_and_http_fix_worklist(self):
        self.save_title(" · версия 1.2.3");b=self.read();m=self.m
        q=ObservedQueue(self.p.path);q.sync(b,self.now,0);rows=q.generation_rows(KEY,1)
        self.assertEqual(next(x for x in rows if x["operation"]=="verify_patch_fix_result")["state"],"blocked")
        self.save_title(" · версия 1.2.4");new=self.read();self.assertNotEqual(b["projection"],new["projection"])
        refresh_cases(q,self.p.read,lambda:self.now);self.assertTrue(all(x["state"]=="superseded" for x in q.generation_rows(KEY,1)))
        server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        base=f"http://127.0.0.1:{server.server_port}";auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
        def get(path):
            with urllib.request.urlopen(urllib.request.Request(base+path,headers={"Authorization":auth}),timeout=10) as r:return r.read().decode()
        direct="/editorial-workspace-v1?"+urllib.parse.urlencode(dict(id=KEY,revision=new["revision"],entry="radar",kind="official_update",lane="all"))
        try:
            with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1","ARZPULSE_OBSERVED_QUEUE_PREVIEW":"local-db-fixture-v1"}):
                data=json.loads(get(direct+"&format=json"));self.assertFalse(data["card"]["patch_fix_review"]["implementation_verified"])
                html=get(direct);self.assertIn("Заявленные исправления",html);self.assertIn("1.2.4",html)
                self.assertIn("Проверить фактический результат заявленных исправлений",html)
                self.assertIn("Проверить фактический результат заявленных исправлений",get("/editorial-workspace-v1?section=investigations"))
        finally:server.shutdown();server.server_close();t.join()

if __name__=="__main__":unittest.main()
