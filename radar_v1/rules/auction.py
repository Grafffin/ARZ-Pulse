"""C01–C05: separate round ledger and bid state (synthetic only)."""
from collections import defaultdict
from cases.brief.dependencies import digest
FIELDS={"lot_id","scope","round","revision","kind","currency","amount","bid_id","start","end","step","winner_game_ref","source_ref","mode","digest"}
def auction_rounds(rows,*,now):
    if not isinstance(rows,list) or len(rows)>200 or type(now) is not int:raise ValueError("bounded_auction_fixture")
    groups=defaultdict(list)
    for r in rows:
        if not isinstance(r,dict) or set(r)!=FIELDS or r["mode"]!="synthetic" or r["digest"]!=digest({k:v for k,v in r.items() if k!="digest"}):raise ValueError("unbound_auction")
        if not all(isinstance(r[k],str) and 0<len(r[k])<=100 for k in ("lot_id","scope","source_ref")) or r["currency"] not in ("SA$","VC$","AZ") or any(type(r[k]) is not int or r[k]<1 for k in ("round","revision")):continue
        if r["kind"] not in ("opening","bid","rejected","result","cancelled","rescheduled"):continue
        groups[(r["lot_id"],r["scope"],r["round"])].append(r)
    out=[]
    for (lot,scope,round_),items in sorted(groups.items()):
        byrev=defaultdict(list)
        for r in items:byrev[r["revision"]].append(r)
        if any(any(r!=v[0] for r in v) for v in byrev.values()):
            out.append(dict(lot_id=lot,scope=scope,round=round_,state="conflict",publication_ready=False));continue
        items=[byrev[k][0] for k in sorted(byrev)]
        opening=next((x for x in items if x["kind"]=="opening"),None)
        if not opening or any(type(opening[k]) is not int or opening[k]<=0 for k in ("amount","start","end","step")) or opening["end"]<=opening["start"]:continue
        base=opening["amount"];end=opening["end"];step=opening["step"];bids={};rejected=set();result=None;cancelled=False;conflict=False
        for r in items:
            if r["currency"]!=opening["currency"]:conflict=True;continue
            if r["kind"]=="rescheduled":
                if type(r["end"]) is int and r["end"]>opening["start"]:end=r["end"]
                else:conflict=True
            elif r["kind"]=="bid":
                highest=max([base-step]+[b["amount"] for k,b in bids.items() if k not in rejected])
                if not isinstance(r["bid_id"],str) or not r["bid_id"] or type(r["amount"]) is not int or r["amount"]<highest+step or r["bid_id"] in bids:conflict=True
                else:bids[r["bid_id"]]=r
            elif r["kind"]=="rejected":
                if r["bid_id"] not in bids:conflict=True
                else:rejected.add(r["bid_id"])
            elif r["kind"]=="result":
                if result and (result["amount"],result["winner_game_ref"])!=(r["amount"],r["winner_game_ref"]):conflict=True
                result=r
            elif r["kind"]=="cancelled":cancelled=True
        active=max([base]+[r["amount"] for k,r in bids.items() if k not in rejected])
        if result and (type(result["amount"]) is not int or result["amount"]<base or not isinstance(result["winner_game_ref"],str) or not result["winner_game_ref"] or bids and result["amount"]!=active):conflict=True
        state="cancelled" if cancelled else "conflict" if conflict else "result_observed" if result else "closed_waiting" if now>=end else "open"
        out.append(dict(lot_id=lot,scope=scope,round=round_,currency=opening["currency"],state=state,start_price=base,end=end,minimum_step=step,
             latest_valid_bid=active if bids else None,rejected_bids=[dict(amount=bids[k]["amount"],bid_id=k) for k in sorted(rejected)],result_amount=result["amount"] if state=="result_observed" else None,
             winner_game_ref=result["winner_game_ref"] if state=="result_observed" else None,
             multiplier=result["amount"]/base if state=="result_observed" else None,
             growth_pct=(result["amount"]-base)*100/base if state=="result_observed" else None,
             reminder_key=digest([lot,scope,round_,items[-1]["revision"],end]) if state=="open" and 0<end-now<=3600 else None,
             source_refs=[r["source_ref"] for r in items],source_tokens={r["source_ref"]:r["digest"] for r in items},field_refs={"opening":opening["source_ref"],"result":None if state!="result_observed" else result["source_ref"],"rejected":[r["source_ref"] for r in items if r["kind"]=="rejected"]},ownership_verified=False,publication_ready=False))
    latest={}
    for r in out:latest[(r["lot_id"],r["scope"])]=max(latest.get((r["lot_id"],r["scope"]),0),r["round"])
    for r in out:
        r["historical_round"]=r["round"]!=latest[(r["lot_id"],r["scope"])]
        if r["historical_round"]:r["reminder_key"]=None
    return out
