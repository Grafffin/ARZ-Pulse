"""Q2 actual sample diagnostics; counts are coverage, not accuracy."""
from __future__ import annotations
import argparse
import datetime as dt
import json
from collections import Counter
from pathlib import Path

def _date_bucket(raw,kind,now):
    if not isinstance(raw,str):return "unknown"
    try:d=dt.datetime.fromisoformat(raw.replace("Z","+00:00"))
    except ValueError:return "unknown"
    if kind=="explicit_effective_date_not_publication":
        return "effective_recent" if 0<=(dt.datetime.fromtimestamp(now,dt.timezone.utc).date()-d.date()).days<=7 else "effective_other"
    if kind!="source_post_date" or d.tzinfo is None:return "unknown"
    t=d.timestamp()
    return "future" if t>now else "recent" if t>=now-7*86400 else "historical"

def audit(pages):
    if not isinstance(pages,list) or not 1<=len(pages)<=5:raise ValueError("page_count")
    items={};dupes=0;changed=0;per_page=[]
    for p in sorted(pages,key=lambda x:x.get("as_of",0)):
        if not isinstance(p,dict) or p.get("method") not in ("q2_bounded_read_only_sample_v1","q2_bounded_read_only_sample_v2") or type(p.get("as_of")) is not int or p.get("publication_ready") is not False or not isinstance(p.get("items"),list) or len(p["items"])>60:
            raise ValueError("sample_shape")
        per_page.append(dict(offset=p.get("offset",0),count=len(p["items"]),pool_examined=p.get("pool_examined"),pool_truncated=p.get("pool_truncated"),pool_by_kind=p.get("pool_by_kind")))
        for x in p["items"]:
            if not isinstance(x,dict) or not isinstance(x.get("item_id"),str) or x.get("kind") not in ("complaint","auction","official_update") or not isinstance(x.get("observations"),list) or len(x["observations"])>8:
                raise ValueError("item_shape")
            if x["item_id"] in items:
                dupes+=1;changed+=items[x["item_id"]][0]["case_revision"]!=x["case_revision"]
            items[x["item_id"]]=(x,p["as_of"])
    kinds=Counter();states=Counter();gates=Counter();coverage=default_counts={};observation_buckets=Counter();fact_kinds=Counter();reasons=Counter()
    for x,now in items.values():
        k=x["kind"];kinds[k]+=1;states[x["thread_state"]]+=1;gates[x["source_gate"]]+=1
        counts=coverage.setdefault(k,Counter());counts["items"]+=1
        obs=x["observations"];recent=[];recent_facts=[];history_facts=[]
        for o in obs:
            bucket=_date_bucket(o.get("date"),o.get("date_kind"),now)
            facts=o.get("facts")
            if not isinstance(facts,list):raise ValueError("facts_shape")
            observation_buckets[(o.get("role","unknown"),bucket,bool(facts))]+=1
            for f in facts:fact_kinds[f.get("kind","unknown")]+=1
            if bucket in ("recent","effective_recent"):
                recent.append(o)
                if facts:recent_facts.append(o)
            elif facts:history_facts.append(o)
        if obs:counts["with_observation"]+=1
        if any(o["facts"] for o in obs):counts["with_typed_fact"]+=1
        if recent:counts["recent_observation"]+=1
        if recent_facts:counts["recent_typed_fact"]+=1
        if history_facts:counts["nonrecent_typed_fact"]+=1
        if x["source_gate"]=="dirty":reason="dirty"
        elif x["source_gate"]=="conflict":reason="conflict"
        elif not obs:reason="no_observation"
        elif not recent:reason="no_recent_source_date"
        elif not recent_facts:reason="recent_observation_without_typed_fact"
        elif k=="complaint":
            decision=any(o["role"]=="reply_statement" and any(f["kind"] in ("outcome_phrase_mentioned","administrative_statement_mentioned") for f in o["facts"]) for o in recent_facts)
            original=any(o["role"]=="original_statement" and o["facts"] for o in recent_facts)
            if x["thread_state"]!="closed":reason="complaint_not_closed"
            elif not decision:reason="recent_mention_not_decision"
            elif not original:reason="original_context_missing"
            else:reason="research_candidate_unverified_authority"
        elif k=="auction":
            result=any(o["role"]=="auction_result_statement" and any(f["kind"]=="auction_stake_mentioned" for f in o["facts"]) for o in recent_facts)
            terms=any(o["role"]=="original_statement" and any(f["kind"] in ("auction_start_bid_mentioned","auction_step_mentioned") for f in o["facts"]) for o in recent_facts)
            if result:reason="research_candidate_unverified_authority"
            elif terms and x["thread_state"]=="open":reason="research_candidate_opening_terms"
            else:reason="auction_result_or_terms_missing"
        else:reason="research_candidate_official_listing_only"
        reasons[reason]+=1;counts[reason]+=1
    return dict(method="q2_corpus_coverage_v1",pages=per_page,unique_items=len(items),duplicate_rows=dupes,revision_changes=changed,
                kinds=dict(kinds),thread_states=dict(states),source_gate=dict(gates),coverage_by_kind={k:dict(v) for k,v in sorted(coverage.items())},
                observation_buckets=[dict(role=k[0],date_bucket=k[1],has_fact=k[2],count=v) for k,v in sorted(observation_buckets.items())],
                fact_kinds=dict(fact_kinds),research_blockers=dict(reasons),independent_labels=0,quality_scored=False,
                production_ready=False,publication_ready=False)

def main():
    p=argparse.ArgumentParser();p.add_argument("pages",nargs="+",type=Path);a=p.parse_args()
    print(json.dumps(audit([json.loads(x.read_text(encoding="utf8")) for x in a.pages]),ensure_ascii=False,indent=2))
if __name__=="__main__":main()
