"""D01/D04 comparable listing snapshots; synthetic inputs only."""
from collections import defaultdict
from fractions import Fraction
from statistics import median
from cases.brief.dependencies import digest
DAY=86400
DIM=("scope","currency","side","item_id","variant")
FIELDS=set(DIM)|{"snapshot_id","observed_at","complete","offers","mode","digest"}
MAX_MONEY=10**18

def _offers(s):
    out={}
    for r in s["offers"]:
        if not isinstance(r,dict) or set(r)!={"offer_id","price"} or not isinstance(r["offer_id"],str) or not r["offer_id"] or type(r["price"]) is not int or not 1<=r["price"]<=MAX_MONEY:return None
        if r["offer_id"] in out and out[r["offer_id"]]!=r["price"]:return None
        out[r["offer_id"]]=r["price"]
    return out

def _median(values):return median(Fraction(x) for x in values)
def _number(x):return x.numerator if x.denominator==1 else f"{x.numerator}/{x.denominator}"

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
    baseline=defaultdict(dict);seen={};active=[]
    for s in sorted(snapshots.values(),key=lambda x:(x["observed_at"],x["snapshot_id"])):
        if not s["complete"]:continue
        o=_offers(s)
        if o is None:continue
        if s["observed_at"]<day:
            # One offer observation in baseline; changed offer price is not an
            # independent sale. No unchanged relisting inflation.
            d=s["observed_at"]//DAY*DAY
            for k,v in o.items():
                if k not in seen:baseline[d][k]=v;seen[k]=v
        else:active.append((s,o))
    base_n=sum(len(x) for x in baseline.values())
    base_days=[_median(x.values()) for x in baseline.values() if x]
    if base_n<10 or len(base_days)!=7:return dict(state="watch",reason="insufficient_baseline",baseline_n=base_n,publication_ready=False)
    if len(active)<2:return dict(state="watch",reason="two_complete_snapshots_required",publication_ready=False)
    latest_today=max((s for s in snapshots.values() if s["observed_at"]>=day),key=lambda x:x["observed_at"],default=None)
    if latest_today and (not latest_today["complete"] or _offers(latest_today) is None):return dict(state="watch",reason="latest_snapshot_incomplete_or_invalid",publication_ready=False)
    if latest_today and len([s for s in snapshots.values() if s["observed_at"]==latest_today["observed_at"]])>1:return dict(state="watch",reason="ambiguous_latest_snapshot_time",publication_ready=False)
    (s1,o1),(s2,o2)=active[-2:]
    if s1["observed_at"]>=s2["observed_at"] or len(o1)<3 or len(o2)<3 or len(set(o1)|set(o2))<5:return dict(state="watch",reason="insufficient_independent_offers",publication_ready=False)
    base=_median(base_days);mad=_median(abs(x-base) for x in base_days);medians=[_median(o1.values()),_median(o2.values())]
    deltas=[x-base for x in medians]
    significant=all(abs(d)>=max(minimum_abs,base/5,3*mad) for d in deltas) and deltas[0]*deltas[1]>0
    out=dict(state="trend_candidate" if significant else "watch",reason="repeated_comparable_change" if significant else "not_significant",baseline=_number(base),baseline_n=base_n,mad=_number(mad),current=_number(medians[-1]),prior_current=_number(medians[0]),change_pct=round(float((medians[-1]-base)*100/base),6),absolute_change=_number(medians[-1]-base),change_ratio=[((medians[-1]-base)/base).numerator,((medians[-1]-base)/base).denominator],current_unique_offers=len(set(o1)|set(o2)),key=key,publication_ready=False)
    if isinstance(announcement,dict) and announcement.get("mode")=="synthetic" and announcement.get("digest")==digest({k:v for k,v in announcement.items() if k!="digest"}) and all(announcement.get(k)==key[k] for k in ("scope","item_id","variant")) and type(announcement.get("date")) is int and day<=announcement["date"]<=now and announcement.get("kind")=="reissue_announced" and isinstance(announcement.get("source_ref"),str) and announcement["source_ref"].startswith("fixture:"):
        out["coincident_announcement"]=dict(date=announcement["date"],source_ref=announcement.get("source_ref"),causation_verified=False,control_item_required=True)
    return out


def _before_after(rows,key,date,now):
    # Only complete, structurally valid, exact neighboring snapshots. Do not
    # skip a newer defective snapshot to find a convenient result.
    matching=[r for r in rows if isinstance(r,dict) and set(r)==FIELDS and r["mode"]=="synthetic" and r["digest"]==digest({k:v for k,v in r.items() if k!="digest"}) and all(r[k]==key[k] for k in DIM)
              and type(r["observed_at"]) is int and date-7*DAY<=r["observed_at"]<=now]
    before=[r for r in matching if r["observed_at"]<date]
    after=[r for r in matching if r["observed_at"]>=date]
    if not before or not after:return None
    bt=max(r["observed_at"] for r in before);at=min(r["observed_at"] for r in after)
    b=[r for r in before if r["observed_at"]==bt];a=[r for r in after if r["observed_at"]==at]
    if len({r["digest"] for r in b})!=1 or len({r["digest"] for r in a})!=1:return None
    b=b[0];a=a[0]
    if not b["complete"] or not a["complete"]:return None
    bo=_offers(b);ao=_offers(a)
    if bo is None or ao is None or min(len(bo),len(ao))<3 or len(set(bo)|set(ao))<5:return None
    return dict(before=dict(snapshot_id=b["snapshot_id"],at=bt,median=_number(_median(bo.values()))),after=dict(snapshot_id=a["snapshot_id"],at=at,median=_number(_median(ao.values()))))

def compare_reissue(rows,control_rows,*,now,key,control_key,announcement):
    if any(key[k]!=control_key[k] for k in ("scope","currency","side")) or (key["item_id"],key["variant"])==(control_key["item_id"],control_key["variant"]):
        raise ValueError("distinct_comparable_control_required")
    main=market_trend(rows,now=now,key=key,announcement=announcement)
    control=market_trend(control_rows,now=now,key=control_key)
    date=main.get("coincident_announcement",{}).get("date")
    mt=_before_after(rows,key,date,now) if date is not None else None
    ct=_before_after(control_rows,control_key,date,now) if date is not None else None
    return dict(main=main,control=control,main_timeline=mt,control_timeline=ct,
                comparison_available=mt is not None and ct is not None and "change_pct" in main and "change_pct" in control,
                causation_verified=False,publication_ready=False)
