"""Owner-approved limited read-only Q2 evidence sampling. No app import.

Select public case/article pointers and already structured, bounded game facts.
No messages.text, titles, author/profile, credentials, media or model calls.
No production mutation, output stdout; operator chooses where to save it.
"""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import re
import sqlite3
import time
from collections import defaultdict,deque,Counter
from pathlib import Path

FORUM=re.compile(r"https://forum\.arizona-rp\.com/threads/([1-9][0-9]{0,19})/(?:post-([1-9][0-9]{0,19}))?")
HELP=re.compile(r"https://chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/([0-9]{6,20})-[A-Za-z0-9_-]+")
TG=re.compile(r"https://t\.me/arizona_rpcom/([1-9][0-9]{0,9})")
TOKEN=re.compile(r"[a-f0-9]{64}")
STATES={"needs_review","reply_available","same_post_agreement","conflict","official_reference","secondary_reference","unavailable"}
FORUM_FACTS={
    "game_amount_mentioned":r"[1-9][0-9]{0,18}:(?:SA\$|VC\$|AZ|currency_unspecified_dollar_symbol)",
    "auction_start_bid_mentioned":r"[1-9][0-9]{0,18}:(?:SA\$|VC\$|AZ|currency_unspecified_dollar_symbol)",
    "auction_step_mentioned":r"[1-9][0-9]{0,18}:(?:SA\$|VC\$|AZ|currency_unspecified_dollar_symbol)",
    "penalty_duration_mentioned":r"(?:ban|mute|jail|warn):[1-9][0-9]{0,5}:(?:days|hours|minutes)",
    "rule_reference_mentioned":r"[1-9][0-9]{0,2}(?:\.[0-9]{1,3}){1,3}",
    "outcome_phrase_mentioned":r"(?:accepted|approved|rejected|denied)_mentioned",
    "administrative_statement_mentioned":r"(?:penalty_correct|penalty_removed|penalty_error|staff_action|review_no_violation|partial)",
}
SUBJECTS=set("sim_auction item_market interserver anticheat battle_pass mining family auction transport inventory market performance premium bonus quest snow skin bundle penalty".split())
ACTIONS={"added","fixed","improved","increased","decreased","changed"}
MAX_POOL=5000
def _date(v):
    if not isinstance(v,str) or len(v)>40 or not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}(?:T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?(?:Z|[+-][0-9]{2}:[0-9]{2})?)?",v):return None
    try:dt.datetime.fromisoformat(v.replace("Z","+00:00"))
    except ValueError:return None
    return v

def _scope(url,eid):
    if not isinstance(url,str):return False
    m=FORUM.fullmatch(url) if eid.startswith("forum:") else HELP.fullmatch(url)
    return bool(m and m[1]==eid.split(":")[1])

def _closed(status):
    if not isinstance(status,str):return "unknown"
    if status=="Закрыта" or status.startswith("Закрыта · "):return "closed"
    if status=="Открыта" or status.startswith("Открыта · "):return "open"
    return "unknown"

def _fact(kind,value):
    if kind in FORUM_FACTS and isinstance(value,str) and re.fullmatch(FORUM_FACTS[kind],value):return dict(kind=kind,value=value)

def _forum_observations(c,tid):
    rows=c.execute("""SELECT o.post_id,o.role,o.source_date,o.token,o.shape,o.observed,
                  f.crosscheck,f.comparison
      FROM knowledge_forum_observations o
      JOIN forum_details d ON d.thread_id=o.thread_id AND d.provider=o.provider AND d.revision=o.source_revision
      JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision
      JOIN external_sources s ON s.id=d.source_id AND s.enabled=1
      LEFT JOIN forum_case_reply_observation f ON f.token=o.token
      WHERE o.thread_id=? AND o.role IN ('original_statement','reply_statement')
      AND EXISTS(SELECT 1 FROM external_refs r WHERE r.source_id=d.source_id AND r.provider=d.provider AND r.remote_id=d.thread_id)
      AND o.id=(SELECT max(i.id) FROM knowledge_forum_observations i WHERE i.provider=o.provider AND i.thread_id=o.thread_id AND i.post_id=o.post_id AND i.source_revision=o.source_revision AND i.role=o.role)
      AND (o.role<>'original_statement' OR o.post_id=d.original_id)
      ORDER BY (o.role='original_statement') DESC,(o.post_id=d.post_id) DESC,o.id DESC LIMIT 5""",(tid,)).fetchall()
    out=[]
    for pid,role,date,token,shape,observed,cross,comp in rows[:4]:
        if not re.fullmatch(r"[1-9][0-9]{0,19}",pid or "") or not TOKEN.fullmatch(token or ""):continue
        facts=[]
        if shape=="both":
            for k,v in c.execute("SELECT kind,value FROM knowledge_forum_facts WHERE token=? ORDER BY kind,value LIMIT 25",(token,)):
                if role=="reply_statement" and k=="outcome_phrase_mentioned" and (cross!="same" or comp!="same_label"):continue
                f=_fact(k,v)
                if f:facts.append(f)
        out.append(dict(url=f"https://forum.arizona-rp.com/threads/{tid}/post-{pid}",role=role,date=_date(date),date_kind="source_post_date",source_token=token,
                        observed_at=observed,representation=shape if shape in ("both","text_only","html_only","missing_or_invalid") else "unknown",
                        facts=facts,authority_verified=False))
    return out,len(rows)>4

