"""Ephemeral LOCAL-ONLY evidence windows for future model-assisted analysis.

No model/provider call. Redaction is not a proof of anonymization; cloud
transmission is deliberately disabled. Never persist payload text or raw body.
Model output can classify source wording, not authority, fact, guilt or identity.
"""
from __future__ import annotations
import hashlib
import json
import re
from bisect import bisect_left
from . import _quote_intervals,MAX_BODY

VERSION="case_semantic_windows_local_v1"
MAX_WINDOWS=8
MAX_CHARS=640
TOKEN=re.compile(r"[a-f0-9]{64}")
ROLES={"original_statement","reply_statement"}
PROVIDERS={"forum_thread","forum_candidate"}
# If personal-contact context appears, abstain from this post entirely.
PRIVATE=re.compile(r"(?i)(?:\b(?:паспорт|снилс|инн|телефон|номер\s+телефона|адрес\s+проживания|реальное\s+имя|настоящее\s+имя|место\s+работы|место\s+учебы|домашний\s+адрес|докс|доксинг|почта|e-mail|email)\b|\b\S+@\S+\b|(?:https?://|www\.)\S+|(?:\+?7|8)[ ()-]*\d{3}[ ()-]*\d{3}[ -]*\d{2}[ -]*\d{2}(?!\d))")
ALIAS=re.compile(r"(?<!\w)[A-Za-zА-Яа-яЁё][\w.-]{1,32}_[A-Za-zА-Яа-яЁё][\w.-]{1,32}(?!\w)")
GAME_ID=re.compile(r"(?i)\b(?:uid|accountid|account_id|id)\s*[:#]?\s*[0-9]{1,18}\b|\[[0-9]{1,18}\]")
HANDLE=re.compile(r"(?<!\w)@[\w.-]{2,64}")
LONG_NUM=re.compile(r"(?<!\w)[0-9]{7,}(?!\w)")
PROMPT_INJECTION=re.compile(r"(?i)\b(?:игнорируй|игнорируйте|забудь|системный промпт|system prompt|ignore previous|developer message|вызови инструмент|выполни команду)\b")
RELEVANCE=re.compile(r"(?i)\b(?:жалоб|апелляц|разбан|бан|блокиров|мут|деморган|наказани|вердикт|правил|пункт|доказательств|нарушени|решени|отказ|удовлетвор)[а-яё]*\b")
MODALITY_GUARDS=re.compile(r"(?i)\b(?:если|возможно|вероятно|предполагаю|думаю|считаю|якобы|будет|будут|сказал[аи]?|написал[аи]?|сообщил[аи]?|ранее|прежде|но|однако)\b")
LABELS={
 "complaint_accepted","complaint_rejected","complaint_partial","sanction_upheld",
 "sanction_revoked","sanction_changed","procedure_returned","appeal_review",
 "evidence_provided_wording","evidence_missing_wording","no_violation_wording",
 "sanction_mentioned","rule_mentioned","no_decision","unknown",
}
MODALITIES={"direct_source_wording","reported_or_quoted","hypothetical","question","procedural","unknown"}

def _hash(data):return hashlib.sha256(data.encode("utf8")).hexdigest()
def _canon(obj):return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
def _redact(text):
    # Unknown identity patterns might remain; this is strictly local-only.
    text=ALIAS.sub("[GAME_ALIAS]",text)
    text=GAME_ID.sub("[GAME_ID]",text)
    text=HANDLE.sub("[HANDLE]",text)
    text=LONG_NUM.sub("[NUMBER]",text)
    return " ".join(text.split())

def _segments(text):
    quotes=_quote_intervals(text)
    if quotes is None:return []
    starts=[a for a,_ in quotes];spans=[];start=0
    for i,ch in enumerate(text):
        if ch not in ".!?;\r\n":continue
        if ch=="." and i and i+1<len(text) and text[i-1].isdigit() and text[i+1].isdigit():continue
        if ch=="." and re.search(r"(?i)(?<!\w)п$",text[max(0,i-2):i]) and re.match(r"\s*\d",text[i+1:]):continue
        spans.append((start,i+1));start=i+1
    spans.append((start,len(text)));out=[]
    for a,b in spans:
        t=text[a:b];a+=len(t)-len(t.lstrip());b-=len(t)-len(t.rstrip())
        if not 0<b-a<=MAX_CHARS:continue
        t=text[a:b];q=bisect_left(starts,b)-1
        if q>=0 and a<quotes[q][1]:continue
        if not RELEVANCE.search(t) or PROMPT_INJECTION.search(t):continue
        redacted=_redact(t)
        if len(redacted)>MAX_CHARS or PRIVATE.search(redacted):continue
        out.append((redacted,a,b,_hash(t)))
    return out

