import gzip
import json
import os
import shutil
import sqlite3
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

import player_portrait as pp

NOW = 1_800_000_000


class PortraitTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(__file__).resolve().parent / ("_portrait_tmp_" + uuid.uuid4().hex)
        self.dir.mkdir()
        self.main = self.dir / "pulse.db"
        self.map_db = self.dir / "map.db"
        self.p_db = self.dir / "portraits.db"
        c = sqlite3.connect(self.main)
        c.executescript(
            """
            CREATE TABLE messages(chat INTEGER,id INTEGER,ts INTEGER,text TEXT,media INTEGER,PRIMARY KEY(chat,id));
            CREATE TABLE channel_info(peer INTEGER PRIMARY KEY,title TEXT,username TEXT,public_broadcast INTEGER DEFAULT 1);
            CREATE TABLE editorial_events(event_id TEXT PRIMARY KEY,scope TEXT,first_seen INTEGER);
            CREATE TABLE forum_details(thread_id TEXT PRIMARY KEY,source_id TEXT,title TEXT,updated INTEGER);
            CREATE TABLE external_sources(id TEXT PRIMARY KEY,label TEXT);
            CREATE TABLE forum_error_counts(stage TEXT,reason TEXT,count INTEGER,last_seen INTEGER);
            """
        )
        c.execute("INSERT INTO external_sources VALUES('forum.1','Жалобы на администрацию')")
        c.execute("INSERT INTO forum_details VALUES('100','forum.1','Жалоба на администратора Admin_Bad | Причина: бан',?)", (NOW - 500,))
        c.execute("INSERT INTO editorial_events VALUES('forum:100','Surprise',?)", (NOW - 1000,))
        c.execute("INSERT INTO channel_info VALUES(-1001,'Фарми и хвастайся','farm_arz',1)")
        c.execute(
            "INSERT INTO messages VALUES(-1001,55,?,?,0)",
            (
                NOW - 300,
                "Tester_Test на сервере Surprise купил дом. Фарми и хвастайся!",
            ),
        )
        c.commit()
        c.close()
        m = sqlite3.connect(self.map_db)
        m.executescript(
            """
            CREATE TABLE map_server(server INTEGER PRIMARY KEY,last_success INTEGER);
            CREATE TABLE map_object(server INTEGER,kind TEXT,game_no INTEGER,name TEXT,type_name TEXT,
                owner_nick TEXT,raw_status TEXT,changed_at INTEGER,present INTEGER);
            INSERT INTO map_server VALUES(10,0);
            INSERT INTO map_object VALUES(10,'house',42,'Дом 42','Дом','Tester_Test','owned',0,1);
            """,
        )
        m.execute("UPDATE map_server SET last_success=?", (NOW - 60,))
        m.commit()
        m.close()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_parse_and_social_links(self):
        text = (
            "Тип жалобы: Жалоба на администрацию\n"
            "Ваш игровой ник: [32]Tester_Test\n"
            "Игровой ник администратора: Admin_Bad\n"
            "Причина наказания: бан\n"
            "Суть жалобы: дали бан без причины\n"
            "Telegram: https://t.me/tester_tg\n"
            "Discord screenshot https://discord.com/channels/@me/123/456\n"
            "VK: https://vk.com/tester_test\n"
        )
        fields = pp.parse_first_post(text)
        self.assertEqual(fields["stated_game_nick"], "Tester_Test")
        self.assertEqual(fields["admin_nick"], "Admin_Bad")
        self.assertEqual(fields["punishment_reason"], "бан")
        social = pp.extract_social_links(text)
        self.assertEqual({x["host"] for x in social}, {"t.me", "vk.com"})

    def test_property_context_exact_server_and_nick(self):
        found = pp.property_context(self.map_db, "Surprise", "Tester_Test", NOW)
        self.assertEqual(found["status"], "ok")
        self.assertEqual(found["count"], 1)
        self.assertEqual(found["items"][0]["game_no"], 42)
        self.assertEqual(pp.property_context(self.map_db, "Phoenix", "Tester_Test", NOW)["count"], 0)
        self.assertEqual(
            pp.property_context(self.map_db, "Mobile 1", "Tester_Test", NOW)["status"],
            "unknown_server",
        )

    def test_social_links_only_public_shapes(self):
        text = " ".join(
            [
                "https://t.me/public_name",
                "https://t.me/+invitecode",
                "https://t.me/joinchat/invitecode",
                "https://t.me/c/123456/789",
                "https://vk.com/id123?z=tracking",
                "https://vk.com/im?sel=123",
                "https://discord.com/users/123456789012345678",
                "https://discord.com/channels/@me/123/456",
                "https://discord.com/channels/123/456",
                "https://discord.gg/invitecode",
                "https://user:pass@t.me/user_name",
            ]
        )
        urls = [item["url"] for item in pp.extract_social_links(text)]
        self.assertEqual(
            urls,
            [
                "https://t.me/public_name",
                "https://vk.com/id123",
                "https://discord.com/users/123456789012345678",
            ],
        )

    def test_build_portrait_from_public_api_and_local_context(self):
        text = (
            "Тип жалобы: Жалоба на администрацию\n"
            "Ваш игровой ник Tester_Test\n"
            "Игровой ник администратора: Admin_Bad\n"
            "Причина наказания: бан\n"
            "Суть жалобы: дали бан без причины\n"
            "Telegram: https://t.me/tester_tg\n"
        )
        thread = {
            "status": "success",
            "data": {
                "id": 100,
                "title": "Жалоба на администратора Admin_Bad | Причина: бан",
                "prefix": "Рассмотрено",
                "create_date": NOW - 1000,
                "thread_post_id": 999,
                "pages_count": 1,
                "is_closed": False,
                "url": "https://forum.arizona-rp.com/threads/100/",
                "text_content": text,
                "creator": {
                    "id": 123,
                    "username": "Tester_Test",
                    "url": "https://forum.arizona-rp.com/members/123/",
                    "roles": ["Пользователь"],
                    "messages_count": 12,
                    "reactions_count": 4,
                    "trophies_count": 7,
                    "activity": "на форуме",
                },
            },
        }
        author_rows = {
            "status": "success",
            "data": [
                {"thread_id": 100, "title": thread["data"]["title"], "forum": "Жалобы на администрацию",
                 "create_date": NOW - 1000, "answers_count": 1, "snippet": "Tester_Test", "url": thread["data"]["url"]},
                {"thread_id": 200, "title": "Вторая тема", "forum": "Жалобы на бандитов",
                 "create_date": NOW - 500, "answers_count": 2, "snippet": "Tester_Test",
                 "url": "https://forum.arizona-rp.com/threads/200/"},
            ],
        }
        message_rows = {
            "status": "success",
            "data": [
                {"thread_id": 200, "title": "Вторая тема", "forum": "Жалобы на бандитов",
                 "create_date": NOW - 500, "answers_count": 2,
                 "snippet": "Tester_Test: еще сообщение, Telegram https://t.me/tester_msg",
                 "url": "https://forum.arizona-rp.com/threads/200/"},
                {"thread_id": 300, "title": "Жалоба на игрока", "forum": "Жалобы на игроков",
                 "create_date": NOW - 100, "answers_count": 0,
                 "snippet": "Tester_Test *** Скрытый текст: закрытый фрагмент *** на сервере Surprise",
                 "url": "https://forum.arizona-rp.com/threads/300/"},
            ],
        }
        mention_rows = {
            "status": "success",
            "data": [
                {"thread_id": 300, "title": "Tester_Test x 20", "forum": "Жалобы на игроков",
                 "create_date": NOW - 100, "answers_count": 0,
                 "snippet": "Tester_Test на сервере Surprise ...",
                 "url": "https://forum.arizona-rp.com/threads/300/"},
                {"thread_id": 301, "title": "Другой сервер", "forum": "Жалобы на игроков",
                 "create_date": NOW - 90, "answers_count": 0,
                 "snippet": "Tester_Test на сервере Phoenix ...",
                 "url": "https://forum.arizona-rp.com/threads/301/"},
            ],
        }

        def fake_api(path, params=None):
            if path == "forum/thread/100":
                return thread
            if path == "forum/search/threads" and params and params.get("author"):
                if params.get("search_type") == "post":
                    return message_rows
                return author_rows
            if path == "forum/search/threads" and params and params.get("query") == "Tester_Test":
                return mention_rows
            raise AssertionError((path, params))

        portrait = pp.build_portrait(
            100, now=NOW, api_get=fake_api, main_db=self.main, portrait_db=self.p_db,
            map_db=self.map_db, archive_dir=self.dir,
        )
        self.assertEqual(portrait["case"]["server"], "Surprise")
        self.assertEqual(portrait["author"]["forum_username"], "Tester_Test")
        self.assertEqual(portrait["first_post"]["stated_game_nick"], "Tester_Test")
        self.assertEqual(len(portrait["other_topics"]), 1)
        self.assertEqual(len(portrait["author_messages"]), 2)
        self.assertEqual(portrait["author_messages_search"]["queries"], ["Tester_Test", "жалоба"])
        self.assertEqual(portrait["author_messages_search"]["status"], "ok")
        self.assertNotIn("закрытый фрагмент", portrait["author_messages"][1]["snippet"])
        self.assertEqual(len(portrait["forum_mentions"]), 1)
        self.assertEqual(portrait["forum_mentions"][0]["thread_id"], "300")
        self.assertEqual(portrait["property"]["count"], 1)
        self.assertEqual(portrait["tg_mentions"]["matched_count"], 1)
        self.assertEqual(portrait["social_links"][0]["host"], "t.me")
        self.assertTrue(any(x.get("origin") == "author_message" for x in portrait["social_links"]))
        self.assertTrue(any(x["kind"] == "map_snapshot" for x in portrait["sources"]))
        self.assertTrue(any(x["kind"] == "forum_search" and x.get("search_type") == "post"
                            for x in portrait["sources"]))
        self.assertEqual(pp.load_portrait(100, self.p_db)["author"]["forum_id"], 123)
        page = pp.render_html(portrait)
        self.assertIn("Tester_Test", page)
        self.assertIn("Жалоба на администратора Admin_Bad", page)
        self.assertIn("Совпали ник + сервер: <b>1</b>", page)
        self.assertIn("Оценка ситуации", page)
        self.assertIn("Публичные сообщения по фильтру автора", page)
        self.assertIn("Источники и охват", page)

    def test_tg_search_reads_archive_and_requires_server(self):
        conn = sqlite3.connect(self.main)
        conn.row_factory = sqlite3.Row
        archive = self.dir / "archive-1.jsonl.gz"
        with gzip.open(archive, "wt", encoding="utf-8") as f:
            f.write(json.dumps([-1001, 77, NOW - 5000,
                                "Tester_Test на сервере Surprise снова хвастается", 0]) + "\n")
            f.write(json.dumps([-1001, 78, NOW - 5001,
                                "Tester_Test просто упомянули", 0]) + "\n")
        result = pp.search_tg_mentions(conn, "Tester_Test", "Surprise", self.dir, NOW)
        conn.close()
        self.assertEqual(result["matched_count"], 2)
        self.assertEqual(result["nickname_only_count"], 1)
        self.assertEqual(result["matches"][0]["message_id"], 55)
        self.assertIn("url", result["matches"][0])

    def test_author_message_search_interleaves_two_queries(self):
        calls = []

        def fake_api(path, params=None):
            self.assertEqual(path, "forum/search/threads")
            self.assertEqual(params.get("author"), "Tester_Test")
            self.assertEqual(params.get("search_type"), "post")
            calls.append(params.get("query"))
            if params.get("query") == "Tester_Test":
                return {
                    "status": "success",
                    "data": [
                        {"thread_id": 1000 + i, "title": "Ник", "forum": "Раздел",
                         "create_date": NOW - i, "answers_count": 0,
                         "snippet": "Tester_Test сообщение " + str(i),
                         "url": "https://forum.arizona-rp.com/threads/" + str(1000 + i) + "/"}
                        for i in range(20)
                    ],
                }
            return {
                "status": "success",
                "data": [
                    {"thread_id": 2000, "title": "Жалоба", "forum": "Раздел",
                     "create_date": NOW, "answers_count": 0,
                     "snippet": "Tester_Test жалуется на администратора",
                     "url": "https://forum.arizona-rp.com/threads/2000/"},
                ],
            }

        result = pp.search_author_messages(fake_api, "Tester_Test", "Tester_Test")
        self.assertEqual(calls, ["Tester_Test", "жалоба"])
        self.assertTrue(result["limited"])
        self.assertEqual(len(result["items"]), 20)
        self.assertEqual(result["items"][1]["found_by_query"], "жалоба")

    def test_author_message_search_reports_failures(self):
        def always_fails(path, params=None):
            raise RuntimeError("API down")

        result = pp.search_author_messages(always_fails, "Tester_Test", "Tester_Test")
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["queries"], ["Tester_Test", "жалоба"])
        self.assertEqual(len(result["errors"]), 2)
        self.assertEqual(result["items"], [])

        def only_second_fails(path, params=None):
            if params.get("query") == "жалоба":
                raise RuntimeError("API down")
            return {"status": "success", "data": []}

        partial = pp.search_author_messages(only_second_fails, "Tester_Test", "Tester_Test")
        self.assertEqual(partial["status"], "partial")
        self.assertEqual(len(partial["errors"]), 1)

    def test_pending_threads_skip_fresh_attempts(self):
        self.assertEqual(pp.pending_threads(self.main, self.p_db, now=NOW), ["100"])
        pp._mark_attempt("100", NOW, False, "temporary", self.p_db)
        self.assertEqual(pp.pending_threads(self.main, self.p_db, now=NOW + 60), [])

    def test_public_text_strips_restricted_placeholder(self):
        value = pp._public_text(
            "Начало *** Скрытый текст: **только** для группы *** Конец", 200
        )
        self.assertEqual(value, "")
        for marker in ("[hide]секрет[/hide]", "[spoiler]секрет[/spoiler]",
                       "<spoiler>секрет</spoiler>", "<div class=\"bbCodeBlock--hidden\">секрет</div>",
                       "<div class=\"bbCodeSpoiler\">секрет</div>",
                       "<span class=\"spoiler\">секрет</span>",
                       "<div class=\"bbCodeBlock bbCodeBlock--spoiler\">секрет</div>"):
            self.assertEqual(pp._public_text("видно " + marker + " хвост", 200), "")
        known = pp._public_text(
            "Видно *** Скрытый текст: У Вас недостаточно прав для просмотра скрытого текста. "
            "Посетите тему на форуме! *** дальше", 200
        )
        self.assertIn("Видно", known)
        self.assertIn("дальше", known)
        self.assertNotIn("недостаточно", known)
        clipped = pp._public_text(
            "...Посетите тему на форуме! *** Дата: 2 Ноя 2026 Описание: обычный текст", 200
        )
        self.assertNotIn("***", clipped)
        self.assertNotIn("Посетите тему", clipped)
        self.assertIn("Дата: 2 Ноя 2026", clipped)
        cut_word = pp._public_text("Доказательства: *** Скрытый...", 200)
        self.assertEqual(cut_word, "")

    def test_multiline_complaint_fields_and_hidden_block(self):
        raw = (
            "Тип жалобы: Жалоба на администрацию\n\n"
            "Ваш игровой ник: [32]Tester_Test\n\n"
            "\t\t\t\tСкрытое содержимое могут видеть только пользователи групп(ы): Технический раздел\n\n\n"
            "Игровой ник администратора: Admin_Bad\n\n"
            "Причина наказания: нрп лавка\n"
            "Суть жалобы: [21:36:07] Вашу лавку удалили!\n"
            "[ Оповещение ] A: Admin_Bad[ID: 248] удалил вашу лавку №78. Причина: нрп лавка\n"
            "Хочу увидеть доказательства, где нрп лавка\n"
            "Скриншот выдачи наказания: -\n"
            "Скриншот при входе в игру: -\n"
            "Дата выдачи наказания: 18 Окт 2026\n"
            "Готов нести ответственность в случае обмана: Да\n"
        )
        clean = pp._strip_restricted(raw)
        self.assertNotIn("Скрытое содержимое", clean)
        self.assertIn("Хочу увидеть доказательства", clean)
        fields = pp.parse_first_post(clean)
        self.assertEqual(fields["stated_game_nick"], "Tester_Test")
        self.assertEqual(fields["admin_nick"], "Admin_Bad")
        self.assertEqual(fields["punishment_reason"], "нрп лавка")
        self.assertEqual(fields["punishment_date"], "18 Окт 2026")
        self.assertIn("Вашу лавку удалили", fields["complaint_summary"])
        self.assertIn("Хочу увидеть доказательства", fields["complaint_summary"])
        self.assertIn("Оповещение", fields["complaint_summary"])
        self.assertNotIn("Готов нести", fields["complaint_summary"])

    def _model_portrait(self):
        return {
            "case": {
                "thread_id": "100",
                "title": "Жалоба на администратора Admin_Bad | Причина: бан",
                "forum": "Жалобы на администрацию",
                "server": "Surprise",
            },
            "first_post": {
                "stated_game_nick": "Tester_Test",
                "admin_nick": "Admin_Bad",
                "punishment_reason": "бан",
                "complaint_summary": "Администратор выдал бан без объяснения причины.",
                "complaint_type": "Жалоба на администрацию",
            },
            "author": {"forum_username": "Tester_Test", "forum_id": 123},
            "property": {"status": "ok", "count": 0},
            "tg_mentions": {"matched_count": 0},
        }

    def test_assess_portrait_validates_model_and_records_cost(self):
        key_file = self.dir / "openrouter.key"
        key_file.write_text("test-key\n", encoding="ascii")
        captured = {}

        def fake_llm(body, key):
            captured["body"] = body
            answer = {
                "category": "funny",
                "summary": "Автор описывает ситуацию с баном как абсурдную.",
                "tone": "ironic",
                "confidence": "medium",
                "basis": ["Автор называет наказание неожиданным."],
                "caveats": ["Версия автора не проверена."],
            }
            usage = {"cost": "0.000123", "prompt_tokens": 1200, "completion_tokens": 150}
            return answer, usage, {"model": "test/model", "id": "r1"}

        analysis = pp.assess_portrait(
            self._model_portrait(), now=NOW, db_path=self.p_db,
            key_file=key_file, llm_call=fake_llm,
        )
        self.assertEqual(analysis["method"], "llm")
        self.assertEqual(analysis["editorial_category"], "funny")
        self.assertEqual(analysis["editorial_category_label"], "Смешная")
        self.assertEqual(analysis["tone_label"], "ироничный")
        self.assertEqual(analysis["model"], "test/model")
        self.assertEqual(
            analysis["situation_summary"],
            "По версии автора: Администратор выдал бан без объяснения причины.",
        )
        self.assertNotIn("абсурдную", analysis["situation_summary"])
        self.assertFalse(any("Автор называет" in x for x in analysis["basis"]))
        self.assertEqual(captured["body"]["model"], pp.ASSESSMENT_MODEL)
        self.assertEqual(captured["body"]["provider"]["data_collection"], "deny")
        self.assertEqual(
            captured["body"]["response_format"]["json_schema"]["name"],
            "arz_portrait_assessment",
        )
        self.assertEqual(
            set(captured["body"]["response_format"]["json_schema"]["schema"]["properties"]),
            {"category", "tone", "confidence"},
        )
        self.assertTrue(any("недоверенный" in x["content"] for x in captured["body"]["messages"]))
        c = sqlite3.connect(self.p_db)
        try:
            row = c.execute(
                "SELECT status,cost_micro,model FROM assessment_runs WHERE thread_id='100'"
            ).fetchone()
        finally:
            c.close()
        self.assertEqual(row, ("ok", 123, "test/model"))

    def test_assessment_budget_uses_rules_fallback_without_call(self):
        key_file = self.dir / "openrouter.key"
        key_file.write_text("test-key\n", encoding="ascii")
        c = sqlite3.connect(self.p_db)
        c.executescript(pp.PORTRAIT_SCHEMA)
        c.execute(
            """INSERT INTO assessment_runs(thread_id,attempted_at,status,model,cost_micro)
               VALUES('100',?, 'ok', 'test/model', ?)""",
            (NOW - 10, pp.ASSESSMENT_DAILY_CAP_MICRO),
        )
        c.commit()
        c.close()

        def must_not_call(body, key):
            raise AssertionError("LLM should not be called over budget")

        analysis = pp.assess_portrait(
            self._model_portrait(), now=NOW, db_path=self.p_db,
            key_file=key_file, llm_call=must_not_call,
        )
        self.assertEqual(analysis["method"], "rules")
        self.assertEqual(analysis["editorial_category"], "conflict")
        self.assertIn("лимит", analysis["note"])

    def test_invalid_model_answer_is_rejected(self):
        key_file = self.dir / "openrouter.key"
        key_file.write_text("test-key\n", encoding="ascii")

        def fake_llm(body, key):
            return (
                {"category": "funny", "summary": "коротко"},
                {"cost": "0.000010"},
                {"model": "test/model"},
            )

        analysis = pp.assess_portrait(
            self._model_portrait(), now=NOW, db_path=self.p_db,
            key_file=key_file, llm_call=fake_llm,
        )
        self.assertEqual(analysis["method"], "rules")
        self.assertEqual(analysis["editorial_category"], "conflict")
        c = sqlite3.connect(self.p_db)
        try:
            row = c.execute(
                "SELECT status,cost_micro FROM assessment_runs WHERE thread_id='100'"
            ).fetchone()
        finally:
            c.close()
        self.assertEqual(row, ("invalid", 10))

    def test_refresh_assessments_skips_existing_model_result(self):
        key_file = self.dir / "openrouter.key"
        key_file.write_text("test-key\n", encoding="ascii")
        portrait = self._model_portrait()
        portrait["built_at"] = NOW
        portrait["author"]["forum_username"] = "Tester_Test"
        portrait["analysis"] = {"method": "llm", "editorial_category": "funny"}
        pp.save_portrait(portrait, self.p_db)

        def must_not_call(body, key):
            raise AssertionError("existing model assessment should be skipped")

        result = pp.refresh_assessments(
            now=NOW, db_path=self.p_db, key_file=key_file, llm_call=must_not_call
        )
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(result["updated"], 0)

    def _valid_model_answer(self):
        return {
            "category": "funny",
            "summary": "Автор описывает ситуацию с баном как абсурдную.",
            "tone": "ironic",
            "confidence": "medium",
            "basis": ["Автор называет наказание неожиданным."],
            "caveats": ["Версия автора не проверена."],
        }

    def test_malformed_usage_and_labels_fall_back_safely(self):
        key_file = self.dir / "openrouter.key"
        key_file.write_text("test-key\n", encoding="ascii")

        def bad_usage(body, key):
            return self._valid_model_answer(), {"cost": {}}, {"model": "test/model"}

        analysis = pp.assess_portrait(
            self._model_portrait(), now=NOW, db_path=self.p_db,
            key_file=key_file, llm_call=bad_usage,
        )
        self.assertEqual(analysis["method"], "llm")
        c = sqlite3.connect(self.p_db)
        try:
            row = c.execute(
                "SELECT status,cost_micro FROM assessment_runs WHERE thread_id='100'"
            ).fetchone()
        finally:
            c.close()
        self.assertEqual(row, ("ok", pp.ASSESSMENT_RESERVE_MICRO))

        huge_db = self.dir / "huge.db"

        def huge_usage(body, key):
            return self._valid_model_answer(), {"cost": "1e999999999"}, {"model": "test/model"}

        huge = pp.assess_portrait(
            self._model_portrait(), now=NOW, db_path=huge_db,
            key_file=key_file, llm_call=huge_usage,
        )
        self.assertEqual(huge["method"], "llm")

        bad_labels_db = self.dir / "bad_labels.db"

        def bad_labels(body, key):
            answer = self._valid_model_answer()
            answer["tone"] = "not-a-tone"
            return answer, {"cost": "0.000010"}, {"model": "test/model"}

        bad = pp.assess_portrait(
            self._model_portrait(), now=NOW, db_path=bad_labels_db,
            key_file=key_file, llm_call=bad_labels,
        )
        self.assertEqual(bad["method"], "rules")
        c = sqlite3.connect(bad_labels_db)
        try:
            row = c.execute(
                "SELECT status,cost_micro FROM assessment_runs WHERE thread_id='100'"
            ).fetchone()
        finally:
            c.close()
        self.assertEqual(row, ("invalid", 10))

    def test_unknown_usage_after_error_keeps_reserve(self):
        key_file = self.dir / "openrouter.key"
        key_file.write_text("test-key\n", encoding="ascii")

        def timeout(body, key):
            raise TimeoutError("provider timeout")

        analysis = pp.assess_portrait(
            self._model_portrait(), now=NOW, db_path=self.p_db,
            key_file=key_file, llm_call=timeout,
        )
        self.assertEqual(analysis["method"], "rules")
        c = sqlite3.connect(self.p_db)
        try:
            row = c.execute(
                "SELECT status,cost_micro FROM assessment_runs WHERE thread_id='100'"
            ).fetchone()
        finally:
            c.close()
        self.assertEqual(row, ("error", pp.ASSESSMENT_RESERVE_MICRO))

    def test_record_write_failure_returns_rules(self):
        key_file = self.dir / "openrouter.key"
        key_file.write_text("test-key\n", encoding="ascii")

        def success(body, key):
            return (
                self._valid_model_answer(),
                {"cost": "0.000050"},
                {"model": "test/model"},
            )

        with mock.patch.object(pp, "_finish_assessment_run", return_value=False):
            analysis = pp.assess_portrait(
                self._model_portrait(), now=NOW, db_path=self.p_db,
                key_file=key_file, llm_call=success,
            )
        self.assertEqual(analysis["method"], "rules")
        self.assertIn("не сохранена", analysis["note"])
        c = sqlite3.connect(self.p_db)
        try:
            row = c.execute(
                "SELECT status,cost_micro FROM assessment_runs WHERE thread_id='100'"
            ).fetchone()
        finally:
            c.close()
        self.assertEqual(row, ("pending", pp.ASSESSMENT_RESERVE_MICRO))

    def test_atomic_budget_blocks_concurrent_call(self):
        key_file = self.dir / "openrouter.key"
        key_file.write_text("test-key\n", encoding="ascii")
        started = threading.Event()
        release = threading.Event()
        calls = []

        def slow_llm(body, key):
            calls.append(1)
            started.set()
            release.wait(5)
            return (
                self._valid_model_answer(),
                {"cost": "0.000100"},
                {"model": "test/model"},
            )

        results = {}

        def run(name):
            try:
                results[name] = pp.assess_portrait(
                    self._model_portrait(), now=NOW, db_path=self.p_db,
                    key_file=key_file, llm_call=slow_llm,
                )
            except BaseException as exc:
                results[name] = exc

        env = {
            "ARZPULSE_PORTRAIT_DAILY_MICRO": str(pp.ASSESSMENT_RESERVE_MICRO),
            "ARZPULSE_PORTRAIT_MAX_CALLS": "10",
        }
        with mock.patch.dict(os.environ, env):
            first = threading.Thread(target=run, args=("one",))
            first.start()
            self.assertTrue(started.wait(3))
            second = threading.Thread(target=run, args=("two",))
            second.start()
            second.join(5)
            release.set()
            first.join(5)
            self.assertFalse(first.is_alive())
            self.assertFalse(second.is_alive())
        self.assertEqual(len(calls), 1)
        self.assertEqual(sorted(
            value.get("method") if isinstance(value, dict) else type(value).__name__
            for value in results.values()
        ), ["llm", "rules"])
        self.assertIn("лимит", results["two"]["note"])

    def test_free_text_from_model_is_ignored(self):
        answer = self._valid_model_answer()
        answer["summary"] = "Аккаунт t.me/tester_tg — это аккаунт автора."
        answer["basis"] = ["Установлено, что автор виновен."]
        answer["caveats"] = ["Произвольный текст модели."]
        validated = pp._validate_llm_assessment(answer)
        self.assertEqual(set(validated), {"category", "tone", "confidence"})

        key_file = self.dir / "openrouter.key"
        key_file.write_text("test-key\n", encoding="ascii")

        def fake_llm(body, key):
            return answer, {"cost": "0.000050"}, {"model": "test/model"}

        analysis = pp.assess_portrait(
            self._model_portrait(), now=NOW, db_path=self.p_db,
            key_file=key_file, llm_call=fake_llm,
        )
        self.assertEqual(analysis["method"], "llm")
        self.assertEqual(
            analysis["situation_summary"],
            "По версии автора: Администратор выдал бан без объяснения причины.",
        )
        self.assertNotIn("t.me/tester_tg", analysis["situation_summary"])
        self.assertNotIn("Установлено", " ".join(analysis["basis"]))
        self.assertNotIn("Произвольный", " ".join(analysis["caveats"]))

    def test_failed_search_reuses_previous_evidence(self):
        previous = {
            "case": {"thread_id": "100", "title": "Жалоба"},
            "author": {"forum_username": "Tester_Test"},
            "other_topics": [
                {"thread_id": "201", "title": "Старая тема", "snippet": "Старый текст",
                 "url": "https://forum.arizona-rp.com/threads/201/"}
            ],
            "other_topics_limited": False,
            "author_messages": [
                {"thread_id": "202", "title": "Старое сообщение",
                 "snippet": "Старый фрагмент *** Скрытый текст: утечка ***",
                 "url": "https://forum.arizona-rp.com/threads/202/"}
            ],
            "author_messages_limited": False,
            "forum_mentions": [
                {"thread_id": "203", "title": "Старое упоминание", "snippet": "Старое",
                 "url": "https://forum.arizona-rp.com/threads/203/"}
            ],
            "forum_mentions_limited": False,
            "built_at": NOW - 3600,
            "analysis": {},
        }
        pp.save_portrait(previous, self.p_db)

        thread = {
            "status": "success",
            "data": {
                "id": 100,
                "title": "Жалоба на администратора Admin_Bad | Причина: бан",
                "create_date": NOW - 1000,
                "thread_post_id": 999,
                "text_content": (
                    "Тип жалобы: Жалоба на администрацию\n"
                    "Ваш игровой ник: Tester_Test\n"
                    "Игровой ник администратора: Admin_Bad\n"
                    "Причина наказания: бан\n"
                    "Суть жалобы: дали бан без причины"
                ),
                "creator": {"id": 123, "username": "Tester_Test"},
            },
        }

        def failing_searches(path, params=None):
            if path == "forum/thread/100":
                return thread
            raise RuntimeError("search rate limited")

        portrait = pp.build_portrait(
            100, now=NOW, api_get=failing_searches, main_db=self.main,
            portrait_db=self.p_db, map_db=self.map_db, archive_dir=self.dir,
            assess=False,
        )
        self.assertEqual(
            sorted(portrait["fallback_used"]),
            ["author_messages", "forum_mentions", "other_topics"],
        )
        self.assertEqual(portrait["other_topics"][0]["thread_id"], "201")
        self.assertEqual(portrait["author_messages"][0]["thread_id"], "202")
        self.assertNotIn("утечка", portrait["author_messages"][0]["snippet"])
        self.assertEqual(portrait["forum_mentions"][0]["thread_id"], "203")
        self.assertTrue(portrait["api_errors"])
        self.assertTrue(any("предыдущей версии" in x for x in portrait["limitations"]))


if __name__ == "__main__":
    unittest.main()
