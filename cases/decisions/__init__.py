"""CaseV1 K1: conservative, pure extraction of game-forum statements.

No network, database, raw-body retention or identity discovery. The caller is
responsible for supplying a case-scoped subject and authorized current
snapshot. A matching sentence in text and visible HTML is one source, not
independent corroboration. See README.md for the input/proof contract.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from collections import defaultdict
from bisect import bisect_left
from urllib.parse import urlsplit

UNKNOWN_TIME = {"utc": None, "precision": "unknown", "basis": "unknown"}
MAX_BODY = 64000
MAX_POSTS = 50
MAX_CLAIMS = 100
MAX_EVIDENCE = 180
MAX_TIME = 4102444800
SOURCE_ROLES = {"original_statement", "reply_statement", "appeal_statement"}
HEX = re.compile(r"[a-f0-9]{64}\Z")
DOC = re.compile(r"[a-z][a-z0-9_.:-]{2,95}\Z")
EID = re.compile(r"evd:[a-z0-9_-]{3,64}\Z")
SUBJECT = re.compile(r"sub:[a-z0-9_-]{3,64}\Z")
PII = re.compile(r"(?:\b(?:https?://|www\.)[^\s]+|\b\S+@\S+|@\w+|\b(?:телефон|паспорт|адрес проживания|реальное имя|настоящее имя)\b)", re.I)
UNSAFE = re.compile(
    r"\b(?:если|возможно|вероятно|предположительно|предполагаю|думаю|считаю|кажется|"
    r"якобы|будет|будут|могут|может|мог|могла|должен|должна|должны|"
    r"хочу|прошу|почему|цитата|написал[аи]?|сказал[аи]?|сообщил[аи]?|"
    r"говорил[аи]?|ранее|прежде|первоначально|впоследствии|раньше)\b"
)
REPORTED_HEADING = re.compile(r"(?i)\b(?:сказал[аи]?|написал[аи]?|цитат[ауы]|сообщил[аи]?|ответил[аи]?|вопрос|пример|шаблон)\b[^:\n]{0,80}:")
REQUEST_APPEAL = re.compile(r"прошу\s+(?:пересмотреть\s+(?:блокировку|бан|наказание)|снять\s+(?:блокировку|бан|наказание)|разбанить(?:\s+меня)?)\Z")
RULE = r"(?:пункт(?:а|у|ом|е)?|п\.)\s*(?:правил\s+)?([1-9]\d{0,2}(?:\.\d{1,3}){1,3})(?![\w.])"
RULE_RX = re.compile(r"(?<!\w)" + RULE)
KIND_NOUN = r"(?:бан(?:а)?|блокировк[ауеи]|мут(?:а)?|деморган(?:а)?|предупреждени[ея]|варн(?:а)?)"
VERB = r"(?:забанили|заблокировали|замутили|посадили\s+в\s+деморган|выдали\s+предупреждение|выдали\s+варн)"
PAST = r"(?:забанен[ао]?|заблокирован[ао]?|замутен[ао]?|предупрежден[ао]?)"
DURATION = re.compile(r"^(?:на\s+)?(?P<n>[1-9]\d{0,5})\s*(?P<u>минут(?:а|ы|у)?|мин\.?|час(?:а|ов)?|день|дня|дней|сутки|суток|сут\.?)(?=\s|$)")
PERMANENT = re.compile(r"^(?:на\s+)?(?:навсегда|пожизненно|бессрочно|бессрочная|бессрочный)(?=\s|$)")
# Normalized labels only for small, explicit game-specific terms. Unknown
# reasons never become arbitrary free text in a CaseV1 record.
REASONS = (
    (r"использование\s+читов|читы|чит(?:ов)?", "использование читов"),
    (r"оскорбление\s+игрока|оскорбления\s+игроков|оскорбление", "оскорбление"),
    (r"нарушение\s+правил\s+игры|нарушение\s+правил", "нарушение правил игры"),
    (r"флуд", "флуд"),
    (r"дм|deathmatch", "DM"),
    (r"рк|revenge\s+kill", "RK"),
    (r"мг|metagaming", "MG"),
    (r"пг|powergaming", "PG"),
    (r"нрп|non\s*rp|nonrp", "NonRP"),
    (r"помеха\s+игровому\s+процессу", "помеха игровому процессу"),
    (r"использование\s+багов|багоюз", "использование багов"),
)
DECISIONS = (
    (r"(?:ваша |данная )?жалоб[ау]\s+(?:принята|одобрена|удовлетворена|удовлетворяю)\s+частично", "partial", "complaint"),
    (r"(?:ваша |данная )?жалоба\s+(?:не принята к рассмотрению(?: из-за оформления)?|возвращена на (?:дооформление|доработку))", "procedural", "complaint"),
    (r"(?:ваша |данная )?жалоба\s+(?:принята|одобрена|удовлетворена)|по (?:вашей )?(?:жалобе|обращению) принято положительное решение", "accepted", "complaint"),
    (r"(?:ваша |данная )?жалоба\s+(?:отклонена|оставлена без удовлетворения)|по (?:вашей )?(?:жалобе|обращению) принято отрицательное решение", "rejected", "complaint"),
    (r"в\s+(?:жалобе|разбане|апелляции|пересмотре|удовлетворении (?:жалобы|обращения))\s+отказано", "rejected", "complaint"),
    (r"(?:наказание|блокировка|бан)\s+(?:выдан[ао]? (?:верно|корректно|правомерно|по правилам|согласно правилам)|(?:остается|оставлен[ао]?) в силе)", "upheld", "sanction"),
    (r"(?:наказание|блокировка(?: аккаунта)?|бан)\s+(?:снят[ао]?|отменен[ао]?|аннулирован[ао]?)|(?:игрок|аккаунт) разблокирован", "revoked", "sanction"),
    (r"(?:наказание|блокировка|бан)\s+(?:изменен[ао]?|пересмотрен[ао]?)|срок наказания изменен", "changed", "sanction"),
    (r"тема рассмотрена без вынесения решения", "no_decision", "complaint"),
)
APPEALS = (
    (r"(?:я\s+)?подал[аи]?\s+(?:апелляцию|жалобу на (?:бан|блокировку|наказание))|апелляция подана", "filed"),
    (r"апелляция\s+(?:получена|зарегистрирована|принята к рассмотрению)|ваша апелляция получена", "acknowledged"),
    (r"апелляция\s+(?:рассматривается|на рассмотрении|находится на рассмотрении)", "reviewing"),
    (r"апелляция рассмотрена|по апелляции принято решение", "resolved"),
    (r"(?:я\s+)?отозвал[аи]?\s+апелляцию|апелляция отозвана", "withdrawn"),
)


def _hash(value):
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _match(rx, val):
    return isinstance(val, str) and rx.fullmatch(val) is not None


def _time(value, as_of):
    if not isinstance(value, dict) or set(value) != set(UNKNOWN_TIME):
        return None
    if value == UNKNOWN_TIME:
        return copy.deepcopy(value)
    utc = value["utc"]
    if type(utc) is not int or not 0 <= utc <= min(MAX_TIME, as_of):
        return None
    if value["precision"] not in ("second", "day", "month"):
        return None
    if value["basis"] not in ("explicit_utc", "explicit_zone", "documented_zone"):
        return None
    return copy.deepcopy(value)


def _n(text):
    return " ".join(text.casefold().replace("ё", "е").split()).strip()


def _quote_intervals(text):
    """Mask explicit quotation and hidden markup; malformed markers fail closed."""
    intervals = []
    # We accept two plain/visible representations only. Treat any markup as
    # an unsupported representation rather than accidentally matching hidden text.
    if re.search(r"<\s*/?\s*[a-z][^>]*>|\[(?:/?quote|/?spoiler|/?code|/?hide)\b", text, re.I):
        return None
    opening = {"«": "»", "“": "”", "„": "“", '"': '"'}
    stack = []
    for i, ch in enumerate(text):
        if stack and ch == stack[-1][1]:
            start, _ = stack.pop()
            if not stack:
                intervals.append((start, i + 1))
        elif ch in opening:
            stack.append((i, opening[ch]))
        elif ch in ("»", "”"):
            return None
    return None if stack else intervals


def _sentences(text):
    intervals = _quote_intervals(text)
    if intervals is None:
        return []
    # Quoted content can contain punctuation and newlines. Keep the boundaries
    # of every original clause and only emit direct, unquoted spans.
    spans = []
    start = 0
    for i, ch in enumerate(text):
        if ch not in ".!?;\r\n":
            continue
        if ch == ".":
            if i > 0 and i + 1 < len(text) and text[i - 1].isdigit() and text[i + 1].isdigit():
                continue
            if re.search(r"(?i)(?<!\w)п$", text[max(0, i - 2):i]) and re.match(r"\s*\d", text[i + 1:]):
                continue
        spans.append((start, i + 1))
        start = i + 1
    spans.append((start, len(text)))
    out = []
    starts = [a for a, _ in intervals]
    heading = REPORTED_HEADING.search(text)
    for a, b in spans:
        raw = text[a:b]
        a += len(raw) - len(raw.lstrip())
        b -= len(raw) - len(raw.rstrip())
        if b <= a:
            continue
        raw = text[a:b]
        quote_i = bisect_left(starts, b) - 1
        if len(raw) > 320 or raw.endswith("?") or (quote_i >= 0 and a < intervals[quote_i][1]):
            continue
        key = _n(raw.rstrip(".!;"))
        if not key or (UNSAFE.search(key) and not REQUEST_APPEAL.fullmatch(key)) or PII.search(raw):
            continue
        # A reported-speech heading (even in a prior line) invalidates the
        # extraction rather than guessing where someone else's quotation ends.
        if heading and heading.start() < b:
            continue
        out.append((key, a, b))
    return out


def _kind(word):
    if word.startswith(("бан", "блокиров", "забан", "заблокир")):
        return "ban"
    if word.startswith(("мут", "замут")):
        return "mute"
    if "деморган" in word:
        return "jail"
    if "предупрежд" in word or "варн" in word:
        return "warn"
    return None


def _sanction(key):
    # Anchors are deliberately case-local: a third person's explicit sanction
    # can only be attached when the caller scoped the statement to this subject.
    # A bare noun without duration or imposition verb is not a sanction claim.
    patterns = (
        (rf"^(?:меня\s+)?(?P<word>{VERB})(?:\s+(?P<tail>.+))?$", True, False),
        (rf"^(?P<target>(?:игрок|аккаунт|персонаж)\s+)?(?P<word>{PAST})(?:\s+(?P<tail>.+))?$", True, True),
        (rf"^(?:я\s+)?получил[аи]?\s+(?P<word>{KIND_NOUN})(?:\s+(?P<tail>.+))?$", True, False),
        (rf"^(?:выдан[ао]?\s+)(?P<word>{KIND_NOUN})(?:\s+(?P<tail>.+))?$", True, True),
        (rf"^(?P<word>{KIND_NOUN})\s+(?:выдан[ао]?|назначен[ао]?)(?:\s+(?P<tail>.+))?$", True, True),
        (rf"^(?P<word>{KIND_NOUN})\s+(?P<tail>.+)$", False, False),
    )
    for prefix in ("суть жалобы: ", "заявление: в игре ", "заявление: ", "в игре "):
        if key.startswith(prefix):
            key = key[len(prefix):]
            break
    if re.search(r"\b(?:не|без|но|однако|вместо|либо|или|снят[ао]?|отменен[ао]?|аннулирован[ао]?)\b", key):
        return None
    for pattern, explicit, authorizable in patterns:
        m = re.fullmatch(pattern, key)
        if not m:
            continue
        kind = _kind(m.group("word"))
        if not kind:
            continue
        tail = m.group("tail") or ""
        duration = unit = None
        dm = DURATION.match(tail)
        pm = PERMANENT.match(tail)
        if dm:
            duration = int(dm["n"])
            if not 1 <= duration <= 999999:
                continue
            u = dm["u"]
            unit = "minutes" if u.startswith("мин") else "hours" if u.startswith("час") else "days"
            tail = tail[dm.end():].strip()
        elif pm:
            unit = "permanent"
            tail = tail[pm.end():].strip()
        elif not explicit:
            continue
        reason = None
        rule_ids = []
        # Accept a short explicit reason and/or numbered rule citation. A tail
        # describing uncertainty or another event is not a direct sanction.
        tail = tail.lstrip(" ,:—-")
        if tail:
            # optional "по пункту 2.3" or "по п. 2.3" anywhere in the suffix
            rm = re.search(r"\b(?:по\s+)?" + RULE, tail)
            if rm:
                rule_ids.append(rm[1])
                tail = (tail[:rm.start()] + " " + tail[rm.end():]).strip(" ,:—-")
            if tail.startswith("за "):
                phrase = tail[3:].strip()
                if not phrase or len(phrase) > 100 or any(ch in phrase for ch in ",:;"):
                    continue
                # Unknown reasons remain unknown. Never save the arbitrary
                # suffix or a real person's information.
                for pat, label in REASONS:
                    if re.fullmatch(pat, phrase):
                        reason = label
                        break
            elif tail:
                continue
        return (dict(kind=kind, duration_value=duration, duration_unit=unit,
                     reason_game=reason), authorizable and ("target" not in m.groupdict() or bool(m.group("target"))), rule_ids)
    return None


def _parse(key, source_role):
    """Yield (predicate, value, explicit_direct, modality hint)."""
    if REQUEST_APPEAL.fullmatch(key):
        # A request signals an appeal candidate, not proof it was filed.
        return [("appeal", {"state": "unknown", "case_link": None}, False, "statement")]
    correction_marker = False
    for prefix in ("после пересмотра ", "после рассмотрения апелляции "):
        if key.startswith(prefix):
            key = key[len(prefix):]
            correction_marker = True
            break
    for pattern, outcome, scope in DECISIONS:
        if re.fullmatch(pattern, key):
            return [("decision", {"outcome": outcome, "scope": scope}, True,
                     "correction" if correction_marker or outcome in ("revoked", "changed") else "statement")]
    if correction_marker:
        return []
    for pattern, state in APPEALS:
        if re.fullmatch(pattern, key):
            return [("appeal", {"state": state, "case_link": None}, key.startswith(("апелляция ", "ваша апелляция ", "по апелляции ")), "statement")]
    # Some dispositions are too ambiguous to promote. "Бан ошибочный" is
    # not an annulment; "закрыто" is not a decision. Bare "отказано" is ambiguous.
    if key in ("закрыто", "рассмотрено", "одобрено", "отказано", "жалоба рассмотрена",
               "тема рассмотрена"):
        return []
    sanction = _sanction(key)
    out = []
    if sanction:
        value, explicit, rule_ids = sanction
        out.append(("sanction", value, explicit, "statement"))
        # Rule citation remains a reference, even in a verified statement.
        for rule_id in rule_ids:
            out.append(("rule", _rule_value(rule_id), False, "reference"))
        return out
    # Standalone rule citations must be explicit and not a hypothetical
    # reference (the general guard already rejects questions/future/quotes).
    m = re.fullmatch(r"(?:(?:пункт нарушения|правило|нарушение)\s*:\s*|по\s+|согласно\s+|нарушение\s+)?" + RULE, key)
    if m and "не" not in key.split():
        return [("rule", _rule_value(m[1]), False, "reference")]
    return []


def _rule_value(rule_id):
    return dict(rule_id=rule_id, version=None, effective_from=copy.deepcopy(UNKNOWN_TIME),
                effective_to=copy.deepcopy(UNKNOWN_TIME), comparison="not_checked")


def _canonical_url(url, provider, mode):
    if not isinstance(url, str) or not 1 <= len(url) <= 500:
        return False
    try:
        u = urlsplit(url)
    except ValueError:
        return False
    if u.scheme != "https" or u.query or u.fragment or u.username or u.password:
        return False
    if mode == "synthetic":
        return provider == "fixture" and u.netloc == "example.invalid" and bool(u.path)
    if provider == "forum":
        return u.netloc == "forum.arizona-rp.com" and bool(re.fullmatch(r"/threads/[1-9]\d{0,19}/(?:post-[1-9]\d{0,19}/?)?", u.path))
    if provider == "official_help":
        return u.netloc == "chatwoot.arizona-rp.com" and bool(u.path.startswith("/hc/arizona-rp/articles/"))
    if provider == "telegram":
        return u.netloc == "t.me" and bool(re.fullmatch(r"/[A-Za-z0-9_]{3,64}/[1-9]\d{0,9}", u.path))
    return False


def _evidence(value, mode, as_of, tokens=None):
    """Strictly project admissible CaseV1 source fields; never echo arbitrary keys."""
    keys = {"id", "provider", "doc_key", "revision_token", "source_url", "origin_group",
            "source_scope", "observed_at", "published_at", "state", "locator",
            "authority", "authority_refs"}
    if not isinstance(value, dict) or set(value) != keys:
        return None, "source_unavailable"
    if value["state"] != "current":
        return None, {"historical": "stale", "withdrawn": "stale"}.get(value["state"], "source_unavailable")
    if not _match(EID, value["id"]) or not _match(DOC, value["doc_key"]) or not _match(DOC, value["origin_group"]) or not _match(HEX, value["revision_token"]):
        return None, "source_unavailable"
    if value["source_scope"] != ("synthetic_fixture" if mode == "synthetic" else "public_game"):
        return None, "permission_not_verified"
    if not _canonical_url(value["source_url"], value["provider"], mode):
        return None, "permission_not_verified"
    o = value["observed_at"]
    p = _time(value["published_at"], as_of)
    if type(o) is not int or not 0 <= o <= min(MAX_TIME, as_of) or p is None:
        return None, "stale"
    if p["utc"] is not None and p["precision"] == "second" and p["utc"] > o:
        return None, "stale"
    if tokens is not None and (not isinstance(tokens, dict) or tokens.get(value["doc_key"]) != value["revision_token"]):
        return None, "stale"
    loc = value["locator"]
    if not isinstance(loc, dict) or set(loc) != {"kind", "digest", "start", "end", "field"} or not _match(HEX, loc["digest"]):
        return None, "source_unavailable"
    if loc["kind"] == "text_span":
        if type(loc["start"]) is not int or type(loc["end"]) is not int or not 0 <= loc["start"] < loc["end"] <= MAX_BODY:
            return None, "source_unavailable"
        if loc["field"] is not None and (not isinstance(loc["field"], str) or not 1 <= len(loc["field"]) <= 160):
            return None, "source_unavailable"
    elif loc["kind"] == "structured_field":
        if loc["start"] is not None or loc["end"] is not None or not isinstance(loc["field"], str) or not 1 <= len(loc["field"]) <= 160:
            return None, "source_unavailable"
    elif loc["kind"] == "document_reference":
        if loc["start"] is not None or loc["end"] is not None or loc["field"] is not None:
            return None, "source_unavailable"
    else:
        return None, "source_unavailable"
    auth = value["authority_refs"]
    if value["authority"] not in ("unverified", "attested_at_event", "not_applicable") or not isinstance(auth, list) or len(auth) > 12 or len(set(map(str, auth))) != len(auth) or any(not _match(EID, x) for x in auth):
        return None, "source_unavailable"
    # Do not trust the authority field alone; the separate attestation check
    # below needs exact current evidence, scope and event time.
    return copy.deepcopy(value), None


def _attested(post, evidence, occurrence, subject, server, mode, as_of, tokens, attestations, authority_evidence):
    if (post["source_role"] != "reply_statement" or evidence["authority"] != "attested_at_event"
            or not evidence["authority_refs"] or occurrence["precision"] != "second"
            or occurrence["utc"] is None or not server or not isinstance(tokens, dict)):
        return []
    expected = (evidence["doc_key"], evidence["revision_token"], subject, server)
    for a in attestations:
        if not isinstance(a, dict):
            continue
        if (a.get("decision_doc_key"), a.get("decision_revision"), a.get("subject"), a.get("server_key")) != expected:
            continue
        at = a.get("occurred_at")
        at = at.get("utc") if isinstance(at, dict) and _time(at, as_of) == occurrence else at
        if type(at) is not int or at != occurrence["utc"]:
            continue
        refs = a.get("authority_refs")
        if not isinstance(refs, list) or refs != evidence["authority_refs"]:
            continue
        items = []
        for ref in refs:
            proof = authority_evidence.get(ref)
            if (not proof or proof["doc_key"] == evidence["doc_key"]
                    or proof["authority"] == "attested_at_event" or proof["authority_refs"]):
                break
            pub = proof["published_at"]
            # A current roster after the event cannot itself prove authority
            # on the event date. Only dated matching evidence is admissible.
            if pub["utc"] is None or pub["precision"] != "second" or pub["utc"] > at:
                break
            items.append(proof)
        if len(items) == len(refs):
            return items
    return []


def _span(e, a, b, text, authority_items):
    exact = text[a:b]
    digest = _hash(exact)
    out = copy.deepcopy(e)
    out["id"] = "evd:" + _hash([e["doc_key"], e["revision_token"], a, b, digest])[:32]
    out["locator"] = dict(kind="text_span", start=a, end=b, field="text_content", digest=digest)
    out["authority"] = "attested_at_event" if authority_items else "unverified"
    out["authority_refs"] = [i["id"] for i in authority_items]
    return out


def _claim(predicate, value, explicit, hint, post, span, occurred, subject, server, auth):
    source_role = post["source_role"]
    verified = bool(auth and explicit and predicate in ("sanction", "decision", "appeal"))
    if predicate == "rule":
        modality = "reference"
    elif source_role == "original_statement" and predicate in ("sanction", "decision"):
        modality = "allegation"
    elif hint == "correction":
        modality = "correction"
    elif verified and predicate == "decision":
        modality = "decision"
    else:
        modality = "statement"
    ident = "clm:" + _hash([span["id"], predicate, value, subject, server])[:32]
    return dict(id=ident, predicate=predicate, subject=subject, value=value,
                modality=modality, state="verified" if verified else "reported",
                server_key=server, occurred_at=copy.deepcopy(occurred),
                valid_from=copy.deepcopy(UNKNOWN_TIME), valid_to=copy.deepcopy(UNKNOWN_TIME),
                evidence_refs=[span["id"]], refuting_refs=[], supersedes=[])


def _phase(claim, role):
    if claim["predicate"] == "appeal":
        return "appeal"
    if claim["modality"] == "correction":
        return "correction"
    if claim["modality"] == "allegation":
        return "allegation"
    if claim["modality"] == "decision":
        return "decision"
    return "appeal" if role == "appeal_statement" else "response" if role == "reply_statement" else "context"


def _decision_inconsistent(left, right):
    if left["scope"] != right["scope"]:
        return False
    pair = frozenset((left["outcome"], right["outcome"]))
    if len(pair) != 2:
        return False
    if left["scope"] == "sanction":
        return bool(pair & {"revoked", "changed"} and pair & {"imposed", "upheld", "revoked", "changed"})
    if left["scope"] == "complaint":
        return pair <= {"accepted", "rejected", "partial", "procedural", "no_decision"}
    return False


def _correction_span(post, prior_url):
    # The source must itself link the earlier decision, not merely contain
    # the same alias or a URL in an unrelated message. Accept a tiny grammar
    # for a separate direct link line; quote/hidden markup cannot prove it.
    pat = re.compile(r"^(?:исправление к сообщению|отмена решения|пересмотр решения)\s*:\s*" + re.escape(prior_url) + r"\s*$", re.I)
    matches = []
    for text in (post["text"], post["visible"]):
        quoted = _quote_intervals(text)
        if quoted is None:
            return None
        found = None
        for m in re.finditer(r"[^\r\n]+", text):
            if pat.fullmatch(m.group().strip()) and not any(a < m.end() and m.start() < b for a,b in quoted) and not REPORTED_HEADING.search(text[:m.start()]):
                found = m.span()
                break
        if found is None:
            return None
        matches.append(found)
    return matches[0]


def _explicit_correction(new, old, source_by_claim, posts_by_doc):
    if new["state"] != "verified" or old["state"] != "verified":
        return None
    if new["predicate"] != "decision" or old["predicate"] != "decision":
        return None
    if new["value"]["scope"] != "sanction" or old["value"]["scope"] != "sanction":
        return None
    if new["value"]["outcome"] not in ("revoked", "changed"):
        return None
    nt, ot = new["occurred_at"], old["occurred_at"]
    if nt["precision"] != "second" or ot["precision"] != "second" or nt["utc"] <= ot["utc"]:
        return None
    if new["subject"] != old["subject"] or new["server_key"] != old["server_key"]:
        return None
    ns, os = source_by_claim[new["id"]], source_by_claim[old["id"]]
    post = posts_by_doc[ns["doc_key"]]
    link = post.get("correction_of")
    # Caller metadata must bind prior doc AND exact rev, and the two current
    # source representations must show a direct correction-reference line.
    if not isinstance(link, list) or {"doc_key": os["doc_key"], "revision_token": os["revision_token"]} not in link:
        return None
    span = _correction_span(post, os["source_url"])
    if span is None:
        return None
    return _span(ns, *span, post["text"], [])


def extract_decisions(snapshot):
    """Extract a bounded CaseV1 fragment from authorized, already scoped input."""
    result = {k: [] for k in ("evidence", "claims", "timeline", "missing", "conflicts", "sanction", "appeal", "rule_version")}
    missing = {}
    def miss(field, reason, refs=()):
        key = (field, reason)
        entry = missing.setdefault(key, {"field": field, "reason": reason, "evidence_refs": []})
        entry["evidence_refs"] = sorted(set(entry["evidence_refs"]) | set(refs))[:12]

    if not isinstance(snapshot, dict):
        miss("snapshot", "source_unavailable")
        result["missing"] = list(missing.values())
        return result
    as_of = snapshot.get("as_of")
    mode = snapshot.get("mode")
    server = snapshot.get("server_key")
    posts = snapshot.get("posts")
    if type(as_of) is not int or not 0 <= as_of <= MAX_TIME or mode not in ("synthetic", "historical", "live") or not isinstance(posts, list):
        miss("snapshot", "source_unavailable")
        result["missing"] = list(missing.values())
        return result
    if not isinstance(server, str) or not 1 <= len(server) <= 64:
        server = None
        miss("server", "different_server")
    tokens = snapshot.get("current_tokens")
    if tokens is not None and not isinstance(tokens, dict):
        miss("snapshot", "stale")
        result["missing"] = list(missing.values())
        return result
    expected_subject = snapshot.get("subject")
    if expected_subject is not None and not _match(SUBJECT, expected_subject):
        miss("character_ref", "identity_unresolved")
        result["missing"] = list(missing.values())
        return result
    if len(posts) > MAX_POSTS:
        # Don't silently truncate the relevant case's possible corrections.
        miss("posts", "insufficient_sample")
        result["missing"] = list(missing.values())
        return result
    auth_items = snapshot.get("authority_evidence", [])
    attestations = snapshot.get("authority_attestations", [])
    if not isinstance(auth_items, list) or len(auth_items) > 100:
        auth_items = []
    if not isinstance(attestations, list) or len(attestations) > 100:
        attestations = []
    authority_evidence = {}
    invalid_auth = set()
    for item in auth_items:
        e, _ = _evidence(item, mode, as_of, tokens)
        if not e:
            continue
        if e["id"] in authority_evidence and authority_evidence[e["id"]] != e:
            invalid_auth.add(e["id"])
        authority_evidence[e["id"]] = e
    for ident in invalid_auth:
        authority_evidence.pop(ident, None)

    prepared = {}
    ambiguous = set()
    for post in posts:
        if not isinstance(post, dict) or post.get("source_role") not in SOURCE_ROLES:
            miss("posts", "source_unavailable")
            continue
        e, reason = _evidence(post.get("evidence"), mode, as_of, tokens)
        if not e:
            miss("posts.revision", reason)
            continue
        if e["provider"] not in ("forum", "fixture"):
            miss("posts", "permission_not_verified")
            continue
        subject = post.get("subject")
        if not _match(SUBJECT, subject) or (expected_subject is not None and subject != expected_subject):
            miss("character_ref", "identity_unresolved")
            continue
        row_server = post.get("server_key", server)
        if row_server != server or server is None:
            miss("server", "different_server")
            continue
        raw, visible = post.get("text"), post.get("visible")
        if not all(isinstance(x, str) and 0 < len(x) <= MAX_BODY and x.strip() for x in (raw, visible)):
            miss("posts.representations", "source_unavailable")
            continue
        occurrence = _time(post.get("occurred_at", UNKNOWN_TIME), as_of)
        if occurrence is None:
            miss("timeline.occurred_at", "ambiguous")
            occurrence = copy.deepcopy(UNKNOWN_TIME)
        # Future event relative to its publication (at second precision):
        # reject the row instead of using publication as occurrence.
        pub = e["published_at"]
        if occurrence["precision"] == pub["precision"] == "second" and occurrence["utc"] > pub["utc"]:
            miss("timeline.occurred_at", "ambiguous")
            continue
        # An input text-span source must itself match the supplied body.
        if e["locator"]["kind"] == "text_span":
            a, b = e["locator"]["start"], e["locator"]["end"]
            if b > len(raw) or _hash(raw[a:b]) != e["locator"]["digest"]:
                miss("posts.revision", "stale")
                continue
        key = e["doc_key"]
        row = (post, e, occurrence, subject, raw, visible)
        # More than one body/revision/subject for one doc in a purported
        # current snapshot: quarantine the complete document, no last-write wins.
        if key in prepared and prepared[key] != row:
            ambiguous.add(key)
        else:
            prepared[key] = row
    for key in ambiguous:
        prepared.pop(key, None)
        miss("posts.revision", "conflicting")
    if expected_subject is None and len({row[3] for row in prepared.values()}) > 1:
        prepared.clear()
        miss("character_ref", "identity_unresolved")

    by_evidence, source_by_claim, posts_by_doc = {}, {}, {}
    timeline_meta = {}
    for key, row in sorted(prepared.items()):
        post, e, occurrence, subject, raw, visible = row
        posts_by_doc[key] = post
        from .normalization import normalized_measure_spans
        raw_spans = normalized_measure_spans(raw) or _sentences(raw)
        visible_spans = normalized_measure_spans(visible) or _sentences(visible)
        # A sentence may look like a verdict while the next sentence states
        # only registration or an unresolved compound decision. Check both
        # entire representations, not merely the matching isolated sentence.
        from .speech_roles import classify_body
        raw_role=classify_body(raw,post["source_role"])
        visible_role=classify_body(visible,post["source_role"])
        blocked_final=raw_role["block_final"] or visible_role["block_final"]
        if blocked_final:
            miss("sanction.decision", "ambiguous")
        visible_keys = set(x[0] for x in visible_spans)
        auth = _attested(post, e, occurrence, subject, server, mode, as_of, tokens, attestations, authority_evidence)
        # Multiple temporal clauses can make the currently operative outcome
        # unclear even when one proposition has an attested author.
        if auth and re.search(r"\b(?:ранее|прежде|первоначально|впоследствии|раньше)\b", _n(visible)):
            auth = []
            miss("sanction.decision", "ambiguous")
        for sentence, a, b in raw_spans:
            parsed = _parse(sentence, post["source_role"])
            if blocked_final:
                kept=[x for x in parsed if x[0]!="decision" or x[1]["outcome"] in ("procedural","no_decision")]
                if kept!=parsed:
                    miss("sanction.decision", "ambiguous")
                parsed=kept
            if not parsed:
                continue
            if sentence not in visible_keys:
                miss("posts.representations", "ambiguous")
                continue
            span = _span(e, a, b, raw, auth)
            # Store only matched source locator and required attestation
            # refs; never full bodies. If source role is not a verified reply,
            # a formal phrase remains a claim about someone's statement.
            pending_e = {x["id"]: x for x in [span, *auth]}
            if any(k in by_evidence and by_evidence[k] != v for k, v in pending_e.items()):
                miss("posts.revision", "conflicting")
                continue
            if len(by_evidence.keys() | pending_e.keys()) > MAX_EVIDENCE:
                miss("posts", "insufficient_sample")
                continue
            if len(result["claims"]) + len(parsed) > MAX_CLAIMS:
                miss("posts", "insufficient_sample")
                continue
            by_evidence.update(pending_e)
            for predicate, value, explicit, hint in parsed:
                c = _claim(predicate, value, explicit, hint, post, span, occurrence, subject, server, auth)
                if c["id"] in source_by_claim:
                    continue
                result["claims"].append(c)
                source_by_claim[c["id"]] = e
                timeline_meta[c["id"]] = (post["source_role"], e["published_at"]["utc"], e["observed_at"], a)
                if predicate in ("decision", "sanction"):
                    result["sanction"].append(c["id"])
                    if c["state"] != "verified":
                        miss("sanction.authority", "permission_not_verified", [span["id"]])
                elif predicate == "appeal":
                    result["appeal"].append(c["id"])
                elif predicate == "rule":
                    result["rule_version"].append(c["id"])
                    miss("rule_version", "not_collected", [span["id"]])
                if predicate == "sanction":
                    if value["duration_value"] is None and value["duration_unit"] != "permanent":
                        miss("sanction.duration", "not_observed", [span["id"]])
                    if value["reason_game"] is None:
                        miss("sanction.reason_game", "not_observed", [span["id"]])
                if occurrence == UNKNOWN_TIME:
                    miss("timeline.occurred_at", "not_observed", [span["id"]])

    # Do not collapse conflicting statements by reading order. Explicit
    # linked, attested later corrections are the only supersession route.
    claims = result["claims"]
    decisions = [c for c in claims if c["predicate"] == "decision"]
    for i, left in enumerate(decisions):
        for right in decisions[i+1:]:
            if left["subject"] != right["subject"] or left["server_key"] != right["server_key"] or not _decision_inconsistent(left["value"], right["value"]):
                continue
            resolved = False
            for new, old in ((right, left), (left, right)):
                correction_evidence = _explicit_correction(new, old, source_by_claim, posts_by_doc)
                if correction_evidence:
                    ceid = correction_evidence["id"]
                    if ceid not in by_evidence and len(by_evidence) >= MAX_EVIDENCE:
                        miss("conflicts", "insufficient_sample")
                        continue
                    if ceid not in new["evidence_refs"] and len(new["evidence_refs"]) >= 30:
                        miss("conflicts", "insufficient_sample")
                        continue
                    if old["id"] not in new["supersedes"]:
                        if len(new["supersedes"]) >= 20:
                            miss("conflicts", "insufficient_sample")
                            continue
                        new["supersedes"].append(old["id"])
                    by_evidence[ceid] = correction_evidence
                    if ceid not in new["evidence_refs"]:
                        new["evidence_refs"].append(ceid)
                    resolved = True
                    break
            refs = sorted(set(left["evidence_refs"] + right["evidence_refs"]))
            result["conflicts"].append(dict(kind="decision", claim_refs=sorted([left["id"], right["id"]]),
                                            evidence_refs=refs, state="resolved" if resolved else "unresolved"))
            if not resolved:
                miss("sanction.decision", "conflicting", refs)
    # Evaluate all pair relations before setting superseded state so result
    # does not depend on traversal order or order of input posts.
    superseded = {old for c in decisions for old in c["supersedes"]}
    unresolved = {ref for conflict in result["conflicts"] if conflict["state"] == "unresolved" for ref in conflict["claim_refs"]}
    for c in decisions:
        if c["id"] in superseded:
            c["state"] = "superseded"
        elif c["id"] in unresolved and c["state"] == "verified":
            c["state"] = "disputed"
    sanctions = [c for c in claims if c["predicate"] == "sanction" and c["value"]["duration_unit"] is not None]
    duration_groups = defaultdict(list)
    for c in sanctions:
        duration_groups[(c["subject"], c["server_key"], c["value"]["kind"])].append(c)
    for group in duration_groups.values():
        distinct = {(c["value"]["duration_value"], c["value"]["duration_unit"]) for c in group}
        if len(distinct) > 1:
            refs = sorted({ref for c in group for ref in c["evidence_refs"]})
            result["conflicts"].append(dict(kind="duration", claim_refs=sorted(c["id"] for c in group)[:30],
                                            evidence_refs=refs[:30], state="unresolved"))
            miss("sanction.duration", "conflicting", refs)
    claims.sort(key=lambda c: (c["occurred_at"]["utc"] is None, c["occurred_at"]["utc"] or 0,
                              timeline_meta[c["id"]][1] is None, timeline_meta[c["id"]][1] or 0,
                              timeline_meta[c["id"]][2], source_by_claim[c["id"]]["doc_key"],
                              timeline_meta[c["id"]][3], c["id"]))
    result["timeline"] = [dict(phase=_phase(c, timeline_meta[c["id"]][0]),
                               occurred_at=copy.deepcopy(c["occurred_at"]), claim_refs=[c["id"]])
                          for c in claims]
    if not result["sanction"]:
        miss("sanction", "not_observed")
    if not decisions:
        miss("sanction.decision", "not_observed")
    if not result["appeal"]:
        miss("appeal", "not_observed")
    if not result["rule_version"]:
        miss("rule_version", "not_observed")
    result["evidence"] = [by_evidence[k] for k in sorted(by_evidence)]
    result["conflicts"].sort(key=lambda c: (c["kind"], c["claim_refs"]))
    if len(result["conflicts"]) > 50:
        result["conflicts"] = result["conflicts"][:50]
        miss("conflicts", "insufficient_sample")
    result["missing"] = [missing[k] for k in sorted(missing)][:60]
    # Stable reference ordering and deterministic payload after input reordering.
    order = {c["id"]: i for i, c in enumerate(claims)}
    for key in ("sanction", "appeal", "rule_version"):
        result[key].sort(key=lambda i: order[i])
    return result
