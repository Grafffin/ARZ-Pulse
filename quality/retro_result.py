"""Validate the bounded real replay's aggregate-only output; no raw/IDs."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from collections import Counter

OUTCOMES = frozenset(("paired","schema","identity","state_changed_or_unknown",
    "date_changed_or_unknown","representation_missing","stale_revision",
    "oversize","rate_limit","auth","http_other","network_or_schema"))
METHODS = {"forum_retro_v1": OUTCOMES, "forum_retro_v2": OUTCOMES | {"content_changed_or_unknown"}}
STOP = frozenset(("time_limit","provider_cooldown"))
TERMINAL_OUTCOMES = frozenset(("auth", "rate_limit", "network_or_schema"))
METRICS = frozenset(("v7_any","v8_any","v8_only","v7_only","v7_count","v8_count",
    "v7_conflict","v8_conflict","v8_correction","v7_disagreement","v8_disagreement"))
TOP = frozenset(("method","eligible_in_bounded_pool","pool_limit","selected",
    "requests","totals","authority_verified","publication_ready"))

def _counter(v):
    if type(v) is not int or v<0:raise ValueError("invalid_counter")
    return v

def summarize(doc):
    if not isinstance(doc,dict) or set(doc)!=TOP or not isinstance(doc.get("method"),str) or doc["method"] not in METHODS:
        raise ValueError("invalid_result_contract")
    if doc["authority_verified"] is not False or doc["publication_ready"] is not False:
        raise ValueError("unsafe_result")
    pool,eligible,selected,requests=map(_counter,(doc["pool_limit"],doc["eligible_in_bounded_pool"],doc["selected"],doc["requests"]))
    if pool!=512 or not 0<=requests<=selected<=40 or selected!=min(40,eligible) or eligible>pool:
        raise ValueError("inconsistent_sample")
    outcomes=METHODS[doc["method"]]
    skips={"stale_before_request"} if doc["method"]=="forum_retro_v2" else set()
    totals=doc["totals"]
    if not isinstance(totals,dict) or set(totals)-(outcomes|skips|STOP|METRICS):
        raise ValueError("unknown_result_field")
    t=Counter({k:_counter(v) for k,v in totals.items()})
    if sum(t[k] for k in outcomes)!=requests:
        raise ValueError("inconsistent_requests")
    processed=requests+t['stale_before_request']
    if processed>selected:raise ValueError("inconsistent_skips")
    skipped_request_stops = sum(t[k] for k in STOP)
    terminal_requests = sum(t[k] for k in TERMINAL_OUTCOMES)
    if skipped_request_stops + terminal_requests > 1 or (skipped_request_stops and processed == selected):
        raise ValueError("inconsistent_stop_reason")
    if processed < selected and not (skipped_request_stops or terminal_requests):
        raise ValueError("missing_stop_reason")
    n=t["paired"]
    if any(t[k]>n for k in METRICS-{"v7_count","v8_count"}):
        raise ValueError("inconsistent_paired_count")
    for version in ("v7", "v8"):
        positive = t[f"{version}_any"]
        conflicts = t[f"{version}_conflict"]
        count = t[f"{version}_count"]
        # An agreeing pair can contribute up to 48 candidates, with at least two for a conflict.
        if max(t[f"{version}_only"], conflicts) > positive or not positive + conflicts <= count <= 48 * positive:
            raise ValueError("inconsistent_extraction")
    both=t["v7_any"]-t["v7_only"]
    if both!=t["v8_any"]-t["v8_only"] or both+t["v7_only"]+t["v8_only"]>n:
        raise ValueError("inconsistent_pairing")
    neither=n-both-t["v7_only"]-t["v8_only"]
    # This is a selected retrospective cohort, not independent accuracy/recall.
    coverage=round(n/requests,4) if requests else None
    yield_v7=round(t["v7_any"]/n,4) if n else None
    yield_v8=round(t["v8_any"]/n,4) if n else None
    if n<20:next_step="insufficient_paired_cases"
    elif any(t[key] for key in ("v8_only","v7_only","v7_conflict","v8_conflict",
                                  "v8_correction","v7_disagreement","v8_disagreement")):
        next_step="review_discordant_and_correction_cases"
    else:next_step="no_differential_candidate_signal"
    return dict(method=doc["method"].replace("retro_", "retro_comparison_"),eligible_in_bounded_pool=eligible,selected=selected,
        requests=requests,paired=n,replay_coverage=coverage,selected_pair_fraction=round(n/selected,4) if selected else None,cohort_yield={"v7":yield_v7,"v8":yield_v8},
        paired_outcomes={"both":both,"v7_only":t["v7_only"],"v8_only":t["v8_only"],"neither":neither},
        excluded={k:t[k] for k in sorted((outcomes|skips|STOP)-{"paired"}) if t[k]},
        pre_request_skips=t["stale_before_request"], post_request_exclusions=requests-n,
        unprocessed_selected=selected-processed,
        checks={k:t[k] for k in sorted(METRICS&{"v7_conflict","v8_conflict","v8_correction","v7_disagreement","v8_disagreement"})},
        next_step=next_step,independent_labels=0,accuracy_measured=False,authority_verified=False,publication_ready=False)

def parse_log(content):
    if not isinstance(content,str) or len(content)>128*1024:raise ValueError("invalid_log")
    result=[]
    header=None
    for line in content.splitlines():
        if not line.lstrip().startswith("{"):continue
        try:obj=json.loads(line)
        except ValueError:
            # Do not mistake a previous complete result for a partially
            # written second run of a recognized retrospective.
            if any(method in line for method in METHODS):
                raise ValueError("malformed_retro_record")
            continue
        if not isinstance(obj,dict) or not isinstance(obj.get("method"),str) or obj["method"] not in METHODS:
            continue
        if "requests" in obj:
            result.append(obj)
        else:
            if header is not None or result:
                raise ValueError("multiple_or_unmatched_runs")
            header=obj
    if len(result)!=1:raise ValueError("final_result_missing_or_ambiguous")
    if header is not None:
        final=result[0]
        if header["method"]!=final["method"] or any(
                k in header and (type(header[k]) is not int or header[k]!=final.get(k))
                for k in ("eligible_in_bounded_pool","pool_limit","selected")):
            raise ValueError("header_result_mismatch")
        if "window_hours" in header and (type(header["window_hours"]) is not int or header["window_hours"]!=48):
            raise ValueError("header_window_mismatch")
    return summarize(result[0])

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("log",type=Path);a=p.parse_args()
    print(json.dumps(parse_log(a.log.read_text()),ensure_ascii=False,indent=2))
