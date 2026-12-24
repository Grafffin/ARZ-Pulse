"""P52/P53: private read-only drafts from current observed research cards.
Deterministic attributed sentences, no generative prose or model, no publication.
A digest binds the complete current projection, including conflicts and gaps.
"""
from __future__ import annotations
from datetime import datetime,date
import re
from .dependencies import digest,dependency_map,TOKEN,REF
from .observed import FORUM,HELP,TG
from .auction_schedule import valid_time

VERSION="observed-draft-1"
KINDS={"auction","official_story","official_update","complaint"}
GROUPS={
 "complaint":("original","current_reply","other_reply"),
 "auction":("opening","result"),
 "official_story":("announced_start_date","announced_end_date","bonus_rule","reward_vehicle_mentioned","channel_promo_teaser_level","promo_code_issued"),
 "official_update":("date","changes"),
}
MAX_SENTENCES=24
AMOUNT=r"[1-9][0-9]{0,2}(?: [0-9]{3}){0,6}"
CURRENCY=r"(?:SA\$|VC\$|AZ|\$ \(тип валюты не указан\))"
ALIAS=r"[A-Za-z][A-Za-z0-9]{1,17}_[A-Za-z][A-Za-z0-9]{1,17}"
DATE=r"20[0-9]{2}-[0-9]{2}-[0-9]{2}"

def _date(value):
    if not isinstance(value,str) or not re.fullmatch(DATE,value):return False
    try:date.fromisoformat(value);return True
    except ValueError:return False

def _source_date(value):
    if not isinstance(value,str) or not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}(?:T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?(?:Z|[+-][0-9]{2}:[0-9]{2})?)?",value):return False
    try:datetime.fromisoformat(value.replace("Z","+00:00"));return True
    except ValueError:return False

def _money(value,limit=10**19-1):
    try:return bool(re.fullmatch(AMOUNT,value) and 0<int(value.replace(" ",""))<=limit)
    except (ValueError,TypeError):return False

def _bound_text(value):
    return isinstance(value,str) and 1<=len(value)<=1200 and not any(ord(ch)<32 for ch in value)

def _valid_fact(f,kind,key):
    if not isinstance(f,dict) or not isinstance(f.get("ref"),str) or not REF.fullmatch(f["ref"]) or not isinstance(f.get("source_token"),str) or not TOKEN.fullmatch(f["source_token"]) or f.get("status")!="source_statement_only" or f.get("section") not in GROUPS[kind] or not _bound_text(f.get("attributed_text")) or not _source_date(f.get("source_date")):
        return False
    url=f.get("source_url")
    if not isinstance(url,str):return False
    if kind in ("auction","complaint"):
        m=FORUM.fullmatch(url)
        return bool(m and key=="forum:"+m[1] and f.get("date_kind")=="source_post_date")
    if kind=="official_update":
        m=HELP.fullmatch(url)
        return bool(m and key=="official:"+m[1] and f.get("date_kind")=="explicit_effective_date" and _date(f["source_date"]))
    return bool(TG.fullmatch(url) and f.get("date_kind")=="source_post_date")

