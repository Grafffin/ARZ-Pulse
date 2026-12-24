import hashlib
import unittest
from cases.decisions.candidate_v8 import compare,extract
from cases.decisions.collector_adapter import compare as v7

class V8(unittest.TestCase):
 def keys(self,t,role="reply_statement",visible=None):
    return {(f["kind"],f["value"]) for f in compare(t,t if visible is None else visible,role)["candidates"]}
 def test_grammar_coverage(self):
    for t,label in (
        ("Здравствуйте, ваша жалоба принята, ответ предоставлен.","complaint_accepted"),
        ("Добрый день, жалоба отклонена, ознакомьтесь с правилами.","complaint_rejected"),
        ("В удовлетворении жалобы отказано.","complaint_rejected"),
        ("Жалоба удовлетворена частично, рассмотрен первый довод.","complaint_partial"),
        ("Наказание остаётся в силе, доводы рассмотрены.","sanction_upheld"),
        ("Блокировка аккаунта была снята, можете продолжать игру.","sanction_revoked"),
        ("Срок наказания сокращён.","sanction_changed"),
        ("Жалоба оформлена неверно.","procedure_returned"),
        ("Переоформите жалобу по форме.","procedure_returned"),
        ("Нарушений в действиях администратора не выявлено.","no_violation_wording"),
        ("Администратор предоставил доказательства.","evidence_provided_wording"),
        ("Доказательства не предоставлены.","evidence_missing_wording"),
        ("Апелляция находится на рассмотрении.","appeal_review_wording"),
    ):
        with self.subTest(t=t):self.assertIn(("candidate_clause",label),self.keys(t))
 def test_sanction_grammar(self):
    for t,v in (("Мне был выдан бан на 7 дней за нарушение правил.","ban:7:days"),
                ("Игрок был заблокирован на 2 суток.","ban:2:days"),
                ("Мут выдан на 120 минут.","mute:120:minutes"),
                ("Меня заблокировали на 12 часов.","ban:12:hours")):
        self.assertIn(("candidate_sanction_duration",v),self.keys(t,"original_statement"),t)
 def test_negative_ambiguity(self):
    for t in ("Если жалоба принята.","Жалоба принята?","Ранее жалоба принята.","Он сказал, что жалоба отклонена.","Жалоба принята, но решение изменено.","Жалоба не принята.","Жалоба принятая к обсуждению.","Жалоба удовлетворена полностью или частично?","«Жалоба принята»","[quote]Жалоба принята[/quote]","Возможно, бан снят.","Думаю, наказание выдано верно.","Игрок не был заблокирован на 2 суток.","Меня заблокировали на 0 дней.","Закрыто.","Жалоба рассмотрена.","Отказано.","Жалоба принята, решение не окончательное."):
        with self.subTest(t=t):self.assertEqual(self.keys(t),set())
 def test_same_representation_not_independent(self):
    r=compare("Жалоба принята.","Жалоба отклонена.","reply_statement")
    self.assertEqual(r["candidates"],[]);self.assertEqual((r["raw_only"],r["visible_only"]),(1,1));self.assertFalse(r["authority_verified"])
 def test_conflicts(self):
    t="Жалоба принята. Жалоба отклонена."
    self.assertTrue(compare(t,t,"reply_statement")["conflict"])
 def test_correction_context_never_final(self):
    t="Жалоба принята. Решение изменено."
    r=compare(t,t,"reply_statement")
    self.assertTrue(r["correction_context"]);self.assertFalse(r["publication_ready"])
 def test_hash_offsets_no_raw(self):
    t="Здравствуйте, жалоба принята, посторонний произвольный текст."
    r=compare(t,t,"reply_statement");f=r["candidates"][0];a,b=f["text_span"]
    self.assertEqual(t[a:b],"жалоба принята");self.assertEqual(f["text_sha256"],hashlib.sha256(t[a:b].encode()).hexdigest())
    self.assertNotIn("произвольный текст",repr(r))
 def test_fixture_increase_is_not_real_accuracy(self):
    t="Здравствуйте, жалоба принята, ознакомьтесь с ответом."
    self.assertEqual(v7(t,t,"reply_statement")["facts"],[])
    self.assertTrue(compare(t,t,"reply_statement")["candidates"])
    self.assertFalse(compare(t,t,"reply_statement")["publication_ready"])
if __name__=="__main__":unittest.main()
