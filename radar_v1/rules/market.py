"""D01/D04 comparable listing snapshots; synthetic inputs only."""
from collections import defaultdict
from statistics import median
from cases.brief.dependencies import digest
DAY=86400
DIM=("scope","currency","side","item_id","variant")
FIELDS=set(DIM)|{"snapshot_id","observed_at","complete","offers","mode","digest"}
def market_trend(rows,*,now,key,minimum_abs=1,announcement=None):
    if not isinstance(rows,list) or len(rows)>200 or not isinstance(key,dict) or set(key)!=set(DIM) or type(now) is not int or type(minimum_abs) is not int or minimum_abs<1:raise ValueError("bounded_market_fixture")
    day=now//DAY*DAY; snapshots={}
    for s in rows:
        if not isinstance(s,dict) or set(s)!=FIELDS or s["mode"]!="synthetic" or s["digest"]!=digest({k:v for k,v in s.items() if k!="digest"}):raise ValueError("unbound_snapshot")
        if any(s[d]!=key[d] for d in DIM):continue
        if key["currency"] not in ("SA$","VC$","AZ") or key["side"] not in ("buy","sell"):raise ValueError("incompatible_market")
        if not isinstance(s["snapshot_id"],str) or not s["snapshot_id"] or type(s["observed_at"]) is not int or not day-7*DAY<=s["observed_at"]<=now or type(s["complete"]) is not bool:continue
        if not isinstance(s["offers"],list) or len(s["offers"])>200:raise ValueError("snapshot_bound")
        if s["snapshot_id"] in snapshots and snapshots[s["snapshot_id"]]!=s:return dict(state="conflict",reason="snapshot_revision_conflict",publication_ready=False)
        snapshots[s["snapshot_id"]]=s
    def offers(s):
        out={}
        for r in s["offers"]:
            if not isinstance(r,dict) or set(r)!={"offer_id","price"} or not isinstance(r["offer_id"],str) or not r["offer_id"] or type(r["price"]) is not int or r["price"]<=0:return None
            if r["offer_id"] in out and out[r["offer_id"]]!=r["price"]:return None
            out[r["offer_id"]]=r["price"]
        return out
    baseline=defaultdict(dict);seen={};active=[]
    for s in sorted(snapshots.values(),key=lambda x:(x["observed_at"],x["snapshot_id"])):
        if not s["complete"]:continue
        o=offers(s)
        if o is None:continue
        if s["observed_at"]<day:
            # One offer observation in baseline; changed offer price is not an
            # independent sale. No unchanged relisting inflation.
            d=s["observed_at"]//DAY*DAY
            for k,v in o.items():
                if k not in seen:baseline[d][k]=v;seen[k]=v
        else:active.append((s,o))
    base_n=sum(len(x) for x in baseline.values())
    base_days=[median(x.values()) for x in baseline.values() if x]
    if base_n<10 or len(base_days)!=7:return dict(state="watch",reason="insufficient_baseline",baseline_n=base_n,publication_ready=False)
    if len(active)<2:return dict(state="watch",reason="two_complete_snapshots_required",publication_ready=False)
    latest_today=max((s for s in snapshots.values() if s["observed_at"]>=day),key=lambda x:x["observed_at"],default=None)
    if latest_today and not latest_today["complete"]:return dict(state="watch",reason="latest_snapshot_incomplete",publication_ready=False)
    (s1,o1),(s2,o2)=active[-2:]
    if s1["observed_at"]>=s2["observed_at"] or len(o1)<3 or len(o2)<3 or len(set(o1)|set(o2))<5:return dict(state="watch",reason="insufficient_independent_offers",publication_ready=False)
    base=median(base_days);mad=median(abs(x-base) for x in base_days);medians=[median(o1.values()),median(o2.values())]
    deltas=[x-base for x in medians]
    significant=all(abs(d)>=max(minimum_abs,.2*base,3*mad) for d in deltas) and deltas[0]*deltas[1]>0
    out=dict(state="trend_candidate" if significant else "watch",reason="repeated_comparable_change" if significant else "not_significant",baseline=base,baseline_n=base_n,mad=mad,current=medians[-1],prior_current=medians[0],change_pct=(medians[-1]-base)*100/base,absolute_change=medians[-1]-base,current_unique_offers=len(set(o1)|set(o2)),key=key,publication_ready=False)
    if isinstance(announcement,dict) and announcement.get("mode")=="synthetic" and announcement.get("digest")==digest({k:v for k,v in announcement.items() if k!="digest"}) and all(announcement.get(k)==key[k] for k in ("scope","item_id","variant")) and type(announcement.get("date")) is int and day<=announcement["date"]<=now and announcement.get("kind")=="reissue_announced":
        out["coincident_announcement"]=dict(date=announcement["date"],source_ref=announcement.get("source_ref"),causation_verified=False,control_item_required=True)
    return out


def compare_reissue(rows,control_rows,*,now,key,control_key,announcement):
    if any(key[k]!=control_key[k] for k in ("scope","currency","side")) or (key["item_id"],key["variant"])==(control_key["item_id"],control_key["variant"]):
        raise ValueError("distinct_comparable_control_required")
    main=market_trend(rows,now=now,key=key,announcement=announcement)
    control=market_trend(control_rows,now=now,key=control_key)
    return dict(main=main,control=control,comparison_available="change_pct" in main and "change_pct" in control and "coincident_announcement" in main,
                causation_verified=False,publication_ready=False)
