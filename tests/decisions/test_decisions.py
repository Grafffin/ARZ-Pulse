"""Synthetic K1 acceptance tests. Run with PYTHONPATH=/tmp/arz-k1."""
import copy
import hashlib
import json
import pathlib
import unittest
from cases.decisions import extract_decisions

T = 1798092000
S = "pc:fixture"
SUB = "sub:affected"
UNKNOWN = {"utc": None, "precision": "unknown", "basis": "unknown"}


def hashstr(x):
    return hashlib.sha256(x.encode()).hexdigest()


def time(n):
    return dict(utc=n, precision="second", basis="explicit_utc")


def evidence(name="original", when=T, *, state="current", authority="unverified", refs=None):
    return dict(id="evd:" + name, provider="fixture", doc_key="fixture:" + name,
                revision_token=hashstr(name + ":rev1"),
                source_url="https://example.invalid/fixture/" + name,
                origin_group="fixture:publisher1", source_scope="synthetic_fixture",
                observed_at=when + 30, published_at=time(when), state=state,
                locator=dict(kind="document_reference", digest=hashstr(name), start=None, end=None, field=None),
                authority=authority, authority_refs=refs or [])


def post(body, name="original", role="original_statement", when=T, *, visible=None, subject=SUB, server=S, occurrence=True, **e_opts):
    p = dict(evidence=evidence(name, when, **e_opts), source_role=role,
             subject=subject, server_key=server, text=body, visible=body if visible is None else visible)
    if occurrence:
        p["occurred_at"] = time(when)
    return p


def snap(*posts, current_tokens=True, subject=SUB, authority_evidence=None, attestations=None):
    x = dict(server_key=S, mode="synthetic", as_of=T+10000, posts=list(posts))
    if subject is not None:
        x["subject"] = subject
    if current_tokens:
        x["current_tokens"] = {p["evidence"]["doc_key"]: p["evidence"]["revision_token"] for p in posts}
    if authority_evidence is not None:
        x["authority_evidence"] = authority_evidence
        if current_tokens:
            x["current_tokens"].update({e["doc_key"]: e["revision_token"] for e in authority_evidence})
    if attestations is not None:
        x["authority_attestations"] = attestations
    return x


def support(p, name="attested", when=T-100):
    e = evidence(name, when, authority="not_applicable")
    p["evidence"]["authority"] = "attested_at_event"
    p["evidence"]["authority_refs"] = [e["id"]]
    a = dict(decision_doc_key=p["evidence"]["doc_key"], decision_revision=p["evidence"]["revision_token"],
             subject=p["subject"], server_key=p["server_key"],
             occurred_at=p.get("occurred_at", UNKNOWN)["utc"], authority_refs=[e["id"]])
    return e, a


def get(out, predicate):
    return [c for c in out["claims"] if c["predicate"] == predicate]


