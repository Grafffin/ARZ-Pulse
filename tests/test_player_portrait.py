import gzip
import json
import shutil
import sqlite3
import unittest
import uuid
from pathlib import Path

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
        self.assertEqual(len(portrait["forum_mentions"]), 1)
        self.assertEqual(portrait["forum_mentions"][0]["thread_id"], "300")
        self.assertEqual(portrait["property"]["count"], 1)
        self.assertEqual(portrait["tg_mentions"]["matched_count"], 1)
        self.assertEqual(portrait["social_links"][0]["host"], "t.me")
        self.assertEqual(pp.load_portrait(100, self.p_db)["author"]["forum_id"], 123)
        page = pp.render_html(portrait)
        self.assertIn("Tester_Test", page)
        self.assertIn("Жалоба на администратора Admin_Bad", page)
        self.assertIn("Совпали ник + сервер: <b>1</b>", page)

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

    def test_pending_threads_skip_fresh_attempts(self):
        self.assertEqual(pp.pending_threads(self.main, self.p_db, now=NOW), ["100"])
        pp._mark_attempt("100", NOW, False, "temporary", self.p_db)
        self.assertEqual(pp.pending_threads(self.main, self.p_db, now=NOW + 60), [])


if __name__ == "__main__":
    unittest.main()