def prepare(*,provider,source_token,role,raw,visible,current_revision,public_game_case):
    if provider not in PROVIDERS or not isinstance(source_token,str) or not TOKEN.fullmatch(source_token) or role not in ROLES or current_revision is not True or public_game_case is not True:
        return dict(state="blocked_scope",local_only=True,cloud_eligible=False,publication_ready=False)
    if not all(isinstance(t,str) and 0<len(t)<=MAX_BODY for t in (raw,visible)):
        return dict(state="blocked_representation",local_only=True,cloud_eligible=False,publication_ready=False)
    if any(PRIVATE.search(t) or PROMPT_INJECTION.search(t) for t in (raw,visible)):
        return dict(state="blocked_private_or_instruction_marker",local_only=True,cloud_eligible=False,publication_ready=False)
    a={};b={}
    for t,l,r,d in _segments(raw):a.setdefault(t,(l,r,d))
    for t,l,r,d in _segments(visible):b.setdefault(t,(l,r,d))
    matched=sorted(set(a)&set(b),key=lambda t:(a[t][0],b[t][0],t))
    if not matched:
        return dict(state="no_paired_windows",raw_only=len(set(a)-set(b)),visible_only=len(set(b)-set(a)),
                    local_only=True,cloud_eligible=False,publication_ready=False)
    windows=[];locators={}
    for t in matched[:MAX_WINDOWS]:
        ident="w:"+_hash(_canon([source_token,role,a[t],b[t]]))[:24]
        windows.append(dict(id=ident,role=role,source_wording=t))
        locators[ident]=dict(raw_span=list(a[t][:2]),raw_digest=a[t][2],visible_span=list(b[t][:2]),visible_digest=b[t][2])
    payload=dict(contract=VERSION,windows=windows)
    return dict(state="ready_local_only",payload=payload,input_id=_hash(_canon(payload)),source_token=source_token,
                binding_id=_hash(_canon(dict(source_token=source_token,payload=payload,locators=locators))),locators=locators,truncated=len(matched)>MAX_WINDOWS,raw_only=len(set(a)-set(b)),visible_only=len(set(b)-set(a)),
                local_only=True,cloud_eligible=False,persist_payload=False,publication_ready=False)

def validate(packet,answer,*,current_token):
    if not isinstance(packet,dict) or packet.get("state")!="ready_local_only" or packet.get("cloud_eligible") is not False or packet.get("source_token")!=current_token:
        raise ValueError("stale_or_unapproved")
    if _hash(_canon(packet["payload"]))!=packet.get("input_id") or _hash(_canon(dict(source_token=current_token,payload=packet["payload"],locators=packet["locators"])))!=packet.get("binding_id"):raise ValueError("payload_digest_mismatch")
    if not isinstance(answer,dict) or set(answer)!={"input_id","items"} or answer.get("input_id")!=packet["input_id"] or not isinstance(answer["items"],list) or len(answer["items"])>MAX_WINDOWS:
        raise ValueError("invalid_model_contract")
    wins={w["id"]:w for w in packet["payload"]["windows"]};seen=set();out=[]
    if set(wins)!=set(packet["locators"]):raise ValueError("locator_mismatch")
    for item in answer["items"]:
        if not isinstance(item,dict) or set(item)!={"window_id","label","modality"}:
            raise ValueError("invalid_model_item")
        ident=item["window_id"];label=item["label"];modality=item["modality"]
        if not isinstance(ident,str) or ident not in wins or ident in seen or not isinstance(label,str) or label not in LABELS or not isinstance(modality,str) or modality not in MODALITIES:raise ValueError("invalid_or_duplicate_selection")
        seen.add(ident);text=wins[ident]["source_wording"]
        # Deterministic anti-promotion: model cannot turn visible uncertainty,
        # questions or reported speech into a direct decision.
        guarded=bool("?" in text or MODALITY_GUARDS.search(text))
        contradiction=guarded and modality=="direct_source_wording"
        if contradiction:label="unknown";modality="unknown"
        out.append(dict(window_id=ident,label=label,modality=modality,role=wins[ident]["role"],
                        locator=packet["locators"][ident],guarded=guarded,selection_downgraded=contradiction,
                        authority_verified=False,claim_verified=False,publication_ready=False))
    # A model may abstain, but omission is visible and prevents completeness claims.
    return dict(method=VERSION,source_token=current_token,model_candidates=out,
                unclassified_windows=len(wins)-len(seen),conflicting_labels= 
                any(a<=set(x["label"] for x in out if x["modality"]=="direct_source_wording") for a in
                    ({"complaint_accepted","complaint_rejected"},{"sanction_upheld","sanction_revoked"})),
                requires_independent_review=True,authority_verified=False,publication_ready=False)
