"""Split bounded Q2 export into reviewer input and empty labels.

The sample is owner-provided, not independently certified. Reviewers receive
source pointers and dates, not system ranking/gate or extracted claim summaries.
No identity data, raw bodies or model calls.
"""
import argparse
import json
import re
from pathlib import Path
from .sample_plan import FORUM,HELP,_date

def prepare(sample):
    if not isinstance(sample,dict) or sample.get("method") not in ("q2_bounded_read_only_sample_v1","q2_bounded_read_only_sample_v2") or not isinstance(sample.get("items"),list) or len(sample["items"])>60:
        raise ValueError("invalid_sample")
    review=[];labels=[];ids=set()
    for x in sample["items"]:
        if not isinstance(x,dict):raise ValueError("invalid_item")
        ident=x.get("item_id");kind=x.get("kind")
        if not isinstance(ident,str) or not re.fullmatch(r"sample:[0-9a-f]{24}",ident) or ident in ids or kind not in ("complaint","auction","official_update"):
            raise ValueError("invalid_item_identity")
        ids.add(ident)
        records={}
        for route in ("links","observations"):
            rs=x.get(route)
            if not isinstance(rs,list) or len(rs)>10:raise ValueError("invalid_pointer_list")
            for entry in rs:
                if not isinstance(entry,dict):raise ValueError("invalid_pointer")
                url=entry.get("url")
                if not isinstance(url,str) or not (FORUM.fullmatch(url) or HELP.fullmatch(url)):
                    raise ValueError("nonpublic_pointer")
                if kind=="official_update" and not HELP.fullmatch(url) or kind!="official_update" and not FORUM.fullmatch(url):
                    raise ValueError("kind_pointer_mismatch")
                # Do not show extracted labels or claim values: reviewer reads original.
                date=_date(entry.get("date"))
                date_kind=entry.get("date_kind")
                if date_kind not in ("source_post_date","listing_label_not_event_date","explicit_effective_date_not_publication"):
                    date=None;date_kind="unknown"
                records[(url,date or "",date_kind)]=dict(url=url,date=date,date_kind=date_kind)
        roots={(FORUM.fullmatch(u)[1] if FORUM.fullmatch(u) else HELP.fullmatch(u)[1]) for u,_,_ in records}
        if len(roots)!=1:raise ValueError("case_scope_mismatch")
        review.append(dict(item_id=ident,category=kind,sources=[records[k] for k in sorted(records)]))
        labels.append(dict(item_id=ident,true_event=None,newsworthy=None,usable=None))
    return dict(method="q2_blind_review_v1",sample_size=len(review),review=sorted(review,key=lambda x:x["item_id"]),
                labels=sorted(labels,key=lambda x:x["item_id"]),instructions=[
                    "Review exact public source independently; no real-person identification.",
                    "Assign same true_event only on evidence of same game event, distinct IDs otherwise.",
                    "Use null if source inaccessible or evidence insufficient. Do not infer verdict from closed status.",
                    "Assess newsworthiness and draft usability independently of current rankings.",
                    "Do not read model predictions or sample source_gate until labels are locked."
                ],publication_ready=False)

def main():
    p=argparse.ArgumentParser();p.add_argument("sample",type=Path);a=p.parse_args()
    if a.sample.stat().st_size>2*1024*1024:raise ValueError("sample_too_large")
    print(json.dumps(prepare(json.loads(a.sample.read_text(encoding="utf-8"))),ensure_ascii=False,indent=2))

if __name__=="__main__":main()
