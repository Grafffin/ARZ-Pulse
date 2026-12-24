"""K1 -> forum collector shadow facts: only normalized, attributed mentions.

The existing legacy extractor remains authoritative for its own routing.
Inputs are the current API response text and quote-excluded visible text,
never stored here. Agreement describes the same post, not independent proof.
"""
from __future__ import annotations
import hashlib
import re
from . import _sentences,_parse,REASONS,MAX_BODY

VERSION="forum_k1_shadow_v7"
REASON_LABELS={label for _,label in REASONS}
ROLES={"original_statement","reply_statement"}
SANCTIONS={"ban","mute","jail","warn"}
OUTCOMES={"partial","procedural","accepted","rejected","upheld","revoked","changed","no_decision"}
APPEAL={"unknown","filed","acknowledged","reviewing","resolved","withdrawn"}
MAX_FACTS=48

def extract_mentions(text,role):
    if role not in ROLES or not isinstance(text,str) or not 0<len(text)<=MAX_BODY:return {}
    out={}
    def emit(kind,value,a,b):
        if len(out)>=MAX_FACTS:return
        key=(kind,value)
        if key not in out:out[key]=(a,b,hashlib.sha256(text[a:b].encode()).hexdigest())
    for key,a,b in _sentences(text):
        for predicate,v,explicit,hint in _parse(key,role):
            if predicate=="sanction":
                k=v.get("kind")
                if k not in SANCTIONS:continue
                emit("sanction_kind_mentioned",k,a,b)
                duration=v.get("duration_value");unit=v.get("duration_unit")
                if type(duration) is int and 1<=duration<=999999 and unit in ("minutes","hours","days"):
                    emit("penalty_duration_mentioned",f"{k}:{duration}:{unit}",a,b)
                elif duration is None and unit=="permanent":
                    emit("penalty_permanent_mentioned",k,a,b)
                reason=v.get("reason_game")
                if reason in REASON_LABELS:emit("penalty_game_reason_mentioned",reason,a,b)
            elif predicate=="rule":
                rule=v.get("rule_id")
                if isinstance(rule,str) and re.fullmatch(r"[1-9][0-9]{0,2}(?:\.[0-9]{1,3}){1,3}",rule):emit("rule_reference_mentioned",rule,a,b)
            elif predicate=="appeal":
                state=v.get("state")
                if state in APPEAL:emit("appeal_state_mentioned","requested_or_unknown" if state=="unknown" else state,a,b)
            elif predicate=="decision":
                outcome=v.get("outcome");scope=v.get("scope")
                if outcome in OUTCOMES and scope in ("complaint","sanction"):
                    # A claimant can report a decision; reply phrasing is still
                    # only an observed statement, not verified authority.
                    emit("reply_decision_mentioned" if role=="reply_statement" else "original_decision_mentioned",scope+":"+outcome,a,b)
                    if hint=="correction":emit("correction_wording_mentioned",scope+":"+outcome,a,b)
    return out

def compare(raw,visible,role,legacy_a=None,legacy_b=None):
    old=set(legacy_a or ())&set(legacy_b or ())
    a=extract_mentions(raw,role);b=extract_mentions(visible,role);agreed=set(a)&set(b)
    # Preserve all contradictory mentions, no automatic latest/strongest decision.
    outcomes={v for k,v in agreed if k=="reply_decision_mentioned"}
    conflict=any(len({v.split(":")[1] for v in outcomes if v.startswith(s+":")})>1 for s in ("complaint","sanction"))
    facts=[dict(kind=k,value=v,text_span=list(a[(k,v)][:2]),text_sha256=a[(k,v)][2],
                visible_span=list(b[(k,v)][:2]),visible_sha256=b[(k,v)][2]) for k,v in sorted(agreed)]
    return dict(version=VERSION,role=role,legacy_agreed=len(old),shadow_agreed=len(agreed),shadow_new=len(agreed-old),
                raw_only=len(set(a)-set(b)),visible_only=len(set(b)-set(a)),conflicting_reply_mentions=conflict,
                facts=facts,authority_verified=False,publication_ready=False)
