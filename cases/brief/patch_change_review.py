"""F05: prioritize separate retained patch-card statements, not inferred effects.

Uses already-extracted typed claims in the current official_help packet.
No raw article, fetch, model, event splitting, legacy outline or global score
changes. Offsets/hashes identify retained fragments, not distinctive prose.
"""
import re
from .dependencies import digest,TOKEN
from .observed import _fact,HELP

ACTIONS={"added":"добавление","fixed":"исправление","improved":"улучшение","increased":"повышение","decreased":"снижение","changed":"изменение"}
SUBJECTS={"sim_auction":"SIM-аукцион","item_market":"Item Market","interserver":"межсерверные перелёты","anticheat":"античит","battle_pass":"боевой пропуск","mining":"майнинг","family":"семьи","auction":"аукционы","transport":"транспорт","inventory":"предметы","market":"рынок","performance":"производительность","premium":"премиум","bonus":"бонусы","quest":"задания","snow":"снег","skin":"скины","bundle":"наборы","penalty":"наказания"}
GROUPS={
   "economy":{"sim_auction","item_market","auction","market","mining","premium","bonus"},
   "gameplay":{"inventory","transport","quest","battle_pass","interserver","family"},
   "service":{"performance","anticheat","penalty"},
   "content":{"snow","skin","bundle"},
}
GROUP_PRIORITY={"economy":3,"gameplay":3,"service":2,"content":1}
QUESTIONS={
   "economy":"Сверить точные торговые условия, ограничения или числовые параметры; не приписывать сумму одному из нескольких объектов.",
   "gameplay":"Установить конкретную механику, условия применения и кому это может быть полезно.",
   "service":"Проверить версию, условия воспроизведения и фактический результат изменения.",
   "content":"Сверить состав контента, способ получения и доступность; не обещать выдачу.",
}
ROW_KEYS={"action","subjects","numerics","offset","source_hash"}
SELECT_KEYS={"source_hash","focus","evidence_ref","question"}
MAX_CLAIMS=60
MAX_SELECTED=4

def valid_claim(v):
    if not isinstance(v,dict) or set(v)!=ROW_KEYS or not isinstance(v["action"],str) or v["action"] not in ACTIONS:return False
    subjects=v["subjects"];numbers=v["numerics"];offset=v["offset"];token=v["source_hash"]
    if not isinstance(subjects,list) or not 1<=len(subjects)<=4 or not all(isinstance(s,str) and s in SUBJECTS for s in subjects) or len(set(subjects))!=len(subjects):return False
    if not isinstance(numbers,list) or len(numbers)>4:return False
    if not isinstance(offset,list) or len(offset)!=2 or not all(type(x) is int for x in offset) or not 0<=offset[0]<offset[1]<=128000 or offset[1]-offset[0]>350:return False
    if not isinstance(token,str) or not TOKEN.fullmatch(token):return False
    for n in numbers:
        if not isinstance(n,dict) or set(n)!={"value","unit","qualifier"} or type(n["value"]) is not int or not 1<=n["value"]<=10**19 or n["unit"] not in ("SA$","VC$","AZ","%") or n["qualifier"] not in ("mentioned","upper_bound_mentioned") or n["unit"]=="%" and n["value"]>1000:return False
    return True

def focus(v):
    groups=[g for g,ss in GROUPS.items() if any(s in ss for s in v["subjects"])]
    return sorted(groups,key=lambda g:(-GROUP_PRIORITY[g],g))[0]

def priority(v):
    return (-GROUP_PRIORITY[focus(v)],-int(bool(v["numerics"])),
            -int(v["action"] in ("changed","increased","decreased","fixed")),
            v["offset"][0],v["source_hash"])

def selected_claims(rows):
    # At least one representative per available high-priority theme before
    # extras; same-topic follow-ons do not swamp distinct changes.
    ordered=sorted(rows,key=priority);selected=[];seen=set()
    for r in ordered:
        g=focus(r)
        if g not in seen:
            selected.append(r);seen.add(g)
            if len(selected)==MAX_SELECTED:return selected
    for r in ordered:
        if r not in selected:selected.append(r)
        if len(selected)==MAX_SELECTED:break
    return selected

def statement(row):
    if not valid_claim(row):raise ValueError("invalid_patch_claim")
    text="Официальная карточка упоминает "+ACTIONS[row["action"]]+"; тема: "+", ".join(SUBJECTS[s] for s in row["subjects"])+"."
    for n in row["numerics"][:2]:
        text+=" В том же фрагменте указано "+("до " if n["qualifier"]=="upper_bound_mentioned" else "")+format(n["value"],",").replace(","," ")+" "+n["unit"]+"."
    return text