def observed_dependency_map(card):
    if not isinstance(card,dict) or card.get("schema")!="observed_research_card.v1" or card.get("publication_ready") is not False or card.get("model_used") is not False or card.get("authority_verified") is not False or card.get("digest")!=digest({k:v for k,v in card.items() if k!="digest"}):
        raise ValueError("invalid_observed_card")
    kind,key,rev=card.get("kind"),card.get("key"),card.get("revision")
    if kind not in KINDS-{"complaint"} or not isinstance(key,str):
        raise ValueError("invalid_genre")
    if kind=="official_story":
        if not re.fullmatch(r"[a-f0-9]{32}",key) or not isinstance(rev,str) or not TOKEN.fullmatch(rev):raise ValueError("invalid_story_revision")
    elif type(rev) is not int or rev<1:raise ValueError("invalid_event_revision")
    facts=card.get("facts")
    if not isinstance(facts,list) or not 1<=len(facts)<=100 or not all(_valid_fact(f,kind,key) for f in facts) or len({f["ref"] for f in facts})!=len(facts):
        raise ValueError("invalid_observed_facts")
    # Same token cannot attest a different source URL/date in a projection.
    sources={};expected={}
    for f in facts:
        k=(f["source_url"],f["source_token"],f["source_date"],f["date_kind"])
        if f["source_token"] in sources and sources[f["source_token"]]!=k:raise ValueError("ambiguous_source_token")
        sources[f["source_token"]]=k;expected.setdefault(k,set()).add(f["ref"])
    timeline=card.get("timeline")
    if not isinstance(timeline,list) or len(timeline)>100:raise ValueError("invalid_timeline")
    actual={}
    for x in timeline:
        if not isinstance(x,dict) or set(x)!={"source_url","source_token","source_date","date_kind","refs"} or not isinstance(x["refs"],list) or not all(isinstance(r,str) for r in x["refs"]) or len(set(x["refs"]))!=len(x["refs"]):raise ValueError("invalid_timeline_entry")
        k=(x["source_url"],x["source_token"],x["source_date"],x["date_kind"])
        if k in actual:raise ValueError("duplicate_timeline_entry")
        actual[k]=set(x["refs"])
    if actual!=expected:raise ValueError("timeline_not_bound")
    if not isinstance(card.get("conflicts"),list) or not isinstance(card.get("missing"),list) or not all(isinstance(x,str) for x in card["missing"]):raise ValueError("invalid_missing_or_conflict")
    all_refs={f["ref"] for f in facts}
    for x in card["conflicts"]:
        if not isinstance(x,dict) or not isinstance(x.get("refs"),list) or not all(isinstance(r,str) for r in x["refs"]) or not set(x["refs"])<=all_refs:raise ValueError("unbound_conflict")
    return dict(schema="observed_projection_dependencies.v1",
                projection_token=digest({k:v for k,v in card.items() if k not in ("digest","as_of")}),
                source_tokens=sorted(sources),authority_verified=False,publication_ready=False)

COMPLAINT_DECISION={
 "accepted_mentioned":"жалоба названа принятой","rejected_mentioned":"жалоба названа отклонённой",
 "denied_mentioned":"сформулирован отказ","approved_mentioned":"сформулировано одобрение",
 "penalty_correct":"наказание названо обоснованным","penalty_removed":"сказано о снятии наказания",
 "penalty_error":"наказание названо ошибочным","staff_action":"упомянуто действие в отношении администратора",
 "review_no_violation":"сказано, что нарушений не выявлено","partial":"сформулировано частичное решение",
}
def _complaint(f):
    kind,value=f.get("typed_kind"),f.get("typed_value");section=f["section"]
    if not isinstance(value,str):return None
    prefix={"original":"В исходном заявлении ","current_reply":"В выбранном ответе ","other_reply":"В другом ответе "}[section]
    modality="reported_context"
    if kind=="penalty_duration_mentioned":
        m=re.fullmatch(r"(ban|mute|jail|warn):([1-9][0-9]{0,5}):(days|hours|minutes)",value)
        if not m:return None
        text=prefix+"упомянут срок "+{"ban":"блокировки","mute":"мута","jail":"деморгана","warn":"предупреждения"}[m[1]]+": "+m[2]+" "+{"days":"дн.","hours":"ч.","minutes":"мин."}[m[3]]
        modality="reported_duration_not_execution"
    elif kind=="rule_reference_mentioned" and re.fullmatch(r"[1-9][0-9]{0,2}(?:\.[0-9]{1,3}){1,3}",value):
        text=prefix+"упомянут пункт правил "+value
        modality="reported_rule_not_applicability"
    elif kind in ("outcome_phrase_mentioned","administrative_statement_mentioned") and value in COMPLAINT_DECISION and section=="current_reply":
        text=prefix+COMPLAINT_DECISION[value]
        modality="current_reply_statement_not_verified_decision"
    else:return None
    if text!=f["attributed_text"]:return None
    return [(text,modality)]

