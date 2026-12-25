import unittest
from cases.research.forum_gateway_review import normalize, roles, durations, candidate_link
def case(tid,server="Tucson",subject="Game_Alias",closed=True,reply_lines=None):
    return {"stage":"case","thread_id":tid,"server":server,"scope_verified":True,"closed":closed,"prefix":"Отказано" if closed else None,
            "original":{"url":f"https://forum.arizona-rp.com/threads/{tid}/post-123","claimed_game_roles":{},"game_excerpts":[f"Ваш игровой ник {subject}","Причина наказания: JailBot","Я получил бан на 2000 дней."]},
            "posts":[] if reply_lines is None else [{"url":f"https://forum.arizona-rp.com/threads/{tid}/post-124","game_excerpts":reply_lines}]}
class Review(unittest.TestCase):
    def test_missing_colon_real_form_variant(self):
        x=normalize(case("117001"))
        self.assertEqual(x["game_roles"]["subject"],"Game_Alias")
        self.assertEqual(x["original_duration_claims"][0]["value"],2000)
    def test_conflicting_explicit_subjects(self):
        x=case("117002");x["original"]["claimed_game_roles"]={"subject":"Other_Alias"}
        out=normalize(x)
        self.assertNotIn("subject",out["game_roles"]);self.assertEqual(out["role_conflicts"],["subject"])
    def test_original_conditional_rule(self):
        r=durations(["Игрок Game_Alias получит Бан на 10 дней. По пункту правил:","5.10 Оскорбление родных. Наказание: Бан 10 дней → Бан на 30 дней при повторном нарушении в течение 60 дней."],"reply_statement")
        self.assertEqual([(x["kind"],x["value"]) for x in r],[("announced_or_reported_sanction",10),("rule_base",10),("rule_repeat",30),("repeat_window",60)])
    def test_reply_duration(self):
        r=durations(["Наказание: Бан 2000 дней."],"reply_statement")
        self.assertEqual(r[0]["kind"],"announced_or_reported_sanction")
    def test_empty_reply_not_absent(self):
        x=normalize(case("117003",closed=False,reply_lines=[]))
        self.assertEqual(x["status"],"wait_for_reply")
        self.assertEqual(x["reply_observations"][0]["body_state"],"no_extracted_game_excerpt")
    def test_same_server_same_game_subject_only_candidate(self):
        a,b=normalize(case("117001")),normalize(case("117002"))
        self.assertEqual(candidate_link(a,b)["link"],"same_game_character_topic_candidate")
        self.assertFalse(candidate_link(a,b)["same_sanction_verified"])
        self.assertEqual(candidate_link(a,normalize(case("117002",server="Space")))["link"],"not_established")
    def test_reject_wrong_scope(self):
        x=case("117003");x["original"]["url"]="https://forum.arizona-rp.com/threads/999999/post-123"
        self.assertEqual(normalize(x)["status"],"no_original")
if __name__=="__main__":unittest.main()
