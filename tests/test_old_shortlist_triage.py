import unittest
from ops.old_shortlist_triage import evaluate,replay
def case(text):return {"source_kind":"verified_public_broadcast","source_statement_excerpt":text}
class Triage(unittest.TestCase):
    def test_ban_word_boundaries(self):
        for s in ("Часть сета для банды","Стрим с Сильвер Банни","Мутная вода"):
            self.assertNotIn("sanction",evaluate(case(s))["topics"])
        self.assertIn("sanction",evaluate(case("На Arizona RP заблокировали нарушителя"))["topics"])
    def test_footer(self):
        r=evaluate(case("1 место: 1 млрд $ + роль на 90 дней Мы в ВК | Предложить пост | Жалобы"))
        self.assertNotIn("complaint",r["topics"]);self.assertEqual(r["lane"],"context")
        self.assertEqual(evaluate(case("Серверы были выключены для обновления. Мы в ВК | Жалобы"))["reason"],"update_or_service_claim")
    def test_other_project(self):
        self.assertEqual(evaluate(case("Majestic RP запустили ивент"))["lane"],"separate")
        self.assertEqual(evaluate(case("На Arizona RP запустили ивент"))["lane"],"research")
    def test_dont_combine_property_and_update_cta(self):
        r=evaluate(case("Магазин продали за 1 млрд А кто хочет увидеть обновления раньше всех"))
        self.assertNotEqual(r["lane"],"research")
    def test_update_version(self):
        self.assertEqual(evaluate(case("Вышел launcher 0.7.0 — большое обновление для Arizona RP"))["reason"],"update_or_service_claim")
    def test_rule_and_request(self):
        self.assertEqual(evaluate(case("За нарушение будут банить на 7 дней. Ранее правило было иным."))["reason"],"rule_change_claim")
        self.assertEqual(evaluate(case("Напишите в следующем году больше жалоб"))["lane"],"hold")
    def test_related_pair_not_verified(self):
        a=dict(case("На сервере Space купили бизнес Аукцион контейнеров за 500 миллиардов"),url="a",published_ts=100000)
        b=dict(case("На Space продали аукцион контейнеров за пол триллиона"),url="b",published_ts=100100)
        other=dict(case("На Drake продали аукцион контейнеров за пол триллиона"),url="other",published_ts=100100)
        stale=dict(b,url="stale",published_ts=100100+86401)
        r=replay({"telegram_public":{"shortlist":[a,b,other,stale]}})
        self.assertEqual(len(r["related_leads"]),1)
        self.assertFalse(r["related_leads"][0]["corroborated"])
        self.assertEqual(r["related_leads"][0]["independence"],"unknown")
    def test_no_fact_or_private(self):
        d={"telegram_public":{"shortlist":[dict(case("На Space купили бизнес Аукцион контейнеров за 500 миллиардов"),url="public") ]}}
        self.assertFalse(replay(d)["cases"][0]["publication_ready"])
        self.assertEqual(evaluate({"source_kind":"private","source_statement_excerpt":"фиксы"})["lane"],"exclude")
if __name__=="__main__":unittest.main()
