import base64
import json
import os
import runpy
import tempfile
import threading
import types
import unittest
import urllib.request
from unittest.mock import patch
from editorial_ui.official_notice import parse_notice, read_official_notices
from editorial_ui.radar_render import official_notice_html

F = runpy.run_path("tests/test_workspace_radar_intake.py")
PEER = -1001234567890
HANDLE = "arizona_rpcom"
CAR = "Добавлен новый автомобиль «Fixture Racer»."
PROMO = "На сервере Drake объявлена акция «Зимний фестиваль»."

class OfficialNotice(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.m = F["f"]["fixture_app"](self.tmp.name)
        self.now = F["f"]["NOW"]
        with self.m.db() as c:
            F["source"](self.m,c,HANDLE,PEER,self.now)
            self.proof(c)
            F["message"](c,PEER,1,self.now,CAR)
            F["message"](c,PEER,2,self.now,PROMO)
    def tearDown(self):
        self.m.c.close()
        self.tmp.cleanup()
    def proof(self,c,alias=False):
        entity = types.SimpleNamespace(username="fixture_other" if alias else HANDLE,
              usernames=[types.SimpleNamespace(username=HANDLE,active=True)] if alias else [],broadcast=True)
        self.assertTrue(self.m.official_tg_observe(c,HANDLE,PEER,PEER,entity,self.now))
    def read(self,limit=200):
        with self.m.db() as c:
            c.execute("PRAGMA query_only=ON")
            c.execute("BEGIN")
            return read_official_notices(self.m,c,self.now,limit=limit)
    def test_G01_five_and_extra(self):
        cases=[(CAR,True),("Награда: автомобиль «Fixture Racer».",False),
               ("Не добавлен новый автомобиль «Fixture Racer».",False),
               ("Если добавлен новый автомобиль «Fixture Racer».",False),
               ("Слух: "+CAR,False),("«"+CAR+"»",False),
               (CAR+"\nПереслано из другого канала",False),
               ("Добавлен новый автомобиль «Name_Surname[123]».",False),
               ("В игру добавлен новый автомобиль «Fixture 900-X».",True)]
        for body,expected in cases:
            with self.subTest(body=body):
                p=parse_notice(body,{"Drake"})
                self.assertEqual(p is not None,expected)
                if p:self.assertEqual(p["rule_id"],"G01");self.assertIsNone(p["server"])
    def test_I01_five_and_extra(self):
        cases=[(PROMO,True),(PROMO.replace("Drake","Unknown"),False),
               (PROMO.replace("Drake","drake"),False),
               ("Возможно, "+PROMO,False),("На всех серверах объявлена акция «Зимний фестиваль».",False),
               ("На сервере Drake не объявлена акция «Зимний фестиваль».",False),
               (PROMO+"?",False),("На сервере Saint Rose объявлена акция «Зимний фестиваль».",True)]
        for body,expected in cases:
            with self.subTest(body=body):
                p=parse_notice(body,{"Drake","Saint Rose"})
                self.assertEqual(p is not None,expected)
                if p:self.assertEqual(p["rule_id"],"I01");self.assertIn("responsible_authority",p["missing"])
    def test_structured_vehicle_fields_and_no_implicit_availability(self):
        body=CAR+"\nКомплектация: спортивная\nДоступность: анонсирован\nСпособ получения: автосалон\nСервер: Drake"
        p=parse_notice(body,{"Drake"});self.assertEqual(p["missing"],[]);self.assertEqual(p["server"],"Drake")
        self.assertEqual(p["reported_fields"]["acquisition"],{"value":"dealership","line":4,"modality":"source_statement","verified":False})
        self.assertEqual(p["reported_fields"]["availability"]["value"],"announced")
        self.assertEqual(len(p["needs_verification"]),4);self.assertFalse(p["verified"])
        for bad in (body.replace("Drake","Unknown"),body.replace("анонсирован","возможно доступен"),body.replace("Сервер: Drake","Доступность: доступен"),body+"\nКомментарий"):
            self.assertIsNone(parse_notice(bad,{"Drake"}))
    def test_structured_promotion_deadline_and_form(self):
        body=PROMO+"\nОтветственные: администрация сервера\nДедлайн: 2026-12-26 20:00 UTC+04:00\nУчастие: игрокам от 15 уровня\nФорма заявки: https://forum.arizona-rp.com/threads/123/"
        p=parse_notice(body,{"Drake"});self.assertEqual(p["missing"],[])
        self.assertEqual(p["reported_fields"]["deadline"]["value"]["offset_minutes"],240)
        self.assertEqual(p["reported_fields"]["eligibility"]["value"],{"kind":"minimum_level_stated","level":15})
        self.assertFalse(p["reported_fields"]["responsible_authority"]["verified"])
        for bad in (body.replace("UTC+04:00",""),body.replace("12-26","02-30"),body.replace("UTC+04:00","UTC+15:00"),
                    body.replace("https://forum.arizona-rp.com","https://unrelated.invalid"),body.replace("администрация сервера","Nick_Name"),
                    body.replace("игрокам от 15 уровня","игрокам от 15 или 20 уровня")):
            self.assertIsNone(parse_notice(bad,{"Drake"}))
    def test_unresolved_pointers_not_events(self):
        with self.m.db() as c:
            F["message"](c,PEER,3,self.now,"Слух: новый автомобиль PRIVATE_UNKNOWN")
            F["message"](c,PEER,4,self.now,"Акция Drake? PRIVATE_UNKNOWN")
            F["message"](c,PEER,5,self.now,"Скоро новый автомобиль",deleted=1)
            F["message"](c,PEER,6,self.now,"Акция на всех серверах")
        d=self.read();self.assertEqual(d["matched"],2);self.assertEqual(d["unresolved_count"],2)
        self.assertEqual({x["url"] for x in d["unresolved"]},{"https://t.me/arizona_rpcom/3","https://t.me/arizona_rpcom/4"})
        self.assertFalse(any(x["verified"] for x in d["unresolved"]));self.assertNotIn("PRIVATE",repr(d))
        self.assertIn("Неоднозначные упоминания",official_notice_html(d))
    def test_structured_fields_on_actual_db_and_render(self):
        with self.m.db() as c:
            F["message"](c,PEER,3,self.now,PROMO+"\nДедлайн: 2026-12-26 20:00 UTC+04:00\nУчастие: всем игрокам\nФорма заявки: https://forum.arizona-rp.com/threads/123/")
        d=self.read();self.assertEqual(d["matched"],3);row=next(x for x in d["rows"] if x["url"].endswith("/3"))
        self.assertEqual(row["missing"],["responsible_authority"])
        html=official_notice_html(d)
        self.assertIn("26.12.2026 16:00 UTC",html);self.assertIn("всем игрокам",html)
        self.assertIn("Указанный адрес формы (не проверен)",html)
    def test_form_pointer_exact_listing_not_form_verification(self):
        target="https://forum.arizona-rp.com/threads/9000/"
        F["f"]["setup"](self.m,1,2)
        with self.m.db() as c:
            F["message"](c,PEER,3,self.now,PROMO+"\nФорма заявки: "+target)
        row=lambda:next(x for x in self.read()["rows"] if x["url"].endswith("/3"))
        r=row();self.assertEqual(r["form_context"]["local_state"],"exact_retained_listing")
        self.assertTrue(r["form_context"]["same_configured_server"]);self.assertFalse(r["form_context"]["form_verified"])
        self.assertEqual(len(r["research_tasks"]),4);self.assertFalse(any(t["executable"] for t in r["research_tasks"]))
        with self.m.db() as c:c.execute("UPDATE external_refs SET last_seen=? WHERE remote_id='9000'",(self.now-8*86400,))
        self.assertEqual(row()["form_context"]["local_state"],"stale_or_invalid_listing")
        with self.m.db() as c:
            c.execute("UPDATE external_refs SET last_seen=? WHERE remote_id='9000'",(self.now,))
            c.execute("UPDATE external_sources SET enabled=0 WHERE id='forum.3630'")
        self.assertEqual(row()["form_context"]["local_state"],"not_observed")
    def test_form_scope_conflict_and_no_fuzzy_match(self):
        target="https://forum.arizona-rp.com/threads/9000/"
        F["f"]["setup"](self.m,1,2)
        with self.m.db() as c:
            F["message"](c,PEER,3,self.now,PROMO.replace("Drake","Mesa")+"\nФорма заявки: "+target)
            F["message"](c,PEER,4,self.now,PROMO+"\nФорма заявки: https://forum.arizona-rp.com/threads/9001/")
        by={x["url"].rsplit("/",1)[1]:x for x in self.read()["rows"]}
        self.assertEqual(by["3"]["form_context"]["local_state"],"different_server")
        self.assertFalse(by["3"]["form_context"]["same_configured_server"])
        self.assertEqual(by["4"]["form_context"]["local_state"],"not_observed")
        self.assertTrue(all(not by[mid]["form_context"]["form_verified"] for mid in ("3","4")))
    def test_aggregate_current_texts_distinguished_from_all_posts(self):
        from editorial_ui.official_notice import aggregate_notice_preview
        with self.m.db() as c:
            F["message"](c,PEER,3,self.now,"Слух: новый автомобиль PRIVATE_UNKNOWN")
            F["message"](c,PEER,4,self.now,"Обычная публикация")
            F["message"](c,PEER,5,self.now,CAR,deleted=1)
            F["message"](c,PEER,6,self.now,"x"*16001)
        d=aggregate_notice_preview(self.read())
        self.assertEqual((d["examined"],d["eligible_current_texts"],d["matched"],d["unresolved"]),(6,4,2,1))
        self.assertEqual(d["matched_ratio"],.5)
        self.assertIsNone(d["confirmed_events"]);self.assertFalse(d["coverage_complete"])
        self.assertEqual(d["matched_rules"],{"G01":1,"I01":1})
        self.assertNotIn("Fixture",repr(d));self.assertNotIn("https://",repr(d))
        with self.m.db() as c:c.execute("DELETE FROM official_tg_identity")
        self.assertIsNone(aggregate_notice_preview(self.read())["matched"])
    def test_context_read_error_does_not_hide_notice(self):
        import sqlite3
        with self.m.db() as c:
            F["message"](c,PEER,3,self.now,PROMO+"\nФорма заявки: https://forum.arizona-rp.com/threads/123/")
        with patch("editorial_ui.official_notice.FormContext.lookup",side_effect=sqlite3.OperationalError("PRIVATE_DB_ERROR")):
            d=self.read();self.assertEqual(d["matched"],3)
            row=next(x for x in d["rows"] if x["url"].endswith("/3"))
            self.assertEqual(row["form_context"]["local_state"],"local_read_unavailable")
            self.assertNotIn("PRIVATE_DB_ERROR",repr(d))
    def test_explicit_correction_deadline_exact_old_scope(self):
        old=PROMO+"\nДедлайн: 2026-12-26 20:00 UTC+04:00"
        new=PROMO+"\nДедлайн: 2026-12-27 20:00 UTC+04:00"
        with self.m.db() as c:
            F["message"](c,PEER,10,self.now-100,old)
            F["message"](c,PEER,11,self.now,"Исправление к сообщению: https://t.me/arizona_rpcom/10\n"+new)
        d=self.read();self.assertEqual(d["correction_count"],1)
        r=d["correction_reviews"][0]
        self.assertEqual(r["old_url"],"https://t.me/arizona_rpcom/10")
        self.assertEqual(r["current_url"],"https://t.me/arizona_rpcom/11")
        self.assertEqual(r["changed_fields"][0]["field"],"deadline")
        self.assertEqual(r["changed_fields"][0]["current_value"]["utc"]-r["changed_fields"][0]["previous_value"]["utc"],86400)
        self.assertFalse(r["authority_verified"]);self.assertFalse(r["correction_verified"]);self.assertFalse(r["old_case_projection_changed"])
        self.assertNotIn(new,repr(d));self.assertNotIn(old,repr(d))
        self.assertIn("Явные уточнения",official_notice_html(d))
        self.assertNotIn("https://t.me/arizona_rpcom/11",{x["url"] for x in d["rows"]})
    def test_correction_abstains_on_wrong_scope_order_or_unknown(self):
        old=PROMO+"\nДедлайн: 2026-12-26 20:00 UTC+04:00"
        header="Исправление к сообщению: https://t.me/arizona_rpcom/10\n"
        with self.m.db() as c:
            F["message"](c,PEER,10,self.now-100,old)
            F["message"](c,PEER,11,self.now,header+old.replace("Drake","Mesa").replace("12-26","12-27"))
            F["message"](c,PEER,12,self.now,header+old.replace("20:00 UTC+04:00","16:00 UTC+00:00"))
            F["message"](c,PEER,13,self.now,header.replace("/10","/900")+old)
            F["message"](c,PEER,14,self.now,"Возможно "+header+old)
            F["message"](c,PEER,15,self.now-200,header+old.replace("12-26","12-27"))
        d=self.read();self.assertEqual(d["correction_count"],0)
        self.assertEqual(d["diagnostics"]["different_or_unestablished_subject"],1)
        self.assertEqual(d["diagnostics"]["no_comparable_changed_field"],1)
        self.assertEqual(d["diagnostics"]["target_unavailable"],1);self.assertEqual(d["diagnostics"]["target_not_earlier"],1)
        with self.m.db() as c:
            F["message"](c,PEER,16,self.now,header+old.replace("12-26","12-27"))
            c.execute("UPDATE message_lifecycle SET deleted=1 WHERE chat=? AND id=10",(PEER,))
        self.assertEqual(self.read()["correction_count"],0)
    def test_correction_cap_and_exact_statement_not_new_case(self):
        with self.m.db() as c:
            F["message"](c,PEER,10,self.now-100,PROMO+"\nДедлайн: 2026-12-26 20:00 UTC+04:00")
            for mid in range(20,35):
                F["message"](c,PEER,mid,self.now,"Уточнение к публикации: https://t.me/arizona_rpcom/10\n"+PROMO+"\nДедлайн: 2026-12-27 20:00 UTC+04:00")
        d=self.read();self.assertEqual(d["correction_count"],12);self.assertTrue(d["correction_lookup_limited"])
        self.assertEqual(d["diagnostics"]["correction_lookup_limit"],3);self.assertEqual(d["matched"],3)
    def test_correction_not_compare_target_edited_after_statement(self):
        old=PROMO+"\nДедлайн: 2026-12-26 20:00 UTC+04:00"
        with self.m.db() as c:
            F["message"](c,PEER,10,self.now-100,old,rev=2,edit=self.now-1)
            F["message"](c,PEER,11,self.now,"Исправление к сообщению: https://t.me/arizona_rpcom/10\n"+old.replace("12-26","12-27"))
        d=self.read();self.assertEqual(d["correction_count"],0)
        self.assertEqual(d["diagnostics"]["target_edited_after_correction"],1)
    def test_exact_pointers_no_proven_event(self):
        d=self.read();self.assertTrue(d["available"])
        by={x["rule_id"]:x for x in d["rows"]}
        self.assertEqual(set(by),{"G01","I01"});self.assertEqual(by["G01"]["url"],"https://t.me/arizona_rpcom/1")
        self.assertEqual(by["I01"]["server"],"Drake");self.assertEqual(by["I01"]["revision"],1)
        self.assertEqual(by["G01"]["label"],"Fixture Racer")
        for row in by.values():
            self.assertFalse(row["verified"]);self.assertFalse(row["authorship_verified"]);self.assertFalse(row["independent_confirmation"])
            self.assertFalse(row["publication_ready"])
        self.assertFalse(d["production_enabled"]);self.assertFalse(d["sample_complete"])
        self.assertNotIn(CAR,repr(d));self.assertNotIn(PROMO,repr(d));self.assertNotIn(str(PEER),repr(d))
    def test_lifecycle_and_stale(self):
        with self.m.db() as c:
            F["message"](c,PEER,3,self.now,CAR,deleted=1)
            F["message"](c,PEER,4,self.now,CAR,rev=None)
            F["message"](c,PEER,5,self.now,CAR,rev=2,edit=0)
            F["message"](c,PEER,6,self.now,CAR,rev=2,edit=self.now+1)
            F["message"](c,PEER,7,self.now-86401,CAR)
            F["message"](c,PEER,8,self.now,CAR,rev=2,edit=self.now-1)
            F["message"](c,PEER,9,self.now,CAR,rev=1,edit=self.now-20)
            c.execute("UPDATE messages SET text='PRIVATE_UNCLASSIFIED' WHERE chat=? AND id=1",(PEER,))
        d=self.read();self.assertEqual({x["url"].rsplit("/",1)[1] for x in d["rows"]},{"2","8"})
        self.assertEqual(d["diagnostics"]["withdrawn"],1);self.assertEqual(d["diagnostics"]["revision_unavailable"],4)
        self.assertNotIn("PRIVATE",repr(d))
    def test_legacy_and_expired_identity(self):
        with self.m.db() as c:c.execute("DELETE FROM official_tg_identity")
        self.assertFalse(self.read()["available"])
        with self.m.db() as c:
            self.proof(c);c.execute("UPDATE official_tg_identity SET observed=?",(self.now-901,))
        self.assertFalse(self.read()["available"]);self.assertIsNone(self.read()["matched"])
    def test_active_alias_and_wrong_peer(self):
        with self.m.db() as c:
            self.proof(c,alias=True);c.execute("UPDATE channel_info SET username='fixture_other' WHERE peer=?",(PEER,))
        d=self.read();self.assertEqual(d["matched"],2);self.assertEqual(d["rows"][0]["source_proof"],"active_alias")
        with self.m.db() as c:c.execute("UPDATE official_tg_identity SET peer=?",(PEER-1,))
        self.assertFalse(self.read()["available"])
    def test_removed_excluded_ambiguous(self):
        with self.m.db() as c:c.execute("UPDATE catalog SET payload=json_set(payload,'$.status','excluded') WHERE id=?",("tg:"+HANDLE,))
        self.assertFalse(self.read()["available"])
        with self.m.db() as c:
            c.execute("UPDATE catalog SET payload=json_set(payload,'$.status','active_verified') WHERE id=?",("tg:"+HANDLE,))
            c.execute("INSERT INTO removed_sources VALUES(?)",(HANDLE,))
        self.assertFalse(self.read()["available"])
        with self.m.db() as c:
            c.execute("DELETE FROM removed_sources")
            c.execute("INSERT INTO sources(name,peer,status,success) VALUES(?,?,?,?)",(HANDLE.upper(),PEER-1,"Опрос OK",self.now))
        self.assertFalse(self.read()["available"])
    def test_unrelated_source_and_collision(self):
        with self.m.db() as c:
            F["source"](self.m,c,"fixture_unrelated",PEER-1,self.now)
            F["message"](c,PEER-1,123,self.now,CAR)
        self.assertEqual(self.read()["matched"],2)
        with patch.object(self.m,"editorial_observed_tg_handles",return_value=[HANDLE,"fixture_alias"]),patch.object(self.m,"editorial_tg_public_peer",return_value=PEER):
            d=self.read();self.assertFalse(d["available"]);self.assertEqual(d["reason"],"official_source_selection_ambiguous_or_capped")
    def test_cap_and_display_limit(self):
        with self.m.db() as c:
            for mid in range(3,240):F["message"](c,PEER,mid,self.now,CAR)
        d=self.read();self.assertEqual(d["examined"],200);self.assertEqual(d["matched"],200)
        self.assertEqual(len(d["rows"]),20);self.assertTrue(d["scan_limited"]);self.assertTrue(d["display_limited"])
        d=self.read(1);self.assertEqual(d["examined"],1);self.assertTrue(d["scan_limited"])
    def test_actual_http_and_no_writes(self):
        m=self.m;server=m.ThreadingHTTPServer(("127.0.0.1",0),m.Panel)
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        url=f"http://127.0.0.1:{server.server_port}/editorial-workspace-v1?section=radar"
        auth="Basic "+base64.b64encode(b"admin:fixture-password").decode()
        def get(suffix=""):
            with urllib.request.urlopen(urllib.request.Request(url+suffix,headers={"Authorization":auth}),timeout=10) as r:
                return r.read().decode()
        with m.db() as c:before=c.total_changes;rows=c.execute("SELECT * FROM messages").fetchall()
        try:
            with patch.dict(os.environ,{"ARZPULSE_EDITORIAL_WORKSPACE":"local-db-fixture-v1"}):
                result=json.loads(get("&format=json"))["intake"]["official_notices"]
                self.assertEqual(result["matched"],2)
                html=get();self.assertIn("Официальные анонсы",html);self.assertIn("Fixture Racer",html)
                analytics=url.replace("section=radar","section=analytics")
                with urllib.request.urlopen(urllib.request.Request(analytics+"&format=json",headers={"Authorization":auth}),timeout=10) as r:
                    a=json.loads(r.read())
                # The public HTTP contract exposes the aggregate, never the notice title.
                a=a.get("observed_analytics",a.get("analytics",a))
                self.assertEqual(a["official_notice_preview"]["matched"],2)
                self.assertNotIn("Fixture Racer",repr(a["official_notice_preview"]))
                with urllib.request.urlopen(urllib.request.Request(analytics,headers={"Authorization":auth}),timeout=10) as r:
                    ah=r.read().decode()
                self.assertIn("Официальные анонсы · локальная выборка",ah)
                self.assertIn("https://t.me/arizona_rpcom/2",html);self.assertIn("Уточнить ответственного",html)
            with m.db() as c:
                self.assertEqual(c.execute("SELECT * FROM messages").fetchall(),rows)
                self.assertEqual(c.execute("SELECT count(*) FROM editorial_events").fetchone()[0],0)
        finally:server.shutdown();server.server_close();t.join()
    def test_no_snapshot(self):
        with self.m.db() as c:
            with self.assertRaisesRegex(ValueError,"read_only_snapshot"):read_official_notices(self.m,c,self.now)

if __name__=="__main__":unittest.main()
