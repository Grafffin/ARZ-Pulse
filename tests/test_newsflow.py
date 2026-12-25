import json
import shutil
import sqlite3
import unittest
import uuid
from pathlib import Path
from unittest import mock

import newsflow as nf

NOW = 1_798_218_240
EVENT = (
    "На Arizona RP стартовала «Зимняя лихорадка»: игроки получают подарки, "
    "повышенный PayDay и новый Lexus IS F до 31 декабря."
)
OPINION = (
    "Мне кажется, что на Arizona RP стоило бы изменить систему фракций, "
    "но пока это только разговоры."
)
OTHER = "Матрёшка RP запустила новый сезон и крупное обновление с подарками для игроков."
TRADE = "Продам редкий дом на Arizona RP, цена договорная, пишите в лс."
USAGE = {"cost": "0.000100", "prompt_tokens": 100, "completion_tokens": 100}
META = {"model": "test/model"}


class NewsroomTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(__file__).resolve().parent / ("_newsroom_tmp_" + uuid.uuid4().hex)
        self.dir.mkdir()
        self.main = self.dir / "pulse.db"
        self.room = self.dir / "newsroom.db"
        c = sqlite3.connect(self.main)
        c.executescript(
            """
            CREATE TABLE messages(chat INTEGER,id INTEGER,ts INTEGER,text TEXT,PRIMARY KEY(chat,id));
            CREATE TABLE channel_info(peer INTEGER PRIMARY KEY,title TEXT,username TEXT,public_broadcast INTEGER DEFAULT 1);
            CREATE TABLE radar(chat INTEGER,id INTEGER,score INTEGER,category TEXT,spam INTEGER DEFAULT 0);
            CREATE TABLE external_entries(provider TEXT,remote_id TEXT,title TEXT,url TEXT,first_seen INTEGER,
                last_seen INTEGER,revision INTEGER,baseline INTEGER,published_label TEXT,flags TEXT,
                PRIMARY KEY(provider,remote_id));
            CREATE TABLE editorial_events(event_id TEXT PRIMARY KEY,kind TEXT,title TEXT,scope TEXT,
                verification TEXT,revision INTEGER,first_seen INTEGER,updated INTEGER,fingerprint TEXT,evidence TEXT);
            """
        )
        c.executemany(
            "INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,?,?,?)",
            [
                (-1001, "Arizona News", "arznews", 1),
                (-1002, "Arizona Fan", "arzfan", 1),
                (-1003, "Arizona Chat", "arzchat", 0),
                (-1004, "Other Games", "othergames", 1),
            ],
        )
        messages = [
            (-1001, 1, NOW - 100, EVENT, 85, "Обновления", 0),
            (-1002, 2, NOW - 80, EVENT, 50, "Обновления", 0),
            (-1001, 3, NOW - 90, OPINION, 20, "Другое", 0),
            (-1004, 4, NOW - 70, OTHER, 90, "Обновления", 0),
            (-1001, 5, NOW - 60, TRADE, 20, "Экономика", 0),
            (-1001, 6, NOW - 50, "Привет", 0, "Другое", 0),
            (-1003, 7, NOW - 40, EVENT + " Дополнительная реплика в закрытом чате.", 0, "Другое", 0),
            (-1004, 8, NOW - 30, "Розыгрыш призов среди подписчиков канала Other Games.", 10, "Другое", 1),
        ]
        for chat, mid, ts, text, score, category, spam in messages:
            c.execute("INSERT INTO messages VALUES(?,?,?,?)", (chat, mid, ts, text))
            c.execute("INSERT INTO radar VALUES(?,?,?,?,?)", (chat, mid, score, category, spam))
        c.commit()
        c.close()

        self.seen_calls = []

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _fake_forum(self, query, server=""):
        return [
            {
                "source_kind": "forum",
                "title": "Официальная тема: Зимняя лихорадка",
                "url": "https://forum.arizona-rp.com/threads/777/",
                "published_at": NOW - 50,
                "excerpt": "Тема форума о зимней акции Arizona RP.",
                "server_match": False,
            }
        ]

    def _discovery_answer(self, payload, select_event=True, reject_code="opinion_or_question"):
        leads = payload["leads"]
        selected = [x["id"] for x in leads if "Зимняя лихорадка" in x["text"]] if select_event else []
        rejected = [
            {"lead_ids": [x["id"]], "reason_code": reject_code, "reason": "Не новость"}
            for x in leads if x["id"] not in selected
        ]
        cases = []
        if selected:
            cases.append({
                "lead_ids": selected[:2],
                "topic": "Новогодняя акция Arizona RP",
                "angle": "Массовая игровая акция с наградами и автомобилем",
                "importance": "high",
                "checks": [
                    {"tool": "local_search", "query": "Зимняя лихорадка",
                     "server": "", "reason": "Искать подтверждение в публичных каналах"},
                    {"tool": "forum_search", "query": "Зимняя лихорадка",
                     "server": "", "reason": "Проверить тему на официальном форуме"},
                ],
            })
        return {"cases": cases, "rejected": rejected}

    def _fake_model(self, discovery=None, final=None):
        def call(body, key):
            self.seen_calls.append(body)
            name = body["response_format"]["json_schema"]["name"]
            payload = json.loads(body["messages"][1]["content"])
            if name == "arz_newsroom_discovery":
                answer = (discovery or self._discovery_answer)(payload)
            else:
                allowed = body["response_format"]["json_schema"]["schema"]["properties"]["source_refs"]["items"]["enum"]
                if final is not None:
                    answer = final(payload, allowed)
                else:
                    answer = {
                        "verdict": "accept",
                        "reason_code": "event_announced",
                        "reason": "Акция подтверждается публикациями и темой форума.",
                        "title": "На Arizona RP стартовала «Зимняя лихорадка»",
                        "lead": "Игроки получают повышенный PayDay, подарки и новый Lexus IS F до 31 декабря.",
                        "body": (
                            "По сообщениям публичных каналов, на Arizona RP стартовала «Зимняя лихорадка». "
                            "Игрокам обещают повышенный PayDay и награды, включая Lexus IS F.\n\n"
                            "Акция, по данным источников, действует до 31 декабря. Официального подтверждения "
                            "на момент проверки нет, поэтому это предварительный редакционный черновик."
                        ),
                        "category": "event",
                        "confidence": "medium",
                        "source_refs": ["S1"] + [x for x in allowed if x.startswith("E")][:1],
                    }
            return answer, USAGE, META

        return call

    def _db(self, path):
        c = sqlite3.connect(path)
        c.row_factory = sqlite3.Row
        return c

    def test_ingest_filters_and_scans_public_broadcast_messages(self):
        def must_not_call(body, key):
            raise AssertionError("model must not be called with zero budget")

        result = nf.run_cycle(
            now=NOW, main_db=self.main, room_db=self.room,
            cap_micro=0, max_calls=0, call_model=must_not_call, forum_search=self._fake_forum,
        )
        self.assertEqual(result["status"], "budget_blocked")
        self.assertEqual(self.seen_calls, [])
        scan = result["meta"]["scan"]
        self.assertEqual(scan["messages_in_window"], 8)
        self.assertEqual(scan["broadcast_messages"], 7)
        self.assertEqual(scan["unique_broadcast_texts"], 6)
        self.assertEqual(scan["other_game"], 1)
        self.assertEqual(scan["trade_or_ad"], 1)
        self.assertEqual(scan["short"], 1)
        self.assertEqual(scan["all_spam"], 1)
        self.assertEqual(scan["new_leads"], 2)
        c = self._db(self.room)
        try:
            rows = c.execute("SELECT * FROM leads ORDER BY priority DESC").fetchall()
            self.assertEqual(len(rows), 2)
            event = next(r for r in rows if "Зимняя лихорадка" in r["text"])
            self.assertEqual(event["status"], "new")
            self.assertEqual(json.loads(event["meta_json"])["repost_count"], 1)
            sources = json.loads(event["sources_json"])
            self.assertEqual({x["url"] for x in sources},
                             {"https://t.me/arznews/1", "https://t.me/arzfan/2"})
            self.assertTrue(all(r["channel"] != "Arizona Chat" for r in rows))
        finally:
            c.close()

    def test_mixed_channels_need_explicit_arizona_context(self):
        c = sqlite3.connect(self.main)
        c.executemany(
            "INSERT INTO channel_info(peer,title,username,public_broadcast) VALUES(?,?,?,?)",
            [
                (-1005, "Arizona Games - Community", "community", 1),
                (-1006, "Arizona RP Faraway [26]", "faraway26", 1),
            ],
        )
        extra = [
            (-1005, 31, NOW - 15,
             "Финальная подготовка ЕКБ идёт полным ходом: запуск 25 декабря в 18:00 МСК, успейте пройти предрегистрацию.", 65),
            (-1006, 32, NOW - 14,
             "Зимняя лихорадка уже в игре: заходи до 31 декабря и забирай новенький Lexus IS F, а также награды.", 80),
        ]
        for chat, mid, ts, text, score in extra:
            c.execute("INSERT INTO messages VALUES(?,?,?,?)", (chat, mid, ts, text))
            c.execute("INSERT INTO radar VALUES(?,?,?,?,?)", (chat, mid, score, "Обновления", 0))
        c.commit()
        c.close()

        main = nf._main(self.main)
        try:
            leads, stats = nf._collect_telegram(main, NOW)
        finally:
            main.close()
        titles = [x["text"] for x in leads]
        self.assertFalse(any("Финальная подготовка ЕКБ" in x for x in titles))
        self.assertTrue(any("Зимняя лихорадка уже в игре" in x for x in titles))
        self.assertEqual(stats["no_arizona_context"], 1)

    def test_accept_then_public_autonomous_draft(self):
        result = nf.run_cycle(
            now=NOW, main_db=self.main, room_db=self.room,
            call_model=self._fake_model(), forum_search=self._fake_forum, cap_micro=100000,
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["accepted"], 1)
        self.assertEqual(len(self.seen_calls), 2)
        self.assertEqual(
            [x["response_format"]["json_schema"]["name"] for x in self.seen_calls],
            ["arz_newsroom_discovery", "arz_newsroom_final"],
        )
        # The final prompt contains original and independently found forum evidence.
        final_payload = json.loads(self.seen_calls[1]["messages"][1]["content"])
        self.assertEqual(len(final_payload["original_sources"]), 1)
        self.assertEqual(final_payload["additional_evidence"][0]["url"],
                         "https://forum.arizona-rp.com/threads/777/")
        self.assertEqual(final_payload["case"]["checks"][0]["tool"], "local_search")
        c = self._db(self.room)
        try:
            leads = {r["lead_id"]: r for r in c.execute("SELECT * FROM leads")}
            accepted = [r for r in leads.values() if r["status"] == "accepted"]
            rejected = [r for r in leads.values() if r["status"] == "rejected"]
            self.assertEqual(len(accepted), 1)
            self.assertEqual(len(rejected), 1)
            self.assertEqual(rejected[0]["reason_code"], "opinion_or_question")
            case = c.execute("SELECT * FROM cases").fetchone()
            self.assertEqual(case["state"], "accepted")
            self.assertEqual(case["draft_id"], 1)
            checks = json.loads(case["checks_json"])
            self.assertEqual([x["tool"] for x in checks], ["local_search", "forum_search"])
            draft = c.execute("SELECT * FROM drafts").fetchone()
            self.assertIn("Зимняя лихорадка", draft["title"])
            sources = json.loads(draft["sources_json"])
            self.assertEqual({x["url"] for x in sources},
                             {"https://t.me/arznews/1", "https://forum.arizona-rp.com/threads/777/"})
            calls = c.execute("SELECT stage,status,cost_micro FROM calls ORDER BY id").fetchall()
            self.assertEqual([tuple(x) for x in calls], [("discovery", "ok", 100), ("final", "ok", 100)])
            run = c.execute("SELECT * FROM runs").fetchone()
            self.assertEqual(run["status"], "ok")
            self.assertEqual(run["accepted"], 1)
            self.assertEqual(run["calls"], 2)
        finally:
            c.close()
        page = nf.render_page(self.room, now=NOW)
        self.assertIn("На Arizona RP стартовала", page)
        self.assertIn("Автопубликация отключена", page)
        self.assertIn("Дополнительные проверки", page)
        self.assertIn("Официальная тема: Зимняя лихорадка", page)

    def test_final_reject_creates_no_draft(self):
        def reject(payload, allowed):
            return {
                "verdict": "reject",
                "reason_code": "unconfirmed",
                "reason": "Недостаточно независимых подтверждений акции.",
                "title": "", "lead": "", "body": "",
                "category": "other", "confidence": "low", "source_refs": [],
            }

        result = nf.run_cycle(
            now=NOW, main_db=self.main, room_db=self.room,
            call_model=self._fake_model(final=reject), forum_search=self._fake_forum,
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["accepted"], 0)
        self.assertEqual(result["rejected"], 1)
        c = self._db(self.room)
        try:
            self.assertEqual(c.execute("SELECT count(*) FROM drafts").fetchone()[0], 0)
            case = c.execute("SELECT * FROM cases").fetchone()
            self.assertEqual(case["state"], "rejected")
            self.assertEqual(case["rejection_code"], "unconfirmed")
            self.assertIn("Недостаточно", case["rejection_reason"])
            accepted = c.execute("SELECT count(*) FROM leads WHERE status='accepted'").fetchone()[0]
            self.assertEqual(accepted, 0)
            statuses = [r[0] for r in c.execute("SELECT status FROM leads ORDER BY status")]
            self.assertEqual(statuses, ["rejected", "rejected"])
        finally:
            c.close()
        self.assertIn("Отбракованные сюжеты", nf.render_page(self.room, now=NOW))

    def test_discovery_rejects_all_without_final_call(self):
        def reject_all(payload):
            return {
                "cases": [],
                "rejected": [
                    {"lead_ids": [x["id"]], "reason_code": "no_event",
                     "reason": "Нет конкретного события"}
                    for x in payload["leads"]
                ],
            }

        result = nf.run_cycle(
            now=NOW, main_db=self.main, room_db=self.room,
            call_model=self._fake_model(discovery=reject_all), forum_search=self._fake_forum,
        )
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["accepted"], 0)
        self.assertEqual(len(self.seen_calls), 1)
        c = self._db(self.room)
        try:
            self.assertEqual(c.execute("SELECT count(*) FROM cases").fetchone()[0], 0)
            self.assertEqual(c.execute("SELECT count(*) FROM drafts").fetchone()[0], 0)
            rows = c.execute("SELECT status,reason_code FROM leads").fetchall()
            self.assertEqual([tuple(x) for x in rows], [("rejected", "no_event")] * 2)
        finally:
            c.close()
        self.assertIn("Отбраковано на первичном отборе", nf.render_page(self.room, now=NOW))

    def test_invalid_discovery_is_retried_once_then_lead_is_dropped(self):
        def invalid(body, key):
            self.seen_calls.append(body)
            return {"cases": "not-a-list"}, USAGE, META

        first = nf.run_cycle(
            now=NOW, main_db=self.main, room_db=self.room,
            call_model=invalid, forum_search=self._fake_forum,
        )
        self.assertEqual(first["status"], "invalid_response")
        c = self._db(self.room)
        try:
            self.assertEqual(c.execute("SELECT count(*) FROM drafts").fetchone()[0], 0)
            rows = c.execute("SELECT status,attempts FROM leads").fetchall()
            self.assertEqual([tuple(x) for x in rows], [("new", 1), ("new", 1)])
        finally:
            c.close()
        second = nf.run_cycle(
            now=NOW + 1, main_db=self.main, room_db=self.room,
            call_model=invalid, forum_search=self._fake_forum,
        )
        self.assertEqual(second["status"], "invalid_response")
        c = self._db(self.room)
        try:
            rows = c.execute("SELECT status,reason_code,attempts FROM leads").fetchall()
            self.assertEqual([tuple(x) for x in rows],
                             [("rejected", "model_invalid", 2), ("rejected", "model_invalid", 2)])
        finally:
            c.close()
        self.assertEqual(len(self.seen_calls), 2)

    def test_budget_reservation_blocks_calls_before_spending(self):
        c = self._db(self.room)
        try:
            c.executescript(nf.ROOM_SCHEMA)
            c.execute("INSERT INTO runs(started_at,status) VALUES(?,?)", (NOW - 100, "ok"))
            c.execute(
                "INSERT INTO calls(run_id,stage,started_at,status,cost_micro) VALUES(1,'old',?,'ok',?)",
                (NOW - 100, nf.DAILY_CAP_MICRO),
            )
            c.commit()
        finally:
            c.close()

        def must_not_call(body, key):
            raise AssertionError("budget cap must block before model call")

        result = nf.run_cycle(
            now=NOW, main_db=self.main, room_db=self.room,
            call_model=must_not_call, forum_search=self._fake_forum,
        )
        self.assertEqual(result["status"], "budget_blocked")
        self.assertNotIn("error", result)

    def test_fresh_official_and_external_entries_are_scanned(self):
        c = sqlite3.connect(self.main)
        c.executemany(
            "INSERT INTO editorial_events VALUES(?,?,?,?,?,?,?,?,?,?)",
            [
                ("official:fresh", "official_update", "Обновление от 25.12.2026 — тестовый ивент",
                 "", "official_reference", 1, NOW - 100, NOW - 100, "",
                 json.dumps([{"url": "https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/1001"}])),
                ("official:stale", "official_update", "Обновление от 01.12.2026 — старый ивент",
                 "", "official_reference", 1, NOW - 100, NOW - 100, "",
                 json.dumps([{"url": "https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/1002"}])),
            ],
        )
        c.executemany(
            "INSERT INTO external_entries VALUES(?,?,?,?,?,?,?,?,?,?)",
            [
                ("arzhub_changes", "new", "Предметы · 2026-12-25 · Новые: 2",
                 "https://arzhub.top/items/changes/2026-12-25", NOW - 100, NOW - 90, 1, 0, "", ""),
                ("rutube", "old", "Старое видео про Arizona RP",
                 "https://rutube.ru/video/old/", NOW - 10000, NOW - 10000, 1, 0,
                 "2026-11-01T12:00:00", ""),
            ],
        )
        c.commit()
        c.close()

        main = nf._main(self.main)
        room = nf._room(self.room)
        try:
            scan = nf._ingest_leads(main, room, NOW)
            self.assertEqual(scan["official_fresh"], 1)
            self.assertEqual(scan["official_stale"], 1)
            self.assertEqual(scan["external_fresh"], 1)
            self.assertEqual(scan["external_stale"], 1)
            rows = room.execute(
                "SELECT source_kind,title,published_at FROM leads WHERE source_kind IN ('official','external')"
            ).fetchall()
            self.assertEqual({r["source_kind"] for r in rows}, {"official", "external"})
            self.assertEqual(scan["new_leads"], 4)
        finally:
            main.close()
            room.close()

    def test_local_search_reads_public_archive_and_external_titles(self):
        c = sqlite3.connect(self.main)
        c.execute(
            "INSERT INTO external_entries VALUES(?,?,?,?,?,?,?,?,?,?)",
            ("official_help", "old", "Зимняя лихорадка: официальное описание",
             "https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/1003",
             NOW - 1000, NOW - 1000, 1, 0, "", ""),
        )
        c.commit()
        c.close()
        main = nf._main(self.main)
        try:
            hits = nf._local_search(main, "Зимняя лихорадка", NOW, set())
        finally:
            main.close()
        self.assertTrue(any(h["url"] == "https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/1003"
                            for h in hits))
        self.assertTrue(any(h["source_kind"] == "telegram" for h in hits))

    def test_forum_search_drops_irrelevant_results(self):
        import player_portrait as pp

        rows = [
            {"thread_id": "777", "title": "Зимняя лихорадка на Arizona RP",
             "forum": "Новости", "create_date": NOW - 50, "answers_count": 2,
             "snippet": "Официальная акция Зимняя лихорадка для игроков.",
             "url": "https://forum.arizona-rp.com/threads/777/"},
            {"thread_id": "778", "title": "Случайная тема про лихорадку",
             "forum": "Флуд", "create_date": NOW - 20, "answers_count": 1,
             "snippet": "Лихорадка — это заболевание, а не событие.",
             "url": "https://forum.arizona-rp.com/threads/778/"},
        ]
        with mock.patch.object(pp, "_search_rows", return_value=rows):
            hits = nf._forum_search_live("Зимняя лихорадка", "")
        self.assertEqual([x["url"] for x in hits],
                         ["https://forum.arizona-rp.com/threads/777/"])

    def test_minor_discovery_defects_are_repaired_not_discarded(self):
        label_map = {
            "L1": {"lead_id": "tg:1", "text": "На Arizona RP стартовала Зимняя лихорадка."},
            "L2": {"lead_id": "tg:2", "text": "Игроки получили Lexus IS F и награды."},
        }
        answer = {
            "cases": [{
                "lead_ids": ["L1", "L2", "L1", "L99"],
                "topic": "",
                "angle": "",
                "importance": "urgent",
                "checks": [{
                    "tool": "forum_search",
                    "query": "совсем другой запрос",
                    "server": "неизвестный сервер",
                    "reason": "",
                }],
            }],
            "rejected": [{"lead_ids": ["L2", "L99"], "reason_code": "bogus", "reason": ""}],
        }
        cases, rejected = nf._validate_discovery(answer, label_map)
        self.assertEqual(len(cases), 1)
        self.assertEqual(cases[0]["lead_ids"], ["tg:1", "tg:2"])
        self.assertEqual(cases[0]["importance"], "medium")
        self.assertEqual(cases[0]["checks"][0]["tool"], "local_search")
        self.assertEqual(len(rejected), 0)


if __name__ == "__main__":
    unittest.main()
