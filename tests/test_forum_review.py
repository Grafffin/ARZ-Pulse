import hashlib,json,subprocess,sys,tempfile,unittest
from pathlib import Path
from cases.brief.forum_review import render_forum_reports
from test_forum_case_packet import case

def raw(*cases,finished=200):
    return json.dumps({"status":"complete","finished":finished,"results":list(cases)},ensure_ascii=False).encode()
class ReviewTest(unittest.TestCase):
    def test_provenance_and_labels(self):
        b=raw(case(12))
        h=render_forum_reports([b],["12"])
        self.assertIn(hashlib.sha256(b).hexdigest(),h)
        self.assertIn("https://forum.arizona-rp.com/threads/12/post-122",h)
        self.assertIn("Снял бан",h)
        self.assertIn("Фактическое исполнение",h)
        self.assertIn("Все увиденные идентификаторы получены",h)
        self.assertIn("автоматическая публикация отключена",h)
    def test_conflicts_and_unverified(self):
        h=render_forum_reports([raw(case(12,claimed="8 Дек 2026"),case(13,claimed="9 Дек 2026"))],["12","13"])
        self.assertIn("8 Дек 2026 / 9 Дек 2026",h)
        self.assertIn("Не доказано, что речь об одном наказании",h)
    def test_empty_excerpts(self):
        c=case(12,reply="");c.pop("reply_fetch_coverage")
        h=render_forum_reports([raw(c)],["12"])
        self.assertIn("Полнота V2 неизвестна",h)
        self.assertIn("Отсутствие выдержки не означает отсутствие ответа",h)
    def test_privacy_and_escaping(self):
        c=case(12,reply='<img src=x onerror="alert(1)">')
        c["posts"][0]["game_excerpts"]+=["Телефон: +7 900 123 45 67","Мой Telegram @example"]
        h=render_forum_reports([raw(c)],["12"])
        self.assertNotIn("<img",h)
        self.assertIn("&lt;img",h)
        self.assertNotIn("@example",h)
        self.assertNotIn("900 123",h)
        self.assertIn("Content-Security-Policy",h)
    def test_invalid_link_and_scope(self):
        c=case(12);c["posts"][0]["url"]="https://evil.example/threads/12/post-122"
        self.assertNotIn("evil.example",render_forum_reports([raw(c)],["12"]))
        with self.assertRaisesRegex(ValueError,"unestablished_game_scope"):
            render_forum_reports([raw(case(12),case(13,server="Space"))],["12","13"])
    def test_cli_actual_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"report.json";b=raw(case(12));f.write_bytes(b)
            h=subprocess.check_output([sys.executable,"-m","cases.brief.forum_review","--report",str(f),"--thread","12"],text=True)
            self.assertIn(hashlib.sha256(b).hexdigest(),h)
            self.assertEqual(f.read_bytes(),b)
if __name__=="__main__":unittest.main()
