"""P10: expected behavior from Master Roadmap §8.2, before parser changes."""
import unittest

from cases.decisions import extract_decisions
from test_decisions import post, snap, support, get


class RoadmapSpeechGuards(unittest.TestCase):
    def result(self,text,role="reply_statement",visible=None,attested=False):
        p=post(text,name="reply000",role=role,visible=visible)
        if attested:
            e,a=support(p)
            return extract_decisions(snap(p,authority_evidence=[e],attestations=[a]))
        return extract_decisions(snap(p))

    def test_conditional_negation_request_and_report(self):
        for text in (
            "Если повторится, получит бан на 30 дней.",
            "В бане на 30 дней не нуждается.",
            "Бан будет снят после проверки.",
            "Снимите бан, мне обещали разбан.",
            "В ответе выше написали, что жалоба отклонена.",
            "Снят с должности, наказание не снято.",
            "У вас не бан, а блокировка чата.",
            "Цитата: «Жалоба принята.»",
        ):
            with self.subTest(text=text):
                out=self.result(text,attested=True)
                self.assertFalse(get(out,"decision"),text)
                self.assertFalse(get(out,"sanction"),text)

    def test_registration_not_final_decision(self):
        for text in ("Жалоба принята. Ждите ответа.","Ваша жалоба принята. Ожидайте рассмотрения.",
                     "Жалоба принята к рассмотрению."):
            with self.subTest(text=text):
                out=self.result(text,attested=True)
                self.assertFalse(any(c["value"]["outcome"] not in ("procedural","no_decision") for c in get(out,"decision")))
                self.assertFalse(any(c["state"]=="verified" for c in get(out,"decision")))

    def test_differing_context_must_not_promote_accepted(self):
        for raw,visible in (("Жалоба принята.","Жалоба принята. Ждите ответа."),("Жалоба принята. Ждите ответа.","Жалоба принята.")):
            out=self.result(raw,visible=visible,attested=True)
            self.assertFalse(any(c["value"]["outcome"]=="accepted" for c in get(out,"decision")))

    def test_no_aggregate_decision_for_separate_items(self):
        text="По первому пункту отказ, по второму одобрено."
        self.assertFalse(get(self.result(text,attested=True),"decision"))
        text="Жалоба закрыта по просьбе автора."
        self.assertFalse(any(c["value"]["outcome"] not in ("procedural","no_decision") for c in get(self.result(text,attested=True),"decision")))

    def test_classifier_role_and_subject_without_authority(self):
        from cases.decisions.speech_roles import classify_body
        examples=(
            ("Если повторится, получит бан на 30 дней.","conditional","sanction"),
            ("В бане на 30 дней не нуждается.","negated_measure","sanction"),
            ("Жалоба принята. Ждите ответа.","registration","complaint"),
            ("Выдано верно, но срок снижен до семи дней.","compound_change","sanction"),
            ("У вас не бан, а блокировка чата.","type_clarification","sanction"),
            ("Бан будет снят после проверки.","future_intent","sanction"),
            ("Снимите бан, мне обещали разбан.","request","sanction"),
            ("Снят с должности, наказание не снято.","staff_vs_sanction","mixed"),
            ("В ответе выше написали, что жалоба отклонена.","reported_speech","complaint"),
            ("По первому пункту отказ, по второму одобрено.","separate_item_results","complaint"),
            ("Жалоба закрыта по просьбе автора.","procedural_closure","complaint"),
        )
        for text,act,scope in examples:
            with self.subTest(text=text):
                result=classify_body(text,"reply_statement")
                hit=next(x for x in result["acts"] if x["act"]==act)
                self.assertEqual(hit["scope"],scope)
                start,end=hit["span"]
                self.assertTrue(text[start:end].strip())
                self.assertFalse(result["authority_verified"])
        self.assertEqual(classify_body("Жалоба принята.","original_statement")["role"],"original_statement")
        self.assertTrue(classify_body("Жалоба принята.","administrator")["block_final"])

    def test_actual_direct_reply_survives(self):
        out=self.result("Жалоба принята.",attested=True)
        claim,=get(out,"decision")
        self.assertEqual(claim["value"],{"scope":"complaint","outcome":"accepted"})
        self.assertEqual(claim["state"],"verified")


if __name__=="__main__":
    unittest.main()
