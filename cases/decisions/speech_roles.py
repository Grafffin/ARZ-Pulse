"""Conservative post-level speech/subject classifier for P10.

Source position is supplied by the existing scoped observer. It is not proof
of the person, administrative authority, or identity of an affected character.
The result is a local review hint; it never creates a sanction or verdict.
"""
from __future__ import annotations

import re

ROLES={"original_statement","reply_statement","appeal_statement"}
MAX_BODY=64000
RULES=(
    ("registration","complaint",r"\b(?:ваша\s+|данная\s+)?жалоба\s+принята\s+к\s+рассмотрению\b"),
    ("registration","complaint",r"\b(?:ваша\s+|данная\s+)?жалоба\s+принята\s*[.!;,:—-]+\s*(?:ожидайте|ждите|дождитесь|ожидаем)\s+(?:ответа|рассмотрения|решения|проверки|вердикта)\b"),
    ("procedural_closure","complaint",r"\b(?:жалоба|тема)\s+закрыта\s+по\s+просьбе\s+автора\b"),
    ("separate_item_results","complaint",r"\bпо\s+(?:первому|второму|третьему|[1-9][0-9]*)\s+пункту\s+(?:отказ(?:ано)?|одобрено|принято)\s*[,;]\s*по\s+(?:первому|второму|третьему|[1-9][0-9]*)(?:\s+пункту)?\s+(?:отказ(?:ано)?|одобрено|принято)\b"),
    ("compound_change","sanction",r"\b(?:наказание\s+)?выдано\s+верно\s*[,;]\s*но\s+срок\s+(?:снижен|сокращ[её]н)\b"),
    ("type_clarification","sanction",r"\bне\s+(?:бан|блокировка|мут)\s*[,]?\s+а\s+(?:бан|блокировка\s+чата|мут)\b"),
    ("staff_vs_sanction","mixed",r"\bснят\s+с\s+должности\s*[,;]\s*наказание\s+не\s+снято\b"),
    ("conditional","sanction",r"\bесли\b[^.!?;]{0,160}\b(?:бан|наказание|блокировк[ауи]|мут)\b"),
    ("future_intent","sanction",r"\b(?:бан|наказание|блокировка)\s+будет\s+(?:снят[ао]?|отмен[её]н[ао]?)\b"),
    ("negated_measure","sanction",r"\bв\s+бане\s+на\s+[^.!?;]{1,60}\s+не\s+нуждается\b"),
    ("request","sanction",r"\b(?:снимите\s+бан|прошу\s+(?:снять\s+бан|разбанить))\b"),
    ("reported_speech","complaint",r"\b(?:в\s+ответе\s+выше\s+написали|мне\s+сообщили|администратор\s+написал)\b"),
)
COMPILED=tuple((act,scope,re.compile(pat,re.I)) for act,scope,pat in RULES)
# These post-level contexts explicitly qualify or split a bare disposition.
# Other unsafe terms are still handled by the existing sentence parser.
BLOCK_FINAL={"registration","procedural_closure","separate_item_results","compound_change","staff_vs_sanction"}


def classify_body(text,source_role):
    if source_role not in ROLES or not isinstance(text,str) or not text.strip() or len(text)>MAX_BODY:
        return dict(role="unknown",acts=[],block_final=True,authority_verified=False)
    matches=[]
    for act,scope,rx in COMPILED:
        m=rx.search(text)
        if m:
            matches.append(dict(act=act,scope=scope,span=[m.start(),m.end()]))
    from .normalization import compound_sanction_hint
    return dict(role=source_role,acts=matches,block_final=any(x["act"] in BLOCK_FINAL for x in matches),
                compound_hint=compound_sanction_hint(text) if any(x["act"]=="compound_change" for x in matches) else None,
                authority_verified=False)
