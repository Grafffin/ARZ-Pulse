"""Normalize authorized targeted-forum evidence, without new requests or identity guesses."""
import re
from urllib.parse import urlsplit

ID=re.compile(r"[1-9][0-9]{0,18}$")
GAME_NICK=r"[A-Za-z][A-Za-z0-9-]{1,22}_[A-Za-z][A-Za-z0-9-]{1,22}"
# The forum's form labels are observed with colon, double colon, or no colon.
FIELDS={
    "subject":re.compile(rf'^\s*Ваш игровой ник(?:\s*:\s*|\s+)["«]?({GAME_NICK})["»]?\s*$',re.I),
    "admin":re.compile(rf'^\s*Игровой ник администратора(?:\s*:\s*|\s+)["«]?({GAME_NICK})["»]?\s*$',re.I),
    "accused":re.compile(rf'^\s*Игровой ник нарушителя(?:\s*:\s*|\s+)["«]?({GAME_NICK})["»]?\s*$',re.I),
}
DURATION=re.compile(r"(?i)\b(?:бан(?:а)?|блокировк[ауеи]|мут(?:а)?)\s*(?:на\s+)?(\d{1,5})\s*(дней|дня|день|суток|сутки|часов|часа|час|минут|минуты|минуту)\b")
REPEAT=re.compile(r"(?i)\bпри\s+повторн\w+\s+нарушен\w+\b")
WINDOW=re.compile(r"(?i)\bв течение\s+(\d{1,5})\s*(дней|дня|суток)\b")
RULE_CONTEXT=re.compile(r"(?i)(?:^\s*(?:пункт|по пункту|правило)\s*|\bпункту правил\b|\b[1-9]\d{0,2}\.\d{1,3}\s|→)")
CAUSE=re.compile(r"(?i)^\s*Причина(?: наказания)?\s*:+\s*(.{1,100})\s*$")
VALID_CAUSE={"jailbot":"jailbot","чсп":"чсп","оск род":"оск род","бот":"бот","чит":"чит"}

def canonical(url,tid):
    if not isinstance(url,str) or not isinstance(tid,str) or not ID.fullmatch(tid):return None
    u=urlsplit(url)
    if u.scheme!="https" or u.netloc!="forum.arizona-rp.com" or u.query or u.fragment:return None
    if not re.fullmatch(rf"/threads/{tid}/(?:post-[1-9][0-9]{{0,18}})?/?",u.path):return None
    return url

def roles(original):
    supplied=original.get("claimed_game_roles") or {}
    lines=original.get("game_excerpts") or []
    result={};conflicts=[]
    for key,p in FIELDS.items():
        candidates={m.group(1) for s in lines if isinstance(s,str) for m in [p.fullmatch(s)] if m}
        if isinstance(supplied.get(key),str) and re.fullmatch(GAME_NICK,supplied[key]):candidates.add(supplied[key])
        folded={x.casefold() for x in candidates}
        if len(folded)==1:result[key]=sorted(candidates)[0]
        elif len(folded)>1:conflicts.append(key)
    return result,conflicts

def durations(lines,source_role):
    facts=[]
    clauses=[piece.strip() for line in lines if isinstance(line,str) and len(line)<=500 for piece in re.split(r"(?<=[.!?])\s+",line)]
    for line in clauses:
        matches=list(DURATION.finditer(line))
        if not matches:continue
        conditional=bool(REPEAT.search(line))
        rule=bool(RULE_CONTEXT.search(line)) or conditional
        for i,m in enumerate(matches):
            context="mentioned"
            if rule:context="rule_base" if i==0 else "rule_repeat" if conditional else "rule_context"
            elif source_role=="original_statement":context="reported_sanction"
            elif re.search(r"(?i)(?:\b(?:получит|выдан|назначен)\b|^\s*наказание\s*:)",line):context="announced_or_reported_sanction"
            n=int(m[1]);unit="days" if m[2].lower().startswith(("д","сут")) else "hours" if m[2].lower().startswith("час") else "minutes"
            facts.append({"kind":context,"value":n,"unit":unit})
        w=WINDOW.search(line)
        if conditional and w:facts.append({"kind":"repeat_window","value":int(w[1]),"unit":"days"})
    return facts

def normalize(case):
    tid=case.get("thread_id")
    if case.get("stage")!="case" or case.get("scope_verified") is not True or not isinstance(tid,str) or not ID.fullmatch(tid):
        return {"status":"scope_unknown","publication_ready":False}
    original=case.get("original")
    if not isinstance(original,dict) or not canonical(original.get("url"),tid):
        return {"status":"no_original","thread_id":tid,"publication_ready":False}
    r,conf=roles(original);lines=original.get("game_excerpts") or []
    causes={VALID_CAUSE[m.group(1).casefold().strip()] for line in lines if isinstance(line,str) for m in [CAUSE.fullmatch(line)] if m and m.group(1).casefold().strip() in VALID_CAUSE}
    posts=[];seen=set()
    for p in case.get("posts") or []:
        if not isinstance(p,dict):continue
        url=canonical(p.get("url"),tid)
        if not url or url in seen:continue
        seen.add(url)
        text=p.get("game_excerpts") or []
        posts.append({"source_url":url,"date":p.get("date"),"body_state":"visible_game_excerpt" if any(isinstance(x,str) and x.strip() for x in text) else "no_extracted_game_excerpt","durations":durations(text,"reply_statement"),"authority_verified":False})
    return {"status":"research" if case.get("closed") is True else "wait_for_reply","thread_id":tid,"server":case.get("server"),
            "source_url":original["url"],"game_roles":r,"role_conflicts":conf,"cause":next(iter(causes)) if len(causes)==1 else None,
            "original_duration_claims":durations(lines,"original_statement"),"reply_observations":posts,
            "prefix_as_observed":case.get("prefix"),"closed":case.get("closed"),"authority_verified":False,"publication_ready":False}

def candidate_link(a,b):
    """Never merge or infer alias identity; same explicit game scope is only a lead."""
    if a.get("thread_id")==b.get("thread_id") or a.get("server")!=b.get("server"):return {"link":"not_established"}
    x=a.get("game_roles",{}).get("subject");y=b.get("game_roles",{}).get("subject")
    if not x or not y or x.casefold()!=y.casefold() or a.get("role_conflicts") or b.get("role_conflicts"):return {"link":"not_established"}
    ca,cb=a.get("cause"),b.get("cause")
    return {"link":"same_game_character_topic_candidate" if ca and ca==cb else "same_game_character_context_candidate",
            "server":a.get("server"),"thread_ids":[a.get("thread_id"),b.get("thread_id")],"same_sanction_verified":False}