def _auction(f):
    text=f["attributed_text"];section=f["section"]
    if section=="opening":
        m=re.fullmatch(r"В первом посте (указана начальная ставка|указан шаг ставки): ("+AMOUNT+r") ("+CURRENCY+r")",text)
        if m and _money(m[2]):return [(text,"reported_start_price" if m[1]=="указана начальная ставка" else "reported_bid_step")]
        m=re.fullmatch(r"В первом посте (начало|окончание): ("+DATE+r" [0-9]{2}:[0-9]{2}[+-][0-9]{2}:[0-9]{2}) \(время указано источником\)",text)
        if m:
            stamp=valid_time(m[2].replace(" ","T"))
            if stamp is not None and -720<=stamp.utcoffset().total_seconds()/60<=840:return [(text,"reported_opening_schedule_not_final")]
        if re.fullmatch(r"В первом посте игровой объект: (?:дом|бизнес|киоск|отель) №[1-9][0-9]{0,8}",text):return [(text,"reported_game_object_not_ownership")]
        if re.fullmatch(r"В первом посте указан раунд №[1-9][0-9]{0,2}",text):return [(text,"reported_round_not_verified")]
    else:
        m=re.fullmatch(r"В тексте поста назван победитель ("+ALIAS+r"); указана ставка ("+AMOUNT+r") ("+CURRENCY+r")",text)
        if m and _money(m[2]):
            # One source, two distinct facts. Do not equate reported winner
            # or amount with final ownership, transfer or paid money.
            return [("В тексте поста назван победитель "+m[1],"reported_winner_not_transfer"),
                    ("В том же сообщении указана итоговая ставка "+m[2]+" "+m[3],"reported_result_amount_not_payment")]
    return None

ACTIONS={"добавление","исправление","улучшение","повышение","снижение","изменение"}
SUBJECTS={"SIM-аукцион","Item Market","межсерверные перелёты","античит","боевой пропуск","майнинг","семьи","аукционы","транспорт","предметы","рынок","производительность","премиум","бонусы","задания","снег","скины","наборы","наказания"}
def _official_update(f):
    text=f["attributed_text"]
    if f["section"]=="date":
        m=re.fullmatch(r"В официальной карточке указана дата доступности: ("+DATE+r")",text)
        if m and _date(m[1]) and m[1]==f["source_date"]:return [(text,"reported_effective_date_not_publication")]
        return None
    m=re.fullmatch(r"Официальная карточка упоминает ([а-яё]+); тема: ([^.]+)\.(.*)",text)
    if not m or m[1] not in ACTIONS or not all(x in SUBJECTS for x in m[2].split(", ")):return None
    rows=[("Официальная карточка упоминает "+m[1]+"; тема: "+m[2]+".","reported_patch_statement_not_implementation")]
    tail=m[3]
    pattern=re.compile(r" В том же фрагменте указано (до )?("+AMOUNT+r") (SA\$|VC\$|AZ|%)\.")
    while tail:
        q=pattern.match(tail)
        if not q or len(rows)>=3 or not _money(q[2],10**19):return None
        rows.append((q[0].strip(),"mentioned_upper_bound_not_assigned" if q[1] else "mentioned_numeric_not_assigned"));tail=tail[q.end():]
    return rows

def _official_story(f):
    text=f["attributed_text"];section=f["section"]
    if section in ("announced_start_date","announced_end_date"):
        label="начала" if section=="announced_start_date" else "окончания"
        m=re.fullmatch(r"В официальном посте указана дата "+label+r": ("+DATE+r")",text)
        if m and _date(m[1]):return [(text,"announced_calendar_date_not_execution")]
    elif section=="bonus_rule":
        m=re.fullmatch(r"В официальном посте указан множитель ×([1-9][0-9]{0,2}); условия: (.+)",text)
        if m and int(m[1])<=100:
            # Exact labels (one label includes a comma); no additional text.
            pat=re.compile(r"(возраст аккаунта больше дней|уровень от|упомянутый срок неактивности, дней): (0|[1-9][0-9]{0,4})(?:, |$)")
            pos=0;seen=set()
            while pos<len(m[2]):
                q=pat.match(m[2],pos)
                if not q or q[1] in seen or int(q[2])>10000:break
                seen.add(q[1]);pos=q.end()
            if pos==len(m[2]) and seen and not m[2].endswith(", "):return [(text,"announced_conditions_not_entitlement")]
    elif section=="reward_vehicle_mentioned" and len(text)<=180 and re.fullmatch(r"В официальном посте упомянута награда: [A-Za-z0-9]+(?:[ -][A-Za-z0-9]+){1,4}; получение не подтверждено\.",text):return [(text,"announced_reward_not_received")]
    elif section=="channel_promo_teaser_level" and re.fullmatch(r"В официальном посте обещан промокод за уровень канала: [1-9][0-9]{0,5}; выдача не подтверждена\.",text):return [(text,"announced_promo_not_issued")]
    elif section=="promo_code_issued" and re.fullmatch(r"Официальный пост сообщает о выдаче промокода [A-Za-z0-9_-]{3,32}; актуальность кода не подтверждена\.",text):return [(text,"reported_promo_validity_unknown")]
    return None

