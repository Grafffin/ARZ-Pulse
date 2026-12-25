import json, unittest
from cases.research.forum_case_packet import packet, report_from_bytes, evidence_lines

def case(tid,subject="Game_Player",server="Prescott",date=100,reason="Разбан",claimed="18 Дек 2026",prefix="Рассмотрено",reply="Снял бан, в прошлой жб вы не верно указали ник."):
    return {"stage":"case","scope_verified":True,"server":server,"thread_id":str(tid),"date":date,"closed":True,"prefix":prefix,
        "original":{"url":f"https://forum.arizona-rp.com/threads/{tid}/post-{tid}1","claimed_game_roles":{"subject":subject},
            "game_excerpts":[f"Ваш игровой ник {subject}",f"Причина наказания: {reason}",f"Дата выдачи наказания: {claimed}"]},
        "posts":[{"url":f"https://forum.arizona-rp.com/threads/{tid}/post-{tid}2","date":date+10,"game_excerpts":[reply]}],
        "reply_fetch_coverage":{"ids_seen":1,"selected":1,"fetched":1,"complete":True}}
def report(*cases, finished=200):
    return report_from_bytes(json.dumps({"status":"complete","finished":finished,"results":list(cases)}).encode())

class PacketTest(unittest.TestCase):
    def test_single_preserves_provenance(self):
        p=packet([report(case(12))],["12"])
        self.assertEqual(p["timeline"][1]["excerpts"],["Снял бан, в прошлой жб вы не верно указали ник."])
        self.assertFalse(p["timeline"][1]["execution_verified"])
        self.assertTrue(p["case_summaries"][0]["reply_coverage"]["complete_in_report"])
        self.assertFalse(p["publication_ready"])
    def test_related_not_verified(self):
        p=packet([report(case(12,claimed="8 Дек 2026"),case(13,date=120,claimed="9 Дек 2026"))],["13","12"])
        self.assertEqual(p["thread_ids"],["12","13"])
        self.assertEqual(p["conflicts"][0]["kind"],"claimed_sanction_dates_differ")
        self.assertFalse(p["same_sanction_verified"])
    def test_server_scope(self):
        with self.assertRaisesRegex(ValueError,"unestablished_game_scope"):
            packet([report(case(12),case(13,server="Space"))],["12","13"])
    def test_character_scope(self):
        with self.assertRaisesRegex(ValueError,"unestablished_game_scope"):
            packet([report(case(12),case(13,subject="Other_Player"))],["12","13"])
    def test_private_lines(self):
        self.assertEqual(evidence_lines(["Снял бан.","19 | Game_Player [244074] - ЧСП","Напишите в лс.","Возраст: 19, игра Arizona RP.","Мой Telegram @example","В игре мне 19 лет"]),["Снял бан."])
    def test_missing_case(self):
        with self.assertRaisesRegex(ValueError,"missing_cases"):
            packet([report(case(12))],["99"])
    def test_v2_coverage_unknown(self):
        c=case(12);c.pop("reply_fetch_coverage");c["reply_pages_complete"]=True
        p=packet([report(c)],["12"])
        self.assertIsNone(p["case_summaries"][0]["reply_coverage"]["complete_in_report"])
    def test_latest_observation(self):
        p=packet([report(case(12,prefix="Отказано"),finished=200),report(case(12,prefix="Наказание снято"),finished=300)],["12"])
        self.assertEqual(p["case_summaries"][0]["prefix_as_observed"],"Наказание снято")
        self.assertFalse(p["publication_ready"])
if __name__=="__main__":unittest.main()
