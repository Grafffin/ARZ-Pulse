"""P38 typed auction policy v2, separately qualified on synthetic observations.

The existing forum collector does not provide complete lot/round/time/role
attestation. This module never upgrades a forum alias or bare $ to a verified
winner and is not installed into the production collector.
"""
from collections import defaultdict
import re
from cases.brief.dependencies import digest

FIELDS={"mode","scope","lot_id","round","revision","kind","observed_at","currency","source_ref","authority_ref","payload","digest"}
FIELDSETS={
 "opening":{"object_id","address","start","end","timezone_offset_min","minimum_step","price","rare","eligibility","previous_round_ref"},
 "bid":{"bid_id","amount"},"rejected":{"bid_id","reason"},"rescheduled":{"end","reason"},
 "result":{"amount","winner_game_ref"},"cancelled":{"reason"},
}
TIME_MAX=4102444800
def _int(v,lo=1,hi=10**18):return type(v) is int and lo<=v<=hi
def _text(v,n=120):return isinstance(v,str) and 0<len(v.strip())<=n and v==v.strip()
def _fixture(v):return isinstance(v,str) and re.fullmatch(r"fixture:[a-zA-Z0-9._:-]{1,110}",v) is not None
def _scope(v):return isinstance(v,str) and re.fullmatch(r"(pc|mobile):[a-zA-Z0-9._:-]{1,60}",v) is not None

def _validate(r,now):
    if not isinstance(r,dict) or set(r)!=FIELDS or r["mode"]!="synthetic" or r["digest"]!=digest({k:v for k,v in r.items() if k!="digest"}):raise ValueError("unbound_auction_observation")
    if not (_scope(r["scope"]) and _fixture(r["lot_id"]) and _fixture(r["source_ref"]) and (r["authority_ref"] is None or _fixture(r["authority_ref"])) and _int(r["round"],1,1000) and _int(r["revision"],1,1_000_000) and _int(r["observed_at"],1,now) and r["currency"] in ("SA$","VC$","AZ") and r["kind"] in FIELDSETS):return False
    p=r["payload"];k=r["kind"]
    if not isinstance(p,dict) or set(p)!=FIELDSETS[k]:return False
    if k=="opening":
        return _fixture(p["object_id"]) and _text(p["address"]) and _int(p["start"],1,TIME_MAX) and _int(p["end"],1,TIME_MAX) and p["start"]<p["end"] and _int(p["timezone_offset_min"],-720,840) and _int(p["minimum_step"]) and _int(p["price"]) and type(p["rare"]) is bool and _text(p["eligibility"]) and (p["previous_round_ref"] is None or _fixture(p["previous_round_ref"]))
    if k=="bid":return _fixture(p["bid_id"]) and _int(p["amount"])
    if k=="rejected":return _fixture(p["bid_id"]) and _text(p["reason"])
    if k=="rescheduled":return _int(p["end"],1,TIME_MAX) and _text(p["reason"])
    if k=="result":return _int(p["amount"]) and _fixture(p["winner_game_ref"])
    return _text(p["reason"])

