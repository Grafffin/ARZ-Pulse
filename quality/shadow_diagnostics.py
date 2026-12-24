"""Read-out for the approved bounded live shadow; yield is not accuracy."""
from __future__ import annotations
import json
from pathlib import Path
import argparse

def summarize(doc,previous=None):
    if not isinstance(doc,dict) or doc.get("method")!="q2_diagnostics_v1" or type(doc.get("checked_at")) is not int or doc.get("publication_ready") is not False:raise ValueError("invalid_diagnostics")
    s=doc.get("forum_shadow_v7")
    if not isinstance(s,dict) or type(s.get("enabled")) is not bool or type(s.get("available")) is not bool:raise ValueError("invalid_shadow")
    if not s["available"]:
        return dict(method="shadow_extraction_yield_v1",checked_at=doc["checked_at"],enabled=s["enabled"],state="no_observations_yet",current_observations=0,accuracy_measured=False,publication_ready=False)
    n=s.get("current_observations");ret=s.get("retained_shadow_rows");limit=s.get("pilot_limit")
    if any(type(x) is not int or x<0 for x in (n,ret,limit)) or not 0<=n<=ret<=limit:raise ValueError("invalid_counts")
    totals=s.get("totals")
    if not isinstance(totals,dict):raise ValueError("invalid_totals")
    keys=("legacy_fact_count","shadow_fact_count","additional_fact_count","with_additional","recent_with_additional","conflict_observations","raw_only","visible_only")
    vals={}
    for k in keys:
        v=totals.get(k,0)
        if type(v) is not int or v<0:raise ValueError("invalid_metric")
        vals[k]=v
    if vals["recent_with_additional"]>vals["with_additional"] or vals["with_additional"]>n or vals["conflict_observations"]>n or vals["additional_fact_count"]>vals["shadow_fact_count"]:raise ValueError("inconsistent_metrics")
    growth=None;churn=None
    if previous:
        old=previous.get("forum_shadow_v7",{})
        old_n=old.get("current_observations");old_ret=old.get("retained_shadow_rows")
        if previous.get("method")=="q2_diagnostics_v1" and type(previous.get("checked_at")) is int and previous["checked_at"]<doc["checked_at"] and type(old_n) is int and type(old_ret) is int and ret>=old_ret:
            growth=ret-old_ret;churn=(n-old_n)
    return dict(method="shadow_extraction_yield_v1",checked_at=doc["checked_at"],enabled=s["enabled"],
                state="pilot_cap_reached" if ret==limit else "running" if s["enabled"] else "pilot_disabled_or_expired",
                current_observations=n,retained=ret,limit=limit,additional_share=round(vals["with_additional"]/n,4) if n else None,
                retained_growth_since_previous=growth,current_net_change_since_previous=churn,metrics=vals,
                accuracy_measured=False,authority_verified=False,publication_ready=False)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("latest",type=Path);p.add_argument("--previous",type=Path)
    a=p.parse_args();print(json.dumps(summarize(json.loads(a.latest.read_text()),json.loads(a.previous.read_text()) if a.previous else None),ensure_ascii=False,indent=2))
