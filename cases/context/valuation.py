"""P26 offline fictional comparable-transaction method.

Price data is synthetic-only; other provider formats are deliberately
unsupported. Values are game currency, independent of real persons' finances.
Never treats bids, listings, rents or auction results as completed transfers.
"""
from __future__ import annotations
from collections import defaultdict
import re
from decimal import Decimal
from .temporal import assets_at
from .index import binding
from cases.brief.dependencies import digest

CURRENCIES={"SA$","VC$","AZ"}
DIMENSIONS=("server_key","currency","asset_type","model","class","modification")
TARGET_FIELDS={"asset_type","asset_game_id","server_key","currency","model","class","modification","rare","quantity","ownership_refs","proof"}
TRADE_FIELDS=set(DIMENSIONS)|{"trade_id","origin_group","kind","price","occurred_at","source_token","mode","proof"}

def proof(record):return digest({k:v for k,v in record.items() if k!="proof"})

def _good_text(x):return isinstance(x,str) and 0<len(x)<=100
def _amount(x):return type(x) is int and 0<x<=10**18

def _quantile(values,p):
    ordered=sorted(Decimal(x) for x in values)
    x=Decimal(len(ordered)-1)*Decimal(p)
    i=int(x);j=min(i+1,len(ordered)-1)
    return ordered[i]+(ordered[j]-ordered[i])*(x-i)

def _decimal(x):return format(x.normalize(),"f")

def estimate(index,anchor,targets,trades,*,date,as_of):
    if not isinstance(targets,list) or len(targets)>80 or not isinstance(trades,list) or len(trades)>2000 or type(date) is not int or type(as_of) is not int or not 0<date<=as_of:
        raise ValueError("bounded_fixture_valuation")
    identity,_=binding(anchor)
    if not identity:return dict(state="identity_unresolved",objects=[],totals=[],publication_ready=False)
    ownership=assets_at(index,anchor,event_at=date,as_of=as_of)
    owned=[x for x in ownership["assets"] if x["at_event"]["state"]=="verified_at_date_fixture"]
    if ownership["state"]!="fixture_only":return dict(state="unknown",objects=[],totals=[],publication_ready=False)
    approved=defaultdict(list)
    for t in targets:
        if not isinstance(t,dict) or set(t)!=TARGET_FIELDS or t["proof"]!=proof(t):continue
        if not all(_good_text(t[k]) for k in DIMENSIONS+("asset_game_id",)) or t["currency"] not in CURRENCIES or t["server_key"]!=identity["key"][1] or type(t["rare"]) is not bool or not _amount(t["quantity"]) or t["quantity"]>1_000_000:continue
        approved[(t["asset_type"],t["asset_game_id"])].append(t)
    observed=defaultdict(list)
    for t in trades:
        if not isinstance(t,dict) or set(t)!=TRADE_FIELDS or t["mode"]!="synthetic" or t["proof"]!=proof(t):continue
        if not all(_good_text(t[k]) for k in DIMENSIONS+("trade_id","origin_group","source_token")) or t["currency"] not in CURRENCIES or not re.fullmatch(r"[0-9a-f]{64}",t["source_token"]) or not _amount(t["price"]) or type(t["occurred_at"]) is not int or not 0<t["occurred_at"]<=date:continue
        if t["kind"] not in ("completed_sale","listing"):continue
        observed[(t["server_key"],t["trade_id"])].append(t)
    # Duplicates may be replayed, not counted; conflicting representations
    # of one transaction are excluded, not averaged.
    unique=[rows[0] for rows in observed.values() if all(r==rows[0] for r in rows)]
    estimates=[];total=defaultdict(lambda:[Decimal(0),Decimal(0),0,0]);unknown_currency=0
    for o in owned:
        k=(o["asset_type"],o["asset_game_id"]);options=approved[k]
        row=dict(asset_type=k[0],asset_game_id=k[1],state="unknown",ownership_refs=o["at_event"]["refs"],range=None,completed_sample=0,listings=[],currency=None)
        if len(options)!=1 or options[0]["ownership_refs"]!=o["at_event"]["refs"]:
            unknown_currency+=1;estimates.append(row);continue
        t=options[0];row["currency"]=t["currency"];key=(t["server_key"],t["currency"]);total[key][3]+=1
        window=(30 if t["rare"] else 7)*86400
        matches=[p for p in unique if all(p[d]==t[d] for d in DIMENSIONS) and date-window<=p["occurred_at"]<=date]
        listings=sorted((p for p in matches if p["kind"]=="listing"),key=lambda x:(x["occurred_at"],x["trade_id"]))
        row["listings"]=[dict(price=p["price"],source_token=p["source_token"],occurred_at=p["occurred_at"]) for p in listings[-20:]]
        groups=defaultdict(list)
        for p in matches:
            if p["kind"]=="completed_sale":groups[p["origin_group"]].append(p)
        independent=[p[0] for p in groups.values() if len(p)==1]
        row["completed_sample"]=len(independent)
        row["sale_evidence"]=[dict(price=p["price"],source_token=p["source_token"],occurred_at=p["occurred_at"]) for p in sorted(independent,key=lambda p:(p["occurred_at"],p["trade_id"]))[:20]]
        if len(independent)>=5:
            values=[p["price"] for p in independent]
            lo,mid,hi=(_quantile(values,p)*t["quantity"] for p in ("0.25","0.5","0.75"))
            row.update(state="range_fixture",range=dict(low=_decimal(lo),median=_decimal(mid),high=_decimal(hi)),quantity=t["quantity"],window_days=window//86400)
            total[key][0]+=lo;total[key][1]+=hi;total[key][2]+=1
        else:row["state"]="insufficient_sample"
        estimates.append(row)
    totals=[dict(server_key=k[0],currency=k[1],low=_decimal(v[0]) if v[2] else None,high=_decimal(v[1]) if v[2] else None,estimated=v[2],known_in_currency=v[3]) for k,v in sorted(total.items())]
    return dict(state="fixture_only",date=date,objects=estimates,totals=totals,known_owned=len(owned),estimated=sum(x["estimated"] for x in totals),
                unknown_currency=unknown_currency,interpretation="ориентир стоимости известных игровых объектов, не баланс и не статистический портфельный интервал",publication_ready=False)