def _auction_observations(c,tid):
    rows=c.execute("""SELECT a.post_id,a.post_date,a.revision,v.source_token,a.amount,a.currency,a.closed,a.state,v.representation
       FROM auction_checks a JOIN auction_result_evidence v ON v.post_id=a.post_id AND v.thread_id=a.thread_id AND v.revision=a.revision
       JOIN external_entries e ON e.provider='forum_result' AND e.remote_id=a.post_id AND e.revision=a.revision
       JOIN external_sources s ON s.id=a.source_id AND s.enabled=1
       WHERE a.thread_id=? AND e.url=('https://forum.arizona-rp.com/threads/'||a.thread_id||'/post-'||a.post_id)
       AND EXISTS(SELECT 1 FROM external_refs r WHERE r.source_id=a.source_id AND r.provider='forum_result' AND r.remote_id=a.post_id)
       ORDER BY a.post_date DESC LIMIT 5""",(tid,)).fetchall()
    out=[]
    for pid,date,rev,token,amount,unit,closed,state,rep in rows[:4]:
        if not re.fullmatch(r"[1-9][0-9]{0,19}",pid or "") or not TOKEN.fullmatch(token or ""):continue
        valid=state in ("agreement","partial") and rep=="both_agree" and closed==1 and re.fullmatch(r"[1-9][0-9]{0,18}",amount or "") and unit in ("SA$","VC$","AZ","$")
        facts=[dict(kind="auction_stake_mentioned",value=amount+":"+("currency_unspecified_dollar_symbol" if unit=="$" else unit))] if valid else []
        out.append(dict(url=f"https://forum.arizona-rp.com/threads/{tid}/post-{pid}",role="auction_result_statement",date=_date(date),
                        date_kind="source_post_date",source_token=token,source_revision=rev,representation=rep if rep in ("both_agree","representation_conflict","quote_or_hidden","missing_or_invalid","text_only","html_only") else "unknown",facts=facts,authority_verified=False))
    return out,len(rows)>4

def _official(c,remote):
    row=c.execute("""SELECT h.body_hash,h.effective_date,h.claims,h.shape,h.observed,e.url,e.revision
      FROM official_help_evidence h JOIN external_entries e ON e.provider='official_help' AND e.remote_id=h.article_id AND e.revision=h.revision
      JOIN external_sources s ON s.id=h.source_id AND s.enabled=1
      WHERE h.article_id=? AND EXISTS(SELECT 1 FROM external_refs r WHERE r.provider='official_help' AND r.remote_id=e.remote_id AND r.source_id=h.source_id) LIMIT 1""",(remote,)).fetchone()
    if not row:return []
    token,date,raw,shape,obs,url,rev=row
    if not _scope(url,"official:"+remote) or not TOKEN.fullmatch(token or ""):return []
    try:items=json.loads(raw) if isinstance(raw,str) and len(raw)<=100000 else []
    except ValueError:items=[]
    facts=[]
    for x in items[:12] if isinstance(items,list) else []:
        if not isinstance(x,dict) or x.get("action") not in ACTIONS or not isinstance(x.get("subjects"),list):continue
        subjects=[k for k in x["subjects"] if isinstance(k,str) and k in SUBJECTS]
        nums=[]
        for n in x.get("numerics",[])[:2] if isinstance(x.get("numerics"),list) else []:
            if isinstance(n,dict) and type(n.get("value")) is int and 0<n["value"]<=10**19 and n.get("unit") in ("SA$","VC$","AZ","%") and n.get("qualifier") in ("mentioned","upper_bound_mentioned"):
                nums.append({k:n[k] for k in ("value","unit","qualifier")})
        if subjects:facts.append(dict(kind="official_change_statement",action=x["action"],subjects=subjects,numerics=nums))
    return [dict(url=url,role="official_category_card",date=_date(date),date_kind="explicit_effective_date_not_publication",source_token=token,source_revision=rev,observed_at=obs,facts=facts,authority_verified=False)]

