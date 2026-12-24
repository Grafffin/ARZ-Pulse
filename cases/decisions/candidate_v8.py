"""V8 exploratory local candidate clauses; NOT a decision/authority extractor.

Broader than K1's whole-sentence grammar, but strictly source-wording-only.
No raw text returned or stored. Candidate clauses require exact agreement
between the API plain text and quote-excluded visible representation.
"""
from __future__ import annotations
import hashlib
import re
from bisect import bisect_left
from . import _quote_intervals,REPORTED_HEADING,PII,MAX_BODY

VERSION="forum_candidate_v8"
ROLES={"original_statement","reply_statement"}
MAX_FACTS=48
UNSAFE=re.compile(r"\b(?:если|возможно|вероятно|предположительно|кажется|думаю|считаю|предполагаю|якобы|по слухам|будет|будут|должен|должна|должны|мог[лаи]?|могут|может|прошу|хочу|почему|сказал[аи]?|написал[аи]?|сообщил[аи]?|ответил[аи]?|цитат[ауы]|ранее|прежде|первоначально|впоследствии|раньше|но|однако|после пересмотра)\b",re.I)
CORRECTION_CONTEXT=re.compile(r"\b(?:ранее|прежде|первоначально|после пересмотра|решение\s+(?:изменено|отменено|пересмотрено)|исправление|не\s+окончательное)\b",re.I)
GREETING=re.compile(r"^(?:(?:здравствуйте|добрый день|добрый вечер|доброе утро|приветствую|уважаемый игрок)\s*[,!—:;-]\s*)",re.I)
# Clause must start at a known direct statement boundary. A trailing
# explanation is allowed only when separated by punctuation and the complete
# segment lacks ambiguity markers; do not interpret the explanation.
RULES=(
 ("complaint_partial",r"(?:ваша\s+|данная\s+)?жалоб[ау]\s+(?:принята|одобрена|удовлетворена|удовлетворяю)\s+частично"),
 ("complaint_accepted",r"(?:ваша\s+|данная\s+)?жалоба\s+(?:принята|одобрена|удовлетворена)|по\s+(?:вашей\s+)?(?:жалобе|обращению)\s+принято\s+положительное\s+решение"),
 ("complaint_rejected",r"(?:ваша\s+|данная\s+)?жалоба\s+(?:отклонена|оставлена\s+без\s+удовлетворения)|в\s+удовлетворении\s+(?:жалобы|обращения)\s+отказано|по\s+(?:вашей\s+)?(?:жалобе|обращению)\s+принято\s+отрицательное\s+решение"),
 ("sanction_upheld",r"(?:наказание|блокировка|бан)\s+(?:был[ао]?\s+)?(?:выдан[ао]?\s+(?:верно|корректно|правомерно|по правилам)|(?:оста[её]тся|оставлен[ао]?)\s+в\s+силе)"),
 ("sanction_revoked",r"(?:наказание|блокировка(?:\s+аккаунта)?|бан)\s+(?:был[ао]?\s+)?(?:снят[ао]?|отменен[ао]?|отменён[ао]?|аннулирован[ао]?)|(?:игрок|аккаунт|персонаж)\s+разблокирован[ао]?"),
 ("sanction_changed",r"(?:срок\s+наказания|наказание|блокировка|бан)\s+(?:был[ао]?\s+)?(?:уменьшен[ао]?|сокращен[ао]?|сокращён[ао]?|изменен[ао]?|изменён[ао]?)"),
 ("procedure_returned",r"(?:ваша\s+)?жалоба\s+(?:не\s+(?:принята\s+к\s+рассмотрению|соответствует\s+форме)|оформлена\s+(?:неверно|некорректно)|возвращена\s+на\s+(?:доработку|дооформление))|(?:переоформите|оформите)\s+жалобу\s+по\s+форме"),
 ("no_violation_wording",r"(?:в\s+ходе\s+проверки\s+)?нарушений(?:\s+в\s+действиях\s+администратора)?\s+не\s+(?:обнаружено|выявлено)"),
 ("evidence_provided_wording",r"(?:администратор\s+)?доказательства\s+(?:были\s+)?(?:предоставлены|приложены|переданы)|администратор\s+(?:предоставил|приложил|передал)\s+доказательства"),
 ("evidence_missing_wording",r"доказательства\s+(?:отсутствуют|не\s+предоставлены)"),
 ("appeal_review_wording",r"апелляция\s+(?:находится\s+на\s+рассмотрении|рассматривается|принята\s+к\s+рассмотрению)"),
)
COMPILED=tuple((label,re.compile(r"^(?:"+rx+r")(?=$|[\s]*[,;:—-])",re.I)) for label,rx in RULES)
SANCTION=re.compile(r"^(?:(?:мне|игроку|персонажу)\s+(?:был[ао]?\s+)?выдан[ао]?\s+(?P<noun>бан|блокировка|мут|деморган|варн)|(?:меня|игрока|персонажа|аккаунт)\s+(?P<verb>забанили|заблокировали|замутили)|(?:игрок|персонаж|аккаунт)\s+(?:был[ао]?\s+)?(?P<past>забанен[ао]?|заблокирован[ао]?|замутен[ао]?)|(?P<bare>бан|блокировка|мут|деморган|варн)\s+(?:был[ао]?\s+)?(?:выдан[ао]?|назначен[ао]?))\s+на\s+(?P<n>[1-9][0-9]{0,5})\s*(?P<u>минут[ауы]?|мин\.?|час(?:а|ов)?|день|дня|дней|сутки|суток|сут\.?)(?=$|[\s,;:—-])",re.I)
# For sanctions with suffixes do not infer reason from arbitrary text.
def _segments(text):
    if not isinstance(text,str) or not 0<len(text)<=MAX_BODY:return []
    qi=_quote_intervals(text)
    if qi is None:return []
    starts=[a for a,_ in qi];spans=[];start=0
    for i,ch in enumerate(text):
        if ch not in ".!?;\r\n":continue
        if ch=="." and i and i+1<len(text) and text[i-1].isdigit() and text[i+1].isdigit():continue
        if ch=="." and re.search(r"(?i)(?<!\w)п$",text[max(0,i-2):i]) and re.match(r"\s*\d",text[i+1:]):continue
        spans.append((start,i+1));start=i+1
    spans.append((start,len(text)))
    heading=REPORTED_HEADING.search(text)
    out=[]
    for a,b in spans:
        raw=text[a:b];a+=len(raw)-len(raw.lstrip());b-=len(raw)-len(raw.rstrip())
        if b<=a or b-a>512:continue
        raw=text[a:b]
        q=bisect_left(starts,b)-1
        if q>=0 and a<qi[q][1] or raw.endswith("?") or PII.search(raw) or UNSAFE.search(raw) or heading and heading.start()<b:continue
        # Strip only punctuation at segment end, not arbitrary suffixes.
        clean=raw.rstrip(".!;\r\n ")
        g=GREETING.match(clean)
        if g:
            a+=g.end();clean=clean[g.end():]
        if clean:out.append((clean,a))
    return out