class K1Tests(unittest.TestCase):
    def test_original_sanction_precise_reason_rule(self):
        p = post("Меня забанили на 30 дней за использование читов по п. 2.3.")
        out = extract_decisions(snap(p))
        sanction, = get(out, "sanction")
        self.assertEqual(sanction["value"], dict(kind="ban", duration_value=30, duration_unit="days", reason_game="использование читов"))
        self.assertEqual((sanction["modality"],sanction["state"]), ("allegation","reported"))
        rule, = get(out, "rule")
        self.assertEqual(rule["value"]["rule_id"], "2.3")
        self.assertIsNone(rule["value"]["version"])
        self.assertEqual(rule["value"]["comparison"], "not_checked")
        e = next(e for e in out["evidence"] if e["id"] in sanction["evidence_refs"])
        a,b = e["locator"]["start"],e["locator"]["end"]
        self.assertEqual(hashstr(p["text"][a:b]),e["locator"]["digest"])
        self.assertEqual(e["doc_key"],p["evidence"]["doc_key"])
        self.assertNotIn(p["text"],json.dumps(out,ensure_ascii=False))
        self.assertNotIn("text",out["evidence"][0]);self.assertNotIn("visible",out["evidence"][0])

    def test_variants(self):
        variants = [
            ("Я получил блокировку на 7 дней.", "ban", 7, "days"),
            ("Бан навсегда.", "ban", None, "permanent"),
            ("Игрок заблокирован бессрочно.", "ban", None, "permanent"),
            ("Мут на 15 минут.", "mute", 15, "minutes"),
            ("Посадили в деморган на 2 часа.", "jail", 2, "hours"),
            ("Выдали предупреждение.", "warn", None, None),
            ("Блокировка на 1 день.", "ban", 1, "days"),
            ("Суть жалобы: бан на 3 суток.", "ban", 3, "days"),
            ("Заявление: в игре заблокировали на 30 дней.", "ban", 30, "days"),
        ]
        for body,k,n,u in variants:
            with self.subTest(body=body):
                out = extract_decisions(snap(post(body)))
                c, = get(out,"sanction")
                self.assertEqual((c["value"]["kind"],c["value"]["duration_value"],c["value"]["duration_unit"]),(k,n,u))

    def test_reasons_are_allowlisted(self):
        out=extract_decisions(snap(post("Меня забанили на 7 дней за беспорядки в игровом городе.")))
        c,=get(out,"sanction"); self.assertIsNone(c["value"]["reason_game"])
        self.assertNotIn("беспорядки",json.dumps(out,ensure_ascii=False))
        self.assertTrue(any(x["field"]=="sanction.reason_game" for x in out["missing"]))

    def test_unverified_reply_reported_not_admin_decision(self):
        p=post("Наказание выдано верно.",name="reply000",role="reply_statement")
        out=extract_decisions(snap(p))
        d,=get(out,"decision"); self.assertEqual(d["value"],{"scope":"sanction","outcome":"upheld"})
        self.assertEqual(d["state"],"reported");self.assertEqual(d["modality"],"statement")
        p["author_title"]="главный администратор";p["thread_closed"]=True
        self.assertEqual(out,extract_decisions(snap(p)))

    def test_clear_attested_reply(self):
        p=post("Наказание выдано верно.",name="reply000",role="reply_statement")
        e,a=support(p)
        out=extract_decisions(snap(p,authority_evidence=[e],attestations=[a]))
        d,=get(out,"decision");self.assertEqual(d["state"],"verified")
        self.assertEqual(d["modality"],"decision")
        loc=next(x for x in out["evidence"] if x["id"] in d["evidence_refs"])
        self.assertEqual(loc["authority_refs"],[e["id"]])
        self.assertIn(e["id"],{x["id"] for x in out["evidence"]})

    def test_attestation_reject_mismatch_scope_time_revision_subject(self):
        changes=[dict(server_key="pc:other"),dict(occurred_at=T+1),dict(decision_revision=hashstr("other")),dict(subject="sub:other")]
        for change in changes:
            with self.subTest(change=change):
                p=post("Наказание выдано верно.",name="reply000",role="reply_statement")
                e,a=support(p);a.update(change)
                d,=get(extract_decisions(snap(p,authority_evidence=[e],attestations=[a])),"decision")
                self.assertEqual(d["state"],"reported")

    def test_current_roster_after_event_not_historical_proof(self):
        p=post("Наказание выдано верно.",name="reply000",role="reply_statement")
        e,a=support(p,when=T+300)
        d,=get(extract_decisions(snap(p,authority_evidence=[e],attestations=[a])),"decision")
        self.assertEqual(d["state"],"reported")

    def test_attestation_without_current_tokens_not_verified(self):
        p=post("Наказание выдано верно.",name="reply000",role="reply_statement")
        e,a=support(p)
        d,=get(extract_decisions(snap(p,current_tokens=False,authority_evidence=[e],attestations=[a])),"decision")
        self.assertEqual(d["state"],"reported")

    def test_authority_claimant_and_self_report_keep_reported(self):
        p=post("Наказание выдано верно.")
        e,a=support(p)
        d,=get(extract_decisions(snap(p,authority_evidence=[e],attestations=[a])),"decision")
        self.assertEqual(d["modality"],"allegation");self.assertEqual(d["state"],"reported")
        p=post("Меня забанили на 30 дней.",name="reply000",role="reply_statement")
        e,a=support(p)
        d,=get(extract_decisions(snap(p,authority_evidence=[e],attestations=[a])),"sanction")
        self.assertEqual(d["state"],"reported")

    def test_complaint_disposition_not_sanction_revocation(self):
        cases=[("Жалоба принята.","accepted"),("Жалоба отклонена.","rejected"),
               ("Жалоба удовлетворена частично.","partial"),
               ("Жалоба не принята к рассмотрению из-за оформления.","procedural"),
               ("В разбане отказано.","rejected"),
               ("Тема рассмотрена без вынесения решения.","no_decision")]
        for body,expected in cases:
            with self.subTest(body=body):
                d,=get(extract_decisions(snap(post(body,role="reply_statement"))),"decision")
                self.assertEqual(d["value"],{"outcome":expected,"scope":"complaint"})

    def test_appeals(self):
        for body,expected in [
            ("Я подал апелляцию.","filed"),("Апелляция получена.","acknowledged"),
            ("Апелляция рассматривается.","reviewing"),("Апелляция рассмотрена.","resolved"),
            ("Я отозвал апелляцию.","withdrawn")]:
            with self.subTest(body=body):
                a,=get(extract_decisions(snap(post(body,role="appeal_statement"))),"appeal")
                self.assertEqual(a["value"]["state"],expected)
                self.assertEqual(a["state"],"reported")
                self.assertIsNone(a["value"]["case_link"])

    def test_explicit_appeal_request_is_not_filed(self):
        a,=get(extract_decisions(snap(post("Прошу пересмотреть блокировку."))),"appeal")
        self.assertEqual(a["state"],"reported")
        self.assertEqual(a["value"]["state"],"unknown")
        self.assertFalse(extract_decisions(snap(post("Прошу, если возможно, пересмотреть блокировку.")))["claims"])

    def test_no_decision_on_closed_ambiguous_or_indirect(self):
        cases=["Закрыто.","Рассмотрено.","Одобрено.","Отказано.","Наказание выдано ошибочно.",
               "Наказание не снято.","Бан снят?","Если бан снят.","Бан будет снят.",
               "Бан на 30 дней?","Якобы бан на 30 дней.","Предположительно бан на 30 дней.",
               "Ранее наказание отменено.","Администратор наказан.","Игрок получил выговор.",
               "Бан снят или изменен.","Он сказал: «Бан снят».", "«\nБан снят.\n»",
               "Цитата:\nБан снят.","[quote]Бан снят.[/quote]","Пример:\nБан снят.",
               "Бан не на 30 дней.","Бан на 30 дней, но отменен.","Меня банят.","Бан."]
        for body in cases:
            with self.subTest(body=body):
                out=extract_decisions(snap(post(body,role="reply_statement")))
                self.assertFalse(out["claims"])

    def test_paired_visible_exact_and_whitespace(self):
        p=post("  Бан на 30 дней. ",visible="\nбан   на 30 дней\n")
        out=extract_decisions(snap(p));self.assertEqual(len(get(out,"sanction")),1)
        p=post("Бан на 30 дней.",visible="Бан на 3 дня.")
        out=extract_decisions(snap(p));self.assertFalse(out["claims"])
        self.assertTrue(any(x["field"]=="posts.representations" for x in out["missing"]))
        p=post("Он сказал: «Бан снят».",visible="Бан снят.")
        self.assertFalse(extract_decisions(snap(p))["claims"])

    def test_quote_and_direct_spans_separate(self):
        p=post("«Бан снят».\nНаказание оставлено в силе.",visible="Наказание оставлено в силе.",role="reply_statement")
        out=extract_decisions(snap(p))
        d,=get(out,"decision");self.assertEqual(d["value"]["outcome"],"upheld")

    def test_no_guessed_time(self):
        p=post("Меня забанили на 30 дней.",occurrence=False)
        c,=get(extract_decisions(snap(p)),"sanction")
        self.assertEqual(c["occurred_at"],UNKNOWN)
        p["occurred_at"]=time(T+1)
        self.assertFalse(extract_decisions(snap(p))["claims"])

    def test_stale_withdrawn_unavailable_and_revision_mismatch(self):
        for state in ("historical","withdrawn","unavailable"):
            with self.subTest(state=state):
                p=post("Бан снят.",role="reply_statement",state=state)
                self.assertFalse(extract_decisions(snap(p))["claims"])
        p=post("Бан снят.",role="reply_statement")
        x=snap(p);x["current_tokens"][p["evidence"]["doc_key"]]=hashstr("new")
        self.assertFalse(extract_decisions(x)["claims"])

    def test_scope_subject_mismatch(self):
        p=post("Бан на 30 дней.",server="pc:other")
        self.assertFalse(extract_decisions(snap(p))["claims"])
        p=post("Бан на 30 дней.",subject="sub:other")
        self.assertFalse(extract_decisions(snap(p))["claims"])
        p1=post("Бан на 30 дней.")
        p2=post("Бан на 7 дней.",name="otherreply",subject="sub:other")
        self.assertFalse(extract_decisions(snap(p1,p2,subject=None))["claims"])

    def test_conflicting_temporal_statements_not_latest_wins(self):
        p=post("Наказание выдано верно.",name="reply000",role="reply_statement")
        q=post("Бан снят.",name="reply001",role="reply_statement",when=T+600)
        out=extract_decisions(snap(p,q))
        self.assertEqual({c["state"] for c in get(out,"decision")},{"reported"})
        self.assertEqual([x["state"] for x in out["conflicts"]],["unresolved"])
        self.assertTrue(all(not c["supersedes"] for c in get(out,"decision")))

    def test_verified_correction_requires_exact_link(self):
        p=post("Наказание выдано верно.",name="reply000",role="reply_statement")
        q=post("Бан снят.",name="reply001",role="reply_statement",when=T+600)
        ep,ap=support(p,"proof000");eq,aq=support(q,"proof001")
        out=extract_decisions(snap(p,q,authority_evidence=[ep,eq],attestations=[ap,aq]))
        self.assertEqual({c["state"] for c in get(out,"decision")},{"disputed"})
        q["correction_of"]=[{"doc_key":p["evidence"]["doc_key"],"revision_token":p["evidence"]["revision_token"]}]
        self.assertEqual(extract_decisions(snap(p,q,authority_evidence=[ep,eq],attestations=[ap,aq]))["conflicts"][0]["state"],"unresolved")
        q["text"] += "\nИсправление к сообщению: " + p["evidence"]["source_url"]
        q["visible"] = q["text"]
        out=extract_decisions(snap(p,q,authority_evidence=[ep,eq],attestations=[ap,aq]))
        a,b=get(out,"decision")
        self.assertEqual(a["state"],"superseded");self.assertEqual(b["state"],"verified")
        self.assertEqual(b["supersedes"],[a["id"]])
        self.assertEqual(out["conflicts"][0]["state"],"resolved")
        q["correction_of"][0]["revision_token"]=hashstr("stale")
        self.assertEqual(extract_decisions(snap(p,q,authority_evidence=[ep,eq],attestations=[ap,aq]))["conflicts"][0]["state"],"unresolved")

    def test_duration_conflict(self):
        p=post("Бан на 30 дней.")
        q=post("Бан на 10 дней.",name="otherreply",role="reply_statement")
        out=extract_decisions(snap(p,q))
        self.assertEqual(out["conflicts"][0]["kind"],"duration")
        self.assertEqual(out["conflicts"][0]["state"],"unresolved")

    def test_dedup_and_revision_collision(self):
        p=post("Бан на 30 дней.")
        self.assertEqual(extract_decisions(snap(p)),extract_decisions(snap(p,copy.deepcopy(p))))
        q=copy.deepcopy(p);q["text"]=q["visible"]="Бан на 10 дней."
        self.assertFalse(extract_decisions(snap(p,q))["claims"])
        q=post("Бан снят.",name="reply000",role="reply_statement",when=T+50)
        self.assertEqual(extract_decisions(snap(p,q)),extract_decisions(snap(q,p)))

    def test_fixture_as_live_disallowed(self):
        x=snap(post("Бан на 30 дней."));x["mode"]="live"
        self.assertFalse(extract_decisions(x)["claims"])

    def test_invalid_locator_digest(self):
        p=post("Бан на 30 дней.")
        p["evidence"]["locator"]=dict(kind="text_span",digest=hashstr("other"),start=0,end=5,field="text_content")
        self.assertFalse(extract_decisions(snap(p))["claims"])

    def test_no_private_text_carried(self):
        p=post("Меня забанили на 30 дней за телeфон без согласия.\nexample@example.invalid")
        out=extract_decisions(snap(p))
        self.assertNotIn("example@",json.dumps(out))
        self.assertNotIn("тел",json.dumps(out,ensure_ascii=False))

    def test_bounded_input_cannot_hide_late_correction(self):
        p=post("Бан на 30 дней.")
        out=extract_decisions(snap(*([p]*51)))
        self.assertFalse(out["claims"])
        self.assertTrue(any(x["reason"]=="insufficient_sample" for x in out["missing"]))

    def test_case_schema_fragment(self):
        import jsonschema
        contract=pathlib.Path(__file__).resolve().parents[2] / "contracts"
        if not contract.is_dir():
            contract=pathlib.Path(__file__).resolve().parents[3] / "arz-k0" / "contracts"
        # Shared snapshot is optional during isolated review; integration
        # checks the pinned schema when available.
        if not (contract/"case_v1.schema.json").is_file():
            self.skipTest("pinned contract not available")
        schema=json.loads((contract/"case_v1.schema.json").read_text())
        example=json.loads((contract/"case_v1.synthetic.json").read_text())
        p=post("Меня забанили на 30 дней по п. 2.3.")
        q=post("Наказание оставлено в силе.",name="reply000",role="reply_statement",when=T+120)
        r=post("Апелляция подана.",name="appeal000",role="appeal_statement",when=T+300)
        out=extract_decisions(snap(p,q,r))
        example.update(out)
        # Merge anchor refs only for root integration; CaseV1 fragment itself
        # includes claim-specific exact source locators.
        example["evidence"] += [p["evidence"]]
        jsonschema.Draft202012Validator(schema).validate(example)
        evidence_ids={x["id"] for x in out["evidence"]}
        self.assertTrue(all(set(c["evidence_refs"])<=evidence_ids for c in out["claims"]))

if __name__=="__main__":
    unittest.main()
