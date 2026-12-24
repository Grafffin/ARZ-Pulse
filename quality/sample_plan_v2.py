"""Q2 V2 offline sampler: fair type pools, safe gap diagnostics, no raw bodies.

Uses V1 projection helpers; not installed in existing read-only SSH gateway.
"""
from __future__ import annotations
from collections import defaultdict,deque
import hashlib
import re
from . import sample_plan as v1
from .corpus_audit import _date_bucket

KINDS=("complaint","auction","official_update")
PER_KIND=1800
FAMILIES={"known_statement_family","decision_vocabulary_unresolved","other_text","very_short","acknowledgement_like","no_visible_text","oversize"}
CROSS={"same","changed","invalid","unknown"}
COMPARISON={"same_label","conflicting_labels","quoted_or_hidden","html_only_signal","text_only_signal","no_recognized_signal","html_unavailable","unknown"}

def choose(strata,*,seed,limit,offset=0):
    """One available item per kind per round, rotating its internal strata."""
    pools={k:deque(sorted(v,key=lambda x:hashlib.sha256((seed+":"+x[0]).encode()).digest())) for k,v in strata.items()}
    groups={kind:deque(sorted(k for k in pools if k[0]==kind and pools[k])) for kind in KINDS}
    chosen=[]
    while len(chosen)<offset+limit and any(groups.values()):
        for kind in KINDS:
            if not groups[kind] or len(chosen)>=offset+limit:continue
            key=groups[kind].popleft()
            chosen.append((key,*pools[key].popleft()))
            if pools[key]:groups[kind].append(key)
    return chosen[offset:]

def _diagnostics(c,observations,now):
    shadow_exists=bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='knowledge_forum_shadow_v7'").fetchone())
    for o in observations:
        o["date_band"]=_date_bucket(o.get("date"),o.get("date_kind"),now)
        token=o["source_token"]
        if o["role"]=="reply_statement":
            row=c.execute("SELECT body_family,crosscheck,comparison FROM forum_case_reply_observation WHERE token=?",(token,)).fetchone()
            if row:
                o["reply_diagnostics"]=dict(family=row[0] if row[0] in FAMILIES else "unknown",crosscheck=row[1] if row[1] in CROSS else "unknown",comparison=row[2] if row[2] in COMPARISON else "unknown")
        old=c.execute("SELECT count(*) FROM knowledge_forum_facts WHERE token=?",(token,)).fetchone()[0]
        o["legacy_stored_fact_count"]=int(old)
        if shadow_exists:
            row=c.execute("SELECT legacy_agreed,shadow_agreed,shadow_new,raw_only,visible_only,conflict FROM knowledge_forum_shadow_v7 WHERE token=? AND version='forum_k1_shadow_v7'",(token,)).fetchone()
            if row:o["shadow_diagnostics"]=dict(zip(("legacy_agreed","shadow_agreed","shadow_new","raw_only","visible_only","conflict"),row))
    return observations

def export(c,*,now,limit=60,seed="q2-v2-20261224",offset=0):
    if not c.in_transaction or c.execute("PRAGMA query_only").fetchone()[0]!=1:raise ValueError("read_only_transaction_required")
    if type(now) is not int or not 0<now<4102444800 or type(limit) is not int or not 1<=limit<=60 or not isinstance(seed,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{3,64}",seed) or type(offset) is not int or offset not in (0,60,120,180,240):raise ValueError("invalid_sampling_options")
    strata=defaultdict(list);coverage={}
    for kind in KINDS:
        rows=c.execute("""SELECT e.event_id,e.revision,e.verification,d.status,
                   EXISTS(SELECT 1 FROM editorial_dirty z WHERE z.event_id=e.event_id)
          FROM editorial_events e LEFT JOIN forum_details d ON e.event_id=('forum:'||d.thread_id)
          WHERE e.kind=? AND EXISTS(SELECT 1 FROM editorial_members m JOIN external_entries x ON x.provider=m.provider AND x.remote_id=m.remote_id
          JOIN external_refs r ON r.provider=x.provider AND r.remote_id=x.remote_id
          JOIN external_sources s ON s.id=r.source_id AND s.enabled=1
          WHERE m.event_id=e.event_id AND x.last_seen BETWEEN ? AND ?)
          ORDER BY e.updated DESC,e.event_id LIMIT ?""",(kind,now-7*86400,now,PER_KIND+1)).fetchall()
        coverage[kind]=dict(pool_examined=min(PER_KIND,len(rows)),pool_truncated=len(rows)>PER_KIND)
        for eid,rev,state,status,dirty in rows[:PER_KIND]:
            if not re.fullmatch(r"(?:forum:[1-9][0-9]{0,19}|official:[0-9]{6,20})",eid):continue
            label=state if state in v1.STATES else "unknown"
            strata[(kind,v1._closed(status),"dirty" if dirty else label)].append((eid,rev))
    items=[]
    for (kind,status,state),eid,rev in choose(strata,seed=seed,limit=limit,offset=offset):
        links=[]
        for provider,remote,url,date,srev in c.execute("""SELECT x.provider,x.remote_id,x.url,x.published_label,x.revision
          FROM editorial_members m JOIN external_entries x ON x.provider=m.provider AND x.remote_id=m.remote_id
          WHERE m.event_id=? AND EXISTS(SELECT 1 FROM external_refs r JOIN external_sources s ON s.id=r.source_id AND s.enabled=1 WHERE r.provider=x.provider AND r.remote_id=x.remote_id)
          ORDER BY x.provider,x.remote_id LIMIT 7""",(eid,)):
            if provider in ("forum_thread","forum_candidate","forum_result","official_help") and v1._scope(url,eid):
                links.append(dict(url=url,provider=provider,source_revision=srev,date=v1._date(date),date_kind="listing_label_not_event_date"))
        if not links:continue
        remote=eid.split(":")[1];obs=[];truncated=False
        if state!="dirty":
            if eid.startswith("forum:"):
                obs,truncated=v1._forum_observations(c,remote)
                if kind=="auction":
                    more,flag=v1._auction_observations(c,remote);obs+=more;truncated|=flag
            else:obs=v1._official(c,remote)
        items.append(dict(item_id="sample:"+hashlib.sha256((seed+":"+eid).encode()).hexdigest()[:24],kind=kind,case_revision=rev,
                        thread_state=status,source_gate=state,links=links[:6],observations=_diagnostics(c,obs,now),
                        truncated=truncated or len(links)>6,authority_verified=False,publication_ready=False))
    return dict(method="q2_bounded_read_only_sample_v2",as_of=now,window="source_index_seen_last_7_days_not_event_date",
                pool_by_kind=coverage,seed=seed,offset=offset,selected=len(items),requested=limit,
                coverage="forum_and_official_help_only; diagnostics are typed counts",items=items,publication_ready=False)
