import hashlib
import unittest
from cases.decisions.collector_adapter import compare,extract_mentions
class Adapter(unittest.TestCase):
 def facts(self,r):return {(x["kind"],x["value"]) for x in r["facts"]}
 def test_adds_verb_duration_reason_rule(self):
    text="Меня забанили на 7 дней за использование читов по пункту 3.1."
    r=compare(text,text,"original_statement")
    self.assertIn(("penalty_duration_mentioned","ban:7:days"),self.facts(r))
    self.assertIn(("penalty_game_reason_mentioned","использование читов"),self.facts(r))
    self.assertIn(("rule_reference_mentioned","3.1"),self.facts(r))
    self.assertFalse(r["authority_verified"])
    for f in r["facts"]:
        a,b=f["text_span"];self.assertEqual(f["text_sha256"],hashlib.sha256(text[a:b].encode()).hexdigest())
 def test_scope_and_authority(self):
    text="Блокировка аккаунта отменена."
    r=compare(text,text,"reply_statement");self.assertIn(("reply_decision_mentioned","sanction:revoked"),self.facts(r))
    self.assertIn(("original_decision_mentioned","sanction:revoked"),self.facts(compare(text,text,"original_statement")))
    self.assertFalse(r["publication_ready"])
 def test_ambiguous_closed_and_hypothetical(self):
    for t in ("Закрыто.","Если бан снят.","Жалоба принята?","«Жалоба принята»","Я считаю, что жалоба принята.","Апелляция будет рассмотрена."):
        self.assertEqual(compare(t,t,"reply_statement")["facts"],[],t)
 def test_mismatched_representations(self):
    r=compare("Жалоба принята.","Жалоба отклонена.","reply_statement")
    self.assertEqual(r["facts"],[]);self.assertEqual((r["raw_only"],r["visible_only"]),(1,1))
 def test_conflicting_and_partial(self):
    r=compare("Жалоба принята. Жалоба отклонена.","Жалоба принята. Жалоба отклонена.","reply_statement")
    self.assertTrue(r["conflicting_reply_mentions"])
    self.assertIn(("reply_decision_mentioned","complaint:partial"),self.facts(compare("Жалоба удовлетворена частично.","Жалоба удовлетворена частично.","reply_statement")))
 def test_appeal_and_permanent(self):
    r=compare("Прошу снять блокировку. Бан навсегда.","Прошу снять блокировку. Бан навсегда.","original_statement")
    self.assertIn(("appeal_state_mentioned","requested_or_unknown"),self.facts(r))
    self.assertIn(("penalty_permanent_mentioned","ban"),self.facts(r))
 def test_legacy_overlap(self):
    text="Бан на 7 дней."
    old={("penalty_duration_mentioned","ban:7:days"):(0,15,"x")}
    r=compare(text,text,"original_statement",old,old);self.assertEqual(r["legacy_agreed"],1);self.assertEqual(r["shadow_new"],1)
 def test_avoid_free_text(self):
    t="Меня забанили на 7 дней за произвольный неизвестный пользовательский текст."
    r=compare(t,t,"original_statement");self.assertIn(("penalty_duration_mentioned","ban:7:days"),self.facts(r))
    self.assertNotIn("пользовательский текст",repr(r))
if __name__=="__main__":unittest.main()