def _kind(word):
    w=word.casefold()
    if w.startswith(("бан","забан","блокиров","заблокир")):return "ban"
    if w.startswith(("мут","замут")):return "mute"
    if w=="деморган":return "jail"
    if w=="варн":return "warn"

def extract(text,role):
    if role not in ROLES:return {}
    out={}
    def emit(kind,value,a,b):
        k=(kind,value)
        if k not in out and len(out)<MAX_FACTS:out[k]=(a,b,hashlib.sha256(text[a:b].encode()).hexdigest())
    for part,a in _segments(text):
        # Do not match a negated decision via a positive prefix. Known
        # explicitly negative procedural/no-violation/evidence patterns only.
        neg=bool(re.search(r"\b(?:не|ни)\b",part,re.I))
        for label,rx in COMPILED:
            if neg and label not in ("procedure_returned","no_violation_wording","evidence_missing_wording"):continue
            m=rx.match(part)
            if m:emit("candidate_clause",label,a,a+m.end());break
        if not neg:
            m=SANCTION.match(part)
            if m:
                k=_kind(m["noun"] or m["verb"] or m["past"] or m["bare"]);u=m["u"].casefold()
                unit="minutes" if u.startswith("мин") else "hours" if u.startswith("час") else "days"
                if k:emit("candidate_sanction_duration",f"{k}:{int(m['n'])}:{unit}",a,a+m.end())
    return out

def compare(raw,visible,role):
    a=extract(raw,role);b=extract(visible,role);agreed=set(a)&set(b)
    labels={v for k,v in agreed if k=="candidate_clause"}
    conflicts=({"complaint_accepted","complaint_rejected"}<=labels or {"sanction_upheld","sanction_revoked"}<=labels)
    facts=[dict(kind=k,value=v,text_span=list(a[(k,v)][:2]),text_sha256=a[(k,v)][2],
                visible_span=list(b[(k,v)][:2]),visible_sha256=b[(k,v)][2]) for k,v in sorted(agreed)]
    return dict(version=VERSION,role=role,candidates=facts,raw_only=len(set(a)-set(b)),visible_only=len(set(b)-set(a)),
                conflict=conflicts,correction_context=bool(any(isinstance(t,str) and CORRECTION_CONTEXT.search(t) for t in (raw,visible))),authority_verified=False,publication_ready=False)
