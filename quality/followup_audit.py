"""Offline case-bound follow-up plan from approved Q2 sample pages.

Priorities describe evidence acquisition, not a finding of guilt or hype.
No API calls, identity search, external queries, model or publication.
"""
from __future__ import annotations
import argparse
from collections import Counter,defaultdict,deque
import json
from pathlib import Path
from .corpus_audit import _date_bucket
from .sample_plan import FORUM,HELP

def _pointers(item):
    refs=[];roots=set()
    for r in item["links"]+item["observations"]:
        url=r.get("url")
        if not isinstance(url,str):return []
        m=FORUM.fullmatch(url) or HELP.fullmatch(url)
        if not m:return []
        roots.add(("forum" if FORUM.fullmatch(url) else "help",m[1]))
        refs.append(url)
    return sorted(set(refs)) if len(roots)==1 else []

def classify(item,now):
    refs=_pointers(item)
    kind=item["kind"];state=item["thread_state"];gate=item["source_gate"]
    if not refs:return ("review_inconsistent_scope","manual",100,[])
    obs=item["observations"]
    fresh=[o for o in obs if _date_bucket(o.get("date"),o.get("date_kind"),now) in ("recent","effective_recent")]
    fresh_facts=[f for o in fresh for f in o.get("facts",[])]
    if gate in ("dirty","conflict"):
        return ("review_conflicting_or_dirty_revision","manual",100,refs)
    if kind=="complaint":
        if state=="closed":
            reply=[o for o in fresh if o.get("role")=="reply_statement"]
            decisions=any(f["kind"] in ("administrative_statement_mentioned","outcome_phrase_mentioned","reply_decision_mentioned") for o in reply for f in o.get("facts",[]))
            if decisions:return ("verify_reply_authority_and_original_context","manual",98,refs)
            if reply:
                if fresh_facts:return ("clarify_fresh_mention_not_decision","manual",94,refs)
                return ("inspect_observed_reply_extraction","await_existing_reobservation",92,[o["url"] for o in reply])
            return ("verify_current_closed_thread_reply","existing_collector",90,refs)
        if state=="open":
            return ("watch_open_complaint","watch",20,refs)
        return ("verify_known_thread_state","existing_collector",40,refs)
    if kind=="auction":
        recent_result=[o for o in fresh if o.get("role")=="auction_result_statement"]
        past_result=[o for o in obs if o.get("role")=="auction_result_statement" and _date_bucket(o.get("date"),o.get("date_kind"),now)=="historical"]
        if recent_result:
            if any(o.get("facts") for o in recent_result):return ("verify_result_role_amount_and_currency","manual",96,refs)
            return ("inspect_recent_auction_result","await_existing_reobservation",88,[o["url"] for o in recent_result])
        if past_result and not fresh:
            return ("archive_historical_result_no_recent_event","archive",10,refs)
        if state=="closed":return ("verify_exact_auction_result","existing_collector",86,refs)
        if state=="open":return ("read_original_auction_terms","existing_collector",70,refs)
        return ("verify_known_auction_state","existing_collector",42,refs)
    if kind=="official_update":
        if fresh_facts:return ("verify_official_effective_date_and_article","manual",84,refs)
        return ("check_known_official_reference","existing_collector",60,refs)
    raise ValueError("unsupported_kind")

def plan_pages(pages,*,budget=20):
    if type(budget) is not int or not 1<=budget<=60 or not 1<=len(pages)<=5:raise ValueError("invalid_budget_or_pages")
    current={};duplicates=0
    for page in sorted(pages,key=lambda p:p["as_of"]):
        if page.get("method") not in ("q2_bounded_read_only_sample_v1","q2_bounded_read_only_sample_v2") or page.get("publication_ready") is not False or len(page["items"])>60:
            raise ValueError("invalid_sample")
        for x in page["items"]:
            ident=x["item_id"];duplicates+=ident in current;current[ident]=(x,page["as_of"])
    tasks=[];buckets=defaultdict(list)
    for ident,(x,now) in sorted(current.items()):
        action,route,priority,pointers=classify(x,now)
        task=dict(item_id=ident,case_revision=x["case_revision"],kind=x["kind"],action=action,route=route,priority=priority,
                  exact_refs=pointers[:12],executable=False,publication_ready=False)
        tasks.append(task)
        if route in ("existing_collector","await_existing_reobservation"):
            bucket="closed_complaint" if x["kind"]=="complaint" and x["thread_state"]=="closed" else "auction" if x["kind"]=="auction" else "other"
            buckets[bucket].append(task)
    queues={k:deque(sorted(v,key=lambda t:(-t["priority"],t["item_id"]))) for k,v in buckets.items()}
    wheel=("closed_complaint","auction","closed_complaint","closed_complaint","auction","other","closed_complaint","other","closed_complaint","auction")
    selected=[];step=0
    while len(selected)<budget and any(queues.values()):
        lane=wheel[step%len(wheel)];step+=1
        alternatives=[lane]+[x for x in ("closed_complaint","auction","other") if x!=lane]
        actual=next((x for x in alternatives if queues.get(x)),None)
        if actual is not None:selected.append(queues[actual].popleft())
    return dict(method="q2_followup_plan_v1",unique_items=len(tasks),duplicate_rows=duplicates,
                actions=dict(Counter(t["action"] for t in tasks)),routes=dict(Counter(t["route"] for t in tasks)),
                planned_budget=budget,selected_count=len(selected),selected_actions=dict(Counter(x["action"] for x in selected)),
                selected=selected,manual_review=sorted([x for x in tasks if x["route"]=="manual"],key=lambda t:(-t["priority"],t["item_id"]))[:5],
                actual_requests=0,publication_ready=False)

def main():
    p=argparse.ArgumentParser();p.add_argument("pages",nargs="+",type=Path);p.add_argument("--budget",type=int,default=20);p.add_argument("--private-plan",action="store_true")
    a=p.parse_args();r=plan_pages([json.loads(x.read_text(encoding="utf8")) for x in a.pages],budget=a.budget)
    if not a.private_plan:r.pop("selected");r.pop("manual_review")
    print(json.dumps(r,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