def build_observed_draft(card,dependencies):
    """Call only for current read-only DB projection. No input from a user/model."""
    if not isinstance(card,dict) or not isinstance(dependencies,dict):raise ValueError("invalid_observed_input")
    complaint=card.get("schema")=="complaint_research_dto.v1"
    if complaint:
        expected=dependency_map(card);kind="complaint";key=card["event_id"]
        facts=card["facts"]
        sources={s["source_token"]:s for s in card["sources"]}
        if not isinstance(facts,list) or len(facts)>100 or not all(_valid_fact(f,kind,key) and sources[f["source_token"]]["role"]==f["section"] and sources[f["source_token"]]["source_date"]==f["source_date"] and sources[f["source_token"]]["representation"]=="both" for f in facts):
            raise ValueError("unbound_complaint_statement")
        conflict=card["state"]=="conflict_review" or bool(card["review_checks"])
    else:
        expected=observed_dependency_map(card);kind=card["kind"];key=card["key"];facts=card["facts"]
        conflict=card["state"]=="conflict_review" or bool(card["conflicts"])
    if expected!=dependencies or card.get("state") not in ("research_only","conflict_review"):
        raise ValueError("stale_draft_projection")
    builder={"complaint":_complaint,"auction":_auction,"official_update":_official_update,"official_story":_official_story}[kind]
    missing=set(card.get("missing",[]));sentences=[];unsupported=0;omitted=0
    if conflict:missing.add("resolve_current_source_conflict")
    else:
        # Keep at least one fact from every present section before extras.
        # All available typed facts fit the normal bounded card; unusual
        # oversized inputs preserve group balance and an explicit omission.
        group_rows={g:[] for g in GROUPS[kind]}
        for f in facts:
            parsed=builder(f)
            if not parsed:unsupported+=1;continue
            chunk=[]
            for text,modality in parsed:
                chunk.append(dict(text=text,refs=[f["ref"]],source_tokens=[f["source_token"]],source_url=f["source_url"],source_date=f["source_date"],date_kind=f["date_kind"],modality=modality,group=f["section"]))
            group_rows[f["section"]].append(chunk)
        chosen={g:[] for g in GROUPS[kind]};used=0
        for g in chosen:
            if group_rows[g]:
                chunk=group_rows[g].pop(0);chosen[g].extend(chunk);used+=len(chunk)
        for g in chosen:
            for chunk in group_rows[g]:
                if used+len(chunk)<=MAX_SENTENCES:chosen[g].extend(chunk);used+=len(chunk)
                else:omitted+=1
        sentences=[s for g in GROUPS[kind] for s in chosen[g]]
        if unsupported:missing.add("unsupported_current_statement")
        if omitted:missing.add("draft_sentence_limit")
        if not sentences:missing.add("direct_statement_missing")
        if kind=="auction":missing.add("ownership_not_inferred")
        elif kind.startswith("official"):missing.add("event_execution_not_verified")
    out=dict(schema="observed_editorial_draft.v1",version=VERSION,kind=kind,key=key,revision=card["revision"],
             projection_token=expected["projection_token"],source_tokens=expected["source_tokens"],state="blocked" if conflict else "research_summary" if sentences else "watch",
             sentences=sentences,missing=sorted(missing),unsupported_facts=unsupported,omitted_facts=omitted,
             publication_ready=False,model_used=False,independent_confirmation=False)
    out["digest"]=digest(out)
    return out

def still_valid(previous,card,dependencies):
    try:return previous==build_observed_draft(card,dependencies)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):return False
