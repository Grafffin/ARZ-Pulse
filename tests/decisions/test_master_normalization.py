"""P11 exact span/measure cases; no known identity inferred from text."""
import hashlib
import unittest

from cases.decisions import extract_decisions
from test_decisions import post, snap, get


class RoadmapNormalization(unittest.TestCase):
    def result(self,text,visible=None):
        return extract_decisions(snap(post(text,visible=visible)))

    def test_multiple_measures_and_exact_locators(self):
        text="Бан 3 д., мут 30 мин."
        result=self.result(text)
        measures={c["value"]["kind"]:c for c in get(result,"sanction")}
        self.assertEqual(set(measures),{"ban","mute"})
        for kind,n,unit,phrase in (("ban",3,"days","Бан 3 д."),("mute",30,"minutes","мут 30 мин.")):
            claim=measures[kind]
            self.assertEqual((claim["value"]["duration_value"],claim["value"]["duration_unit"]),(n,unit))
            self.assertEqual(claim["state"],"reported")
            e=next(x for x in result["evidence"] if x["id"] in claim["evidence_refs"])
            a,b=e["locator"]["start"],e["locator"]["end"]
            self.assertEqual(text[a:b],phrase)
            self.assertEqual(e["locator"]["digest"],hashlib.sha256(phrase.encode()).hexdigest())

    def test_rule_ids_are_strings(self):
        out=self.result("Пункт 2.10. Пункт 2.1.")
        self.assertEqual({x["value"]["rule_id"] for x in get(out,"rule")},{"2.10","2.1"})

    def test_disagreeing_duration_never_selected(self):
        out=self.result("Бан 3 д., мут 30 мин.","Бан 7 д., мут 30 мин.")
        self.assertFalse(any(c["value"]["kind"]=="ban" for c in get(out,"sanction")))
        self.assertTrue(any(x["field"]=="posts.representations" for x in out["missing"]))

    def test_list_with_another_actor_is_not_scoped(self):
        for text in ("Бан 3 д., другому игроку мут 30 мин.","Если повторится, бан 3 д., мут 30 мин.",
                     "Бан 3 д. не выдан, мут 30 мин."):
            with self.subTest(text=text):
                self.assertFalse(any(c["value"]["kind"]=="ban" for c in get(self.result(text),"sanction")))

    def test_compound_hint_preserves_both_as_unverified(self):
        from cases.decisions.normalization import compound_sanction_hint
        text="Выдано верно, но срок снижен до семи дней."
        h=compound_sanction_hint(text)
        self.assertEqual(h["signals"],["upheld","changed"])
        self.assertEqual((h["duration_value"],h["duration_unit"]),(7,"days"))
        self.assertIsNone(h["sanction_kind"])
        self.assertFalse(h["authority_verified"])
        self.assertIsNone(compound_sanction_hint("Если выдано верно, но срок снижен до семи дней."))


if __name__=="__main__":
    unittest.main()