def _normalize(raw):
    candidates=[];invalid=0
    for x in raw:
        try:
            row={k:x[k] for k in ROW_KEYS}
            if not valid_claim(row):raise ValueError("invalid_claim")
        except (ValueError,TypeError,KeyError):invalid+=1;continue
        candidates.append(row)
    # Exact repeated fragment hashes count once; same hash with inconsistent
    # typed meaning is invalid as a whole. Reject overlapping retained spans
    # rather than treating ambiguous excerpts as independent changes.
    by={}
    for x in candidates:by.setdefault(x["source_hash"],[]).append(x)
    dedup=[];duplicates=0
    for values in by.values():
        basis={k:v for k,v in values[0].items() if k!="offset"}
        if any({k:v for k,v in x.items() if k!="offset"}!=basis for x in values[1:]):
            invalid+=len(values);continue
        dedup.append(min(values,key=lambda x:x["offset"]));duplicates+=len(values)-1
    overlap=set()
    for i,a in enumerate(dedup):
        for j in range(i+1,len(dedup)):
            b=dedup[j]
            if a["offset"][0]<b["offset"][1] and b["offset"][0]<a["offset"][1]:overlap.update((i,j))
    invalid+=len(overlap)
    rows=sorted((r for i,r in enumerate(dedup) if i not in overlap),key=lambda x:(x["offset"],x["source_hash"]))
    return rows,invalid,duplicates

def _source(packet):
    url=packet["url"];rev=packet["source_revision"];token=packet["source_token"];date=packet["effective_date"]
    if not isinstance(url,str) or not HELP.fullmatch(url) or type(rev) is not int or not 1<=rev<=2**31-1 or not isinstance(token,str) or not TOKEN.fullmatch(token) or not isinstance(date,str) or not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}",date):raise ValueError("invalid_patch_source")
    if packet.get("method")!="official_listing_evidence_v1" or packet.get("publication_ready") is not False or packet.get("recent_explicit_effective") is not True:raise ValueError("invalid_patch_packet")
    return dict(url=url,revision=rev,source_token=token,effective_date=date)

def components(source,rows,base_facts):
    selected=[];extra=[]
    pool_token=digest([source,rows])
    for r in selected_claims(rows):
        # A distinct binding to the exact retained revision and fragment
        # position. Do not reuse a more weakly bound old outline reference.
        text=statement(r)
        ref=digest([pool_token,source["source_token"],source["revision"],r["source_hash"],r["offset"],"patch_selection"])[:24]
        extra.append(_fact(ref,"patch_selection",text,source["url"],source["source_token"],source["effective_date"],"explicit_effective_date"))
        g=focus(r);selected.append(dict(source_hash=r["source_hash"],focus=g,evidence_ref=ref,question=QUESTIONS[g]))
    return selected,extra

def build_review(packet,base_facts):
    source=_source(packet);raw=packet["claims"]
    if not isinstance(raw,list) or not 1<=len(raw)<=MAX_CLAIMS:raise ValueError("patch_claim_bound")
    rows,invalid,duplicates=_normalize(raw);selected,extra=components(source,rows,base_facts)
    out=dict(schema="patch_change_review.v1",source=source,retained_claim_count=len(raw),
             invalid_claim_count=invalid,duplicate_claim_count=duplicates,
             candidate_count=len(rows),retained_limit_reached=len(raw)==MAX_CLAIMS,
             candidate_rows=rows,selected=selected,implementation_verified=False,
             independent_confirmation=False,publication_ready=False,article_coverage_known=False)
    return out,extra

def validate_review(card):
    review=card["patch_change_review"]
    if not isinstance(review,dict) or set(review)!={"schema","source","retained_claim_count","invalid_claim_count","duplicate_claim_count","candidate_count","retained_limit_reached","candidate_rows","selected","implementation_verified","independent_confirmation","publication_ready","article_coverage_known"} or review["schema"]!="patch_change_review.v1" or any(review[x] is not False for x in ("implementation_verified","independent_confirmation","publication_ready","article_coverage_known")):
        raise ValueError("invalid_patch_review")
    source=review["source"];rows=review["candidate_rows"]
    if not isinstance(source,dict) or set(source)!={"url","revision","source_token","effective_date"} or type(source["revision"]) is not int or not 1<=source["revision"]<=2**31-1 or not isinstance(source["url"],str) or not HELP.fullmatch(source["url"]) or card["key"]!="official:"+HELP.fullmatch(source["url"])[1]:
        raise ValueError("unbound_patch_source")
    count,invalid,dup,valid=(review[k] for k in ("retained_claim_count","invalid_claim_count","duplicate_claim_count","candidate_count"))
    if not all(type(x) is int and 0<=x<=MAX_CLAIMS for x in (count,invalid,dup,valid)) or not 1<=count<=MAX_CLAIMS or invalid+dup+valid!=count or type(review["retained_limit_reached"]) is not bool or review["retained_limit_reached"]!=(count==MAX_CLAIMS):
        raise ValueError("invalid_patch_counts")
    if not isinstance(rows,list) or len(rows)!=valid or not all(valid_claim(x) for x in rows) or _normalize(rows)!=(rows,0,0):
        raise ValueError("invalid_patch_candidate_rows")
    base=[f for f in card["facts"] if f["section"]!="patch_selection"];actual=[f for f in card["facts"] if f["section"]=="patch_selection"]
    dates=[f for f in base if f["section"]=="date"]
    if len(dates)!=1 or any(dates[0][k]!=source[q] for k,q in (("source_url","url"),("source_token","source_token"),("source_date","effective_date"))) or not all(f["source_token"]==source["source_token"] and f["source_url"]==source["url"] and f["source_date"]==source["effective_date"] for f in base):
        raise ValueError("unbound_patch_source_facts")
    selected,extra=components(source,rows,base)
    if review["selected"]!=selected or actual!=extra:raise ValueError("unbound_patch_selection")
    return review