def auction_policy(rows,*,now,reminder_window=3600,growth_window=300,growth_pct=20):
    if not isinstance(rows,list) or len(rows)>200 or not _int(now,1,TIME_MAX) or not _int(reminder_window,1,86400) or not _int(growth_window,1,3600) or not _int(growth_pct,1,1000):raise ValueError("bounded_auction_fixture")
    groups=defaultdict(list);invalid=0
    for r in rows:
        if not _validate(r,now):invalid+=1;continue
        groups[(r["scope"],r["lot_id"],r["round"])].append(r)
    cards=[];prior={}
    for (scope,lot,round_),items in sorted(groups.items()):
        byrev=defaultdict(list)
        for r in items:byrev[r["revision"]].append(r)
        conflict=any(any(r!=v[0] for r in v) for v in byrev.values())
        items=[byrev[k][0] for k in sorted(byrev)]
        if len({r["source_ref"] for r in items})!=len(items):conflict=True
        if any(a["observed_at"]>b["observed_at"] for a,b in zip(items,items[1:])):conflict=True
        old=prior.get((scope,lot))
        opening=items[0] if items[0]["kind"]=="opening" else None
        reasons=[]
        if not opening or sum(r["kind"]=="opening" for r in items)!=1:
            cards.append(dict(scope=scope,lot_id=lot,round=round_,state="conflict",reason="missing_or_multiple_opening",source_refs=[r["source_ref"] for r in items],rules=[],publication_ready=False));continue
        p=opening["payload"];end=p["end"];base=p["price"];step=p["minimum_step"];currency=opening["currency"]
        if opening["authority_ref"] is None:reasons.append("opening_authority_missing")
        if round_==1:
            if p["previous_round_ref"] is not None:conflict=True
        elif not old or round_!=old["round"]+1 or old["object_id"]!=p["object_id"] or old.get("terminal_ref")!=p["previous_round_ref"] or not p["previous_round_ref"] or old["currency"]!=currency or old["state"] not in ("result_observed","cancelled"):
            conflict=True;reasons.append("round_link_unproved")
        bids={};rejected=set();result=None;terminal=None;cancelled=False
        for r in items[1:]:
            k=r["kind"];x=r["payload"];t=r["observed_at"]
            if r["currency"]!=currency:conflict=True;continue
            if terminal is not None and k!="cancelled":
                conflict=True;reasons.append("post_terminal_observation");continue
            if k=="rescheduled":
                if r["authority_ref"] is None or t>=end or x["end"]<=max(t,p["start"]):conflict=True
                else:end=x["end"]
            elif k=="bid":
                highest=max([base-step]+[b["payload"]["amount"] for bid,b in bids.items() if bid not in rejected])
                if not p["start"]<=t<end or x["bid_id"] in bids or x["amount"]<highest+step:conflict=True
                else:bids[x["bid_id"]]=r
            elif k=="rejected":
                if x["bid_id"] not in bids or x["bid_id"] in rejected or r["authority_ref"] is None:conflict=True
                else:rejected.add(x["bid_id"])
            elif k=="result":
                if t<end or r["authority_ref"] is None:
                    reasons.append("result_authority_or_time_missing");conflict=True
                else:result=r;terminal=r
            elif k=="cancelled":
                if r["authority_ref"] is None:conflict=True
                else:cancelled=True;terminal=r
        active=sorted((r for k,r in bids.items() if k not in rejected),key=lambda r:r["revision"])
        highest=max((r["payload"]["amount"] for r in active),default=None)
        if result and (result["payload"]["amount"]<base or highest is not None and highest!=result["payload"]["amount"]):
            conflict=True;reasons.append("result_bid_disagreement")
        if conflict:state="conflict"
        elif opening["authority_ref"] is None:state="watch"
        elif cancelled:state="cancelled"
        elif result:state="result_observed"
        elif now<p["start"]:state="scheduled"
        elif now>=end:state="closed_waiting"
        else:state="open"
        now_open=state=="open"
        rule_ids=[]
        if state in ("scheduled","open") and p["rare"]:rule_ids.append("C01")
        reminder=digest([scope,lot,round_,items[-1]["revision"],end]) if now_open and 0<end-now<=reminder_window else None
        if reminder:rule_ids.append("C02")
        recent=[r for r in active if now-growth_window<=r["observed_at"]<=now]
        before=[r for r in active if r["observed_at"]<now-growth_window]
        first=before[-1]["payload"]["amount"] if before else base
        growth=None
        if now_open and len(recent)>=2 and highest is not None and highest*100>=first*(100+growth_pct):
            rule_ids.append("C03");growth=dict(window_seconds=growth_window,from_amount=first,to_amount=highest,source_refs=[r["source_ref"] for r in recent],start_delta=highest-base)
        if state=="result_observed":rule_ids.append("C04")
        if state=="cancelled" or old and not conflict:rule_ids.append("C05")
        card=dict(scope=scope,lot_id=lot,round=round_,object_id=p["object_id"],address=p["address"],state=state,currency=currency,
                  start=p["start"],end=end,timezone_offset_min=p["timezone_offset_min"],start_price=base,minimum_step=step,eligibility=p["eligibility"],
                  remaining_seconds=max(0,end-now) if state in ("scheduled","open") else None,reminder_key=reminder,growth=growth,
                  highest_valid_bid=highest if state not in ("conflict","watch") else None,rejected_bid_ids=sorted(rejected),
                  result_amount=result["payload"]["amount"] if state=="result_observed" else None,
                  winner_game_ref=result["payload"]["winner_game_ref"] if state=="result_observed" else None,
                  result_ratio=[result["payload"]["amount"],base] if state=="result_observed" else None,
                  terminal_ref=terminal["source_ref"] if terminal and state in ("result_observed","cancelled") else None,
                  related_prior_ref=p["previous_round_ref"] if old and not conflict else None,historical_round=False,
                  source_refs=[r["source_ref"] for r in items],reasons=sorted(set(reasons)),rules=rule_ids,fixture_only=True,ownership_verified=False,publication_ready=False)
        if old and not conflict and round_>1:
            old["historical_round"]=True;old["reminder_key"]=None;old["rules"]=[k for k in old["rules"] if k not in ("C01","C02","C03","C04")]
        cards.append(card)
        if not conflict:prior[(scope,lot)]=card
    return dict(cards=cards,invalid_rows=invalid,fixture_only=True,publication_ready=False)
