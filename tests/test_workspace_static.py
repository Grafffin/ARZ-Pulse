"""Markup/contract checks, explicitly NOT visual/browser acceptance."""
import json,re,unittest
from pathlib import Path
from editorial_ui.tokens import CSS
from editorial_ui.workspace import render,diagnostics_html
class Static(unittest.TestCase):
    def test_existing_routes_and_forms_preserved(self):
        inv=json.loads(Path("research/ui-p40-inventory.json").read_text())
        s=Path("app.py").read_text();p=Path("panel_ui.py").read_text()
        for r in inv["baseline_routes"]:self.assertIn("=='"+r+"'",s)
        for action in inv["baseline_form_actions"]:self.assertIn(action,p)
    def test_long_title_filters_and_conflict(self):
        title="Длинный заголовок "+("А"*240)+" 1 000 000 000 VC$"
        rows=[dict(kind="complaint",title=title+str(i),scope="Drake",href=f"/editorial-brief?id=forum%3A{i+1}&revision=1",reason="complaint_review_required") for i in range(20)]
        desk=dict(primary=[],research=rows)
        p=dict(id="forum:1",revision="1",q="Длинный",kind="complaint",lane="research")
        c=dict(event_id="forum:1",revision=1,state="conflict_review",headline=title,source_url="https://forum.arizona-rp.com/threads/1/",next_check="resolve_conflict",why_interesting=None,facts=[],missing=[],review_checks=[],sources=[],change=None)
        h=render(desk,p,card=c,review=dict(rows=[],projection="a"*64,csrf="fixture"))
        self.assertIn("20 материалов",h);self.assertIn('role="alert"',h);self.assertIn("Исходная тема",h);self.assertIn("Сохранить фильтры",h)
        self.assertIn("name=\"q\" value=\"Длинный\"",h);self.assertIn("1 000 000 000 VC$",h)
        self.assertNotIn("<script",h)
        self.assertEqual(h.count('<form '),h.count('</form>'))
        for fragment in ("@media(min-width:1320px)","@media(max-width:1319px)","@media(max-width:767px)","overflow-wrap:anywhere",":focus-visible","min-height:44px","safe-area-inset-bottom"):
            self.assertIn(fragment,CSS)
    def test_empty_filter_health_budget(self):
        self.assertIn("Нет новых проверяемых историй",render(dict(primary=[],research=[]),{}))
        x=render(dict(primary=[],research=[dict(title="Другой",kind="complaint")]),dict(q="нет"))
        self.assertIn("Нет совпадений",x)
        self.assertIn("Диагностика недоступна",render({},dict(section="sources")))
        self.assertIn("не считать расход нулевым",diagnostics_html({}))
        h=diagnostics_html({"budget":dict(committed_micro=0,cap_micro=1000000,available_micro=0,blocked=True,routes={"production":{"unsettled_count":1}})})
        self.assertIn("$0.000000",h);self.assertIn("Незаверш",h.replace("незаверш","Незаверш"));self.assertIn("блокирует",h)
if __name__=="__main__":unittest.main()
