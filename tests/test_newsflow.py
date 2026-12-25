import json
import shutil
import sqlite3
import unittest
import uuid
from pathlib import Path
from unittest import mock

import newsflow as nf

NOW = 1_800_000_000


class NewsflowTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(__file__).resolve().parent / ("_newsflow_tmp_" + uuid.uuid4().hex)
        self.dir.mkdir()
        self.main = self.dir / "pulse.db"
        self.flow = self.dir / "newsflow.db"
        c = sqlite3.connect(self.main)
        c.executescript(
            """
            CREATE TABLE messages(chat INTEGER,id INTEGER,ts INTEGER,text TEXT,media INTEGER,PRIMARY KEY(chat,id));
            CREATE TABLE channel_info(peer INTEGER PRIMARY KEY,title TEXT,username TEXT);
            CREATE TABLE radar(chat INTEGER,id INTEGER,score INTEGER,category TEXT,spam INTEGER,PRIMARY KEY(chat,id));
            CREATE TABLE radar_events(key TEXT PRIMARY KEY,score INTEGER,category TEXT,summary TEXT,
                members TEXT,updated INTEGER,distinct_texts INTEGER,copy_count INTEGER,channel_count INTEGER);
            """
        )
        c.commit()
        c.close()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def add_event(self, key, text, *, score=80, chat=-1001, mid=1, username="arizonanews",
                  title="Arizona News", spam=0, ts=NOW - 100):
        c = sqlite3.connect(self.main)
        c.execute("INSERT OR REPLACE INTO messages VALUES(?,?,?,?,0)", (chat, mid, ts, text))
        c.execute("INSERT OR REPLACE INTO channel_info VALUES(?,?,?)", (chat, title, username))
        c.execute("INSERT OR REPLACE INTO radar VALUES(?,?,?,?,?)", (chat, mid, score, "Обновления", spam))
        c.execute(
            "INSERT OR REPLACE INTO radar_events VALUES(?,?,?,?,?,?,?,?,?)",
            (key, score, "Обновления", text, json.dumps([[chat, mid]]), NOW, 1, 0, 1),
        )
        c.commit()
        c.close()

    def candidates(self):
        main = sqlite3.connect(self.main)
        main.row_factory = sqlite3.Row
        flow = nf._flow(self.flow)
        try:
            return nf._candidates(main, flow, NOW)
        finally:
            main.close()
            flow.close()

    def test_candidates_filter_and_link(self):
        good = "На Arizona RP вышло зимнее обновление: добавлены новые кейсы и изменён баланс экономики."
        self.add_event("k1", good)
        self.add_event("k2", "Majestic RP запустил ивент «Волшебное Рождество» с тремя фазами и факультетами.")
        self.add_event("k3", good, chat=-1003, mid=3, spam=1)
        self.add_event("k4", good + " Подробности.", chat=-1004, mid=4)
        self.add_event("k5", "коротко", chat=-1005, mid=5)
        flow = nf._flow(self.flow)
        flow.execute("INSERT INTO seen VALUES(?,?)", ("k4", NOW))
        flow.commit()
        flow.close()
        rows = self.candidates()
        self.assertEqual([x["_key"] for x in rows], ["k1"])
        self.assertEqual(rows[0]["text"], good)
        self.assertEqual(rows[0]["_sources"][0]["url"], "https://t.me/arizonanews/1")

    def test_cycle_saves_draft_then_skips_seen(self):
        self.add_event("k1", "На Arizona RP вышло зимнее обновление: добавлены новые кейсы и изменён баланс экономики.")
        calls = []

        def fake_api(body):
            calls.append(body)
            return (
                {
                    "items": [
                        {
                            "title": "Зимнее обновление Arizona RP",
                            "lead": "На Arizona RP добавили новые кейсы.",
                            "body": "Сообщают о новых кейсах и изменении баланса экономики.",
                            "source_ids": ["c1"],
                            "importance": "high",
                        }
                    ]
                },
                {"prompt_tokens": 1000, "completion_tokens": 200, "cost": "0.0001"},
            )

        first = nf.run_cycle(
            now=NOW, main_db=self.main, flow_db=self.flow, cap_micro=100000, api_call=fake_api
        )
        self.assertEqual(first["status"], "ok")
        self.assertEqual(first["drafts"], 1)
        self.assertEqual(first["cost_micro"], 100)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["model"], nf.MODEL)
        self.assertEqual(calls[0]["messages"][0]["role"], "system")

        c = sqlite3.connect(self.flow)
        c.row_factory = sqlite3.Row
        draft = c.execute("SELECT * FROM drafts").fetchone()
        self.assertEqual(draft["title"], "Зимнее обновление Arizona RP")
        self.assertIn("https://t.me/arizonanews/1", draft["sources_json"])
        self.assertEqual(c.execute("SELECT count(*) FROM seen").fetchone()[0], 1)
        c.close()

        second = nf.run_cycle(
            now=NOW + 1, main_db=self.main, flow_db=self.flow, cap_micro=100000,
            api_call=lambda _body: self.fail("model must not be called for seen candidates"),
        )
        self.assertEqual(second["status"], "no_candidates")
        self.assertEqual(len(calls), 1)

    def test_daily_budget_stops_before_call(self):
        self.add_event("k1", "На Arizona RP вышло зимнее обновление: добавлены новые кейсы и изменён баланс экономики.")
        flow = nf._flow(self.flow)
        flow.execute(
            "INSERT INTO runs(started_at,finished_at,status,model,candidates,cost_micro) VALUES(?,?,?,?,?,?)",
            (NOW - 100, NOW - 99, "ok", nf.MODEL, 1, 96000),
        )
        flow.commit()
        flow.close()
        result = nf.run_cycle(
            now=NOW, main_db=self.main, flow_db=self.flow, cap_micro=100000,
            api_call=lambda _body: self.fail("budget must block the call"),
        )
        self.assertEqual(result["status"], "budget_blocked")

    def test_daily_call_limit_stops_before_call(self):
        self.add_event("k1", "На Arizona RP вышло зимнее обновление: добавлены новые кейсы и изменён баланс экономики.")
        flow = nf._flow(self.flow)
        flow.execute(
            "INSERT INTO runs(started_at,finished_at,status,model,candidates,cost_micro) VALUES(?,?,?,?,?,?)",
            (NOW - 100, NOW - 99, "ok", nf.MODEL, 1, 100),
        )
        flow.commit()
        flow.close()
        result = nf.run_cycle(
            now=NOW, main_db=self.main, flow_db=self.flow, max_calls=1,
            api_call=lambda _body: self.fail("daily call limit must block the call"),
        )
        self.assertEqual(result["status"], "daily_call_limit")

    def test_invalid_model_response_marks_batch_seen(self):
        self.add_event("k1", "На Arizona RP вышло зимнее обновление: добавлены новые кейсы и изменён баланс экономики.")
        result = nf.run_cycle(
            now=NOW, main_db=self.main, flow_db=self.flow, max_calls=10,
            api_call=lambda _body: (
                None,
                {"prompt_tokens": 100, "completion_tokens": 10, "cost": "0.0001"},
                {"invalid": "bad model JSON"},
            ),
        )
        self.assertEqual(result["status"], "invalid_response")
        c = sqlite3.connect(self.flow)
        self.assertEqual(c.execute("SELECT count(*) FROM seen").fetchone()[0], 1)
        self.assertEqual(c.execute("SELECT status FROM runs ORDER BY id DESC").fetchone()[0], "invalid_response")
        c.close()
        second = nf.run_cycle(
            now=NOW + 1, main_db=self.main, flow_db=self.flow,
            api_call=lambda _body: self.fail("same invalid batch must not be retried"),
        )
        self.assertEqual(second["status"], "no_candidates")

    def test_missing_key_is_not_counted_as_paid_call(self):
        self.add_event("k1", "На Arizona RP вышло зимнее обновление: добавлены новые кейсы и изменён баланс экономики.")
        result = nf.run_cycle(
            now=NOW, main_db=self.main, flow_db=self.flow,
            key_file=self.dir / "missing.key",
        )
        self.assertEqual(result["status"], "error")
        c = sqlite3.connect(self.flow)
        self.assertEqual(c.execute("SELECT coalesce(sum(cost_micro),0) FROM runs").fetchone()[0], 0)
        c.close()

    def test_request_fit_drops_lowest_priority_candidates(self):
        cands = [
            {
                "id": f"c{i}", "score": 80 - i, "category": "Обновления",
                "channels": ["Arizona News", "Arizona HOT", "Форумник"],
                "published": "", "text": "я" * 500,
            }
            for i in range(1, 25)
        ]
        with mock.patch.object(nf, "MAX_INPUT_BYTES", 9000):
            selected, body = nf._fit_request(cands, [], NOW)
        self.assertLess(len(selected), len(cands))
        self.assertEqual(selected[0]["id"], "c1")
        self.assertLessEqual(
            len(json.dumps(body["messages"], ensure_ascii=False).encode("utf-8")), 9000
        )

    def test_validate_rejects_unknown_source_and_html_escaped(self):
        cand = {
            "id": "c1",
            "score": 80,
            "category": "Обновления",
            "_sources": [{"title": "<script>x</script>", "url": "https://t.me/x/1"}],
        }
        with self.assertRaises(ValueError):
            nf._validate(
                {"items": [{"title": "Заголовок", "lead": "Лид", "body": "Текст",
                            "source_ids": ["c9"], "importance": "high"}]},
                [cand],
            )
        c = sqlite3.connect(self.flow)
        c.executescript(nf.FLOW_SCHEMA)
        c.execute(
            "INSERT INTO drafts(created_at,title,lead,body,sources_json,importance,fingerprint) VALUES(?,?,?,?,?,?,?)",
            (NOW, "<script>alert(1)</script>", "lead", "body", json.dumps(cand["_sources"]), "medium", "fp1"),
        )
        c.commit()
        c.close()
        page = nf.render_page(self.flow, now=NOW)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertNotIn("<script>alert(1)</script>", page)


if __name__ == "__main__":
    unittest.main()
