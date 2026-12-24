"""Deterministic next checks for CaseV1. No identity search or execution.

Planner consumes already validated case-local evidence. It never invents a URL,
name, account match or authority. Capability flags mean the specific provider
route has been separately approved; default = no external calls.
"""
from __future__ import annotations
import hashlib
import json
import re

CAPS={"local_index","exact_reply","exact_case_reference","dated_official_rule","case_game_scope","public_case_context","asset_reference","list_reference","authorized_media"}
CURRENT={"reported","verified","disputed"}

def _refs(rows,ev,limit=12):
    return sorted({r for row in rows for r in row if r in ev and ev[r]["state"]=="current"})[:limit]

def research_checks(packet,*,capabilities=()):
    if not isinstance(packet,dict) or packet.get("schema_version")!="case.v1" or packet.get("publication_ready") is not False:
        raise ValueError("case_required")
    caps=set(capabilities)
    if not caps<=CAPS:raise ValueError("unknown_capability")
    # Called after CaseV1 source normalization; hard fail on incomplete shape.
    ev={e["id"]:e for e in packet["evidence"]}
    if len(ev)!=len(packet["evidence"]):raise ValueError("duplicate_evidence")
    cur=[c for c in packet["claims"] if c["state"] in CURRENT and c["evidence_refs"] and all(r in ev and ev[r]["state"]=="current" for r in c["evidence_refs"])]
    anchor=_refs([packet["trigger"]["evidence_refs"]],ev)
    refs=lambda claims:_refs([c["evidence_refs"] for c in claims],ev)
    rows=[]
    def add(kind,priority,reason,proof,cap=None,proven=True):
        allowed=proven and (cap is None or cap in caps)
        rows.append(dict(id="check:"+kind,kind=kind,state="due" if allowed else "blocked",priority=priority,evidence_refs=proof,
                         reason=reason if allowed else reason+" Требуется допуск/доказательство."))
    if not anchor:
        add("verify_anchor",100,"Актуальная версия исходного сообщения недоступна.",[],proven=False)
        return rows
    if any(x["state"]=="unresolved" for x in packet["conflicts"]):
        add("review_conflict",100,"Сверить только конфликтующие текущие источники; не выбирать по популярности.",
            _refs([x["evidence_refs"] for x in packet["conflicts"] if x["state"]=="unresolved"],ev))
    decisions=[c for c in cur if c["predicate"]=="decision"]
    verified=[c for c in decisions if c["state"]=="verified" and c["value"].get("scope")=="sanction" and c["value"].get("outcome") in ("imposed","upheld","changed","revoked")]
    if not verified:
        add("verify_anchor",99,"Сверить содержание и полномочия автора на дату события.",refs(decisions) or anchor)
        if packet["trigger"]["kind"] in ("complaint","sanction_statement","appeal") and not decisions:
            add("read_current_reply",95,"Проверить только текущий ответ в исходной теме, не считать закрытие решением.",anchor,"exact_reply")
    appeals=[c for c in cur if c["predicate"]=="appeal" and isinstance(c["value"].get("case_link"),str) and
             (re.fullmatch(r"https://forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/(?:post-[1-9][0-9]{0,19})?",c["value"]["case_link"]) or
              packet.get("mode")=="synthetic" and re.fullmatch(r"https://example\.invalid/fixture/[a-zA-Z0-9_.-]+",c["value"]["case_link"]))]
    if appeals:
        add("follow_exact_case_reference",93,"Проверить указанную в деле прямую ссылку на апелляцию; не искать по нику.",refs(appeals),"exact_case_reference")
    rules=[c for c in cur if c["predicate"]=="rule"]
    dated=[c for c in rules if c["state"]=="verified" and c["value"].get("version") and c["value"].get("effective_from",{}).get("utc") is not None]
    # A reference is not itself an allegation of a violation.
    if rules and not dated:
        add("compare_rule_at_event",84,"Сверить явно упомянутый пункт с редакцией правила на дату события.",refs(rules),"dated_official_rule")
    add("search_local_case_index",80,"Проверить локальный индекс только по точным идентификаторам текущих источников дела.",anchor,"local_index")
    char=packet.get("character_ref");server=packet.get("server")
    identity_refs=_refs([char["evidence_refs"]] if char else [],ev)
    server_refs=_refs([server["evidence_refs"]] if server else [],ev)
    # Even a spelling match cannot authorize wider search. Only a current
    # stable game ID attested in the case and known server can gate context.
    stable=bool(char and char["method"]=="stable_game_id" and char["game_id"] and identity_refs and server and server_refs)
    if not stable:
        add("verify_game_scope",76,"Сверить только явную игровую область исходного дела; не искать другие аккаунты.",identity_refs or anchor,"case_game_scope")
    def matched(c):
        return bool(char and server and c.get("subject")==char["ref"] and c.get("server_key")==server["key"])
    context=[c for c in cur if c["predicate"] in ("role","achievement") and c["state"]!="verified"]
    if context:
        add("verify_public_case_context",65,"Сверить конкретную упомянутую игровую роль в источнике на дату события.",refs(context),"public_case_context",stable and all(matched(c) for c in context))
    assets=[c for c in cur if c["predicate"] in ("asset_relation","asset_valuation") and c["state"]!="verified"]
    if assets:
        add("verify_asset_reference",63,"Сверить только конкретный актив, сервер, право владения на дату и валюту.",refs(assets),"asset_reference",stable and all(matched(c) for c in assets))
    lists=[c for c in cur if c["predicate"]=="list_entry" and c["state"]!="verified"]
    if lists:
        add("verify_list_reference",62,"Сверить явно указанный игровой список, актуальность записи и область действия.",refs(lists),"list_reference",stable and all(matched(c) for c in lists))
    videos=[c for c in cur if c["predicate"]=="video_pointer" and c["state"]!="verified"]
    if videos:
        add("verify_video_pointer",60,"Сверить прямую ссылку и разрешённый материал; название не доказывает содержание.",refs(videos),"authorized_media")
    return sorted(rows,key=lambda r:(-r["priority"],r["id"]))[:12]

def plan_digest(packet,checks):
    """Exact revision-pointer binding for an offline work order, not a grant."""
    value=dict(case_id=packet["case_id"],input_digest=packet["input_digest"],checks=checks)
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