def export(c,*,now,limit=60,seed="q2-20261224",offset=0):
    if not c.in_transaction or c.execute("PRAGMA query_only").fetchone()[0]!=1:raise ValueError("read_only_transaction_required")
    if type(now) is not int or not 0<now<4102444800 or type(limit) is not int or not 1<=limit<=60 or not re.fullmatch(r"[a-zA-Z0-9_-]{3,64}",seed) or type(offset) is not int or offset not in (0,60,120,180,240):raise ValueError("invalid_sampling_options")
    rows=c.execute("""SELECT e.event_id,e.kind,e.revision,e.verification,d.status,
          EXISTS(SELECT 1 FROM editorial_dirty z WHERE z.event_id=e.event_id)
      FROM editorial_events e LEFT JOIN forum_details d ON e.event_id=('forum:'||d.thread_id)
      WHERE e.kind IN ('complaint','auction','official_update')
      AND EXISTS(SELECT 1 FROM editorial_members m JOIN external_entries x ON x.provider=m.provider AND x.remote_id=m.remote_id
      JOIN external_refs r ON r.provider=x.provider AND r.remote_id=x.remote_id
      JOIN external_sources s ON s.id=r.source_id AND s.enabled=1
      WHERE m.event_id=e.event_id AND x.last_seen BETWEEN ? AND ?)
      ORDER BY e.updated DESC,e.event_id LIMIT ?""",(now-7*86400,now,MAX_POOL+1)).fetchall()
    strata=defaultdict(list)
    for eid,kind,rev,state,status,dirty in rows[:MAX_POOL]:
        if not re.fullmatch(r"(?:forum:[1-9][0-9]{0,19}|official:[0-9]{6,20})",eid):continue
        label=state if state in STATES else "unknown"
        strata[(kind,_closed(status), "dirty" if dirty else label)].append((eid,rev))
    pools={k:deque(sorted(v,key=lambda x:hashlib.sha256((seed+":"+x[0]).encode()).digest())) for k,v in strata.items()}
    selected=[]
    while len(selected)<offset+limit and any(pools.values()):
        for k in sorted(pools):
            if pools[k] and len(selected)<offset+limit:selected.append((k,*pools[k].popleft()))
    out=[]
    for (kind,status,state),eid,rev in selected[offset:]:
        refs=[]
        for provider,remote,url,date,srev in c.execute("""SELECT x.provider,x.remote_id,x.url,x.published_label,x.revision
          FROM editorial_members m JOIN external_entries x ON x.provider=m.provider AND x.remote_id=m.remote_id
          WHERE m.event_id=? AND EXISTS(SELECT 1 FROM external_refs r JOIN external_sources s ON s.id=r.source_id AND s.enabled=1 WHERE r.provider=x.provider AND r.remote_id=x.remote_id)
          ORDER BY x.provider,x.remote_id LIMIT 7""",(eid,)):
            if provider in ("forum_thread","forum_candidate","forum_result","official_help") and _scope(url,eid):
                refs.append(dict(url=url,provider=provider,source_revision=srev,date=_date(date),date_kind="listing_label_not_event_date"))
        if not refs:continue
        remote=eid.split(":")[1];observations=[];truncated=False
        if state!="dirty":
            if eid.startswith("forum:"):
                observations,truncated=_forum_observations(c,remote)
                if kind=="auction":
                    more,flag=_auction_observations(c,remote);observations+=more;truncated|=flag
            else:observations=_official(c,remote)
        out.append(dict(item_id="sample:"+hashlib.sha256((seed+":"+eid).encode()).hexdigest()[:24],
                        kind=kind,case_revision=rev,thread_state=status,source_gate=state,
                        links=refs[:6],observations=observations,truncated=truncated or len(refs)>6,
                        authority_verified=False,publication_ready=False))
    return dict(method="q2_bounded_read_only_sample_v1",as_of=now,window="source_index_seen_last_7_days_not_event_date",
                pool_examined=min(MAX_POOL,len(rows)),pool_truncated=len(rows)>MAX_POOL,
                selected=len(out),requested=limit,seed=seed,offset=offset,strata=[dict(kind=k[0],thread_state=k[1],source_gate=k[2],count=len(v)) for k,v in sorted(strata.items())],
                coverage="forum_and_official_help_only; Telegram/hype/YouTube not in this sample",items=out,publication_ready=False)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--db",required=True,type=Path);p.add_argument("--limit",type=int,default=60)
    p.add_argument("--seed",default="q2-20261224");p.add_argument("--offset",type=int,default=0)
    args=p.parse_args()
    path=args.db.resolve(strict=True)
    with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=3) as c:
        c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
        result=export(c,now=int(time.time()),limit=args.limit,seed=args.seed,offset=args.offset)
    print(json.dumps(result,ensure_ascii=False,separators=(",",":")))

if __name__=="__main__":main()
