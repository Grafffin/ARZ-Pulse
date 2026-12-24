"""P38 typed synthetic market observations. Listings are not completed sales."""
import re
from fractions import Fraction
from statistics import median
from cases.brief.dependencies import digest
MAX=4102444800
FIELDS={"mode","rule","scope","object_ref","revision","source_refs","authority_ref","payload","digest"}
def fixture(v):return isinstance(v,str) and re.fullmatch(r"fixture:[A-Za-z0-9._:-]{1,110}",v) is not None
def scope(v):return isinstance(v,str) and re.fullmatch(r"(pc|mobile):[A-Za-z0-9._:-]{1,60}",v) is not None
def integer(v,lo=1,hi=MAX):return type(v) is int and lo<=v<=hi
def exact(v,keys):return isinstance(v,dict) and set(v)==set(keys)
def rational(v):return [v.numerator,v.denominator]
def med(values):return median(Fraction(x) for x in values)
def evaluate(row,*,now,current_refs):
 out=dict(rule=None,state="watch",fixture_only=True,publication_ready=False)
 if not exact(row,FIELDS) or row["mode"]!="synthetic" or row["digest"]!=digest({k:v for k,v in row.items() if k!="digest"}):return dict(out,state="blocked",reason="unbound_observation")
 if not scope(row["scope"]) or not fixture(row["object_ref"]) or not integer(row["revision"],1,10**6) or not integer(now) or not isinstance(row["source_refs"],list) or not 1<=len(row["source_refs"])<=500 or not all(fixture(x) for x in row["source_refs"]) or not isinstance(current_refs,set) or not set(row["source_refs"])<=current_refs:return dict(out,state="blocked",reason="missing_current_source")
 k=row["rule"];p=row["payload"];refs=set(row["source_refs"]);auth=row["authority_ref"]
 def bound(r):return isinstance(r,str) and r in refs
 def result(**kw):return dict(out,rule=k,state="research",**kw)
 def authority():return fixture(auth) and auth in current_refs
 def currency(v):return v in ("SA$","VC$","AZ","TOKEN")
 def money(v,lo=1):return integer(v,lo,10**18)
 def snap(x):
  if not (exact(x,("scope","item","variant","conditions","currency","side","at","complete","ref","offers")) and scope(x["scope"]) and x["item"]==row["object_ref"] and fixture(x["variant"]) and fixture(x["conditions"]) and currency(x["currency"]) and x["side"] in ("buy","sell") and integer(x["at"],1,now) and x["complete"] is True and bound(x["ref"]) and isinstance(x["offers"],list) and len(x["offers"])<=1000):return False
  return all(exact(o,("id","seller","price","quantity")) and fixture(o["id"]) and fixture(o["seller"]) and money(o["price"]) and integer(o["quantity"],1,10**9) for o in x["offers"]) and len({o["id"] for o in x["offers"]})==len(x["offers"])
 def same(a,b,exclude=()):return all(a[q]==b[q] for q in ("scope","item","variant","conditions","currency","side") if q not in exclude)
 def nums(s):return [o["price"] for o in s["offers"]]
 def nmarket(s):return len({o["seller"] for o in s["offers"]})
 def enough(s):return snap(s) and len(s["offers"])>=3 and nmarket(s)>=3
 def distinct(rows):return len({s["ref"] for s in rows})==len(rows)
 if k=="D02" and exact(p,("history","latest")) and isinstance(p["history"],list) and 3<=len(p["history"])<=30:
  a=p["history"];b=p["latest"]
  if not snap(b) or b["scope"]!=row["scope"] or b["side"]!="sell" or not all(snap(x) and same(x,b) and x["at"]<b["at"] and nmarket(x)>=3 for x in a) or not distinct(a+[b]) or len({x["at"] for x in a})!=len(a):return out
  base=med([nmarket(x) for x in a]);offer_base=med([len(x["offers"]) for x in a])
  if nmarket(b)*2>base or len(b["offers"])*2>offer_base:return out
  return result(baseline_sellers=rational(base),current_sellers=nmarket(b),baseline_offers=rational(offer_base),current_offers=len(b["offers"]),shortage_confirmed=False)
 if k=="D03" and exact(p,("previous_buy","previous_sell","current_buy","current_sell")):
  a,b,c,d=[p[x] for x in ("previous_buy","previous_sell","current_buy","current_sell")]
  if not all(enough(x) and x["scope"]==row["scope"] for x in (a,b,c,d)) or not distinct([a,b,c,d]) or not same(a,c) or not same(b,d) or not same(a,b,("side",)) or a["side"]!="buy" or b["side"]!="sell" or max(a["at"],b["at"])>=min(c["at"],d["at"]) or abs(a["at"]-b["at"])>300 or abs(c["at"]-d["at"])>300:return out
  old=med(nums(b))-med(nums(a));new=med(nums(d))-med(nums(c))
  if old<0 or new<=old:return out
  return result(old_spread=rational(old),new_spread=rational(new),currency=a["currency"],buy_depth=sum(o["quantity"] for o in c["offers"]),sell_depth=sum(o["quantity"] for o in d["offers"]),profit_guaranteed=False)
 if k=="D05" and exact(p,("snapshots","exchange_terms")) and bound(p["exchange_terms"]) and isinstance(p["snapshots"],list) and 2<=len(p["snapshots"])<=50:
  a=p["snapshots"]
  if not all(enough(x) and same(a[0],x,("scope",)) and x["scope"].split(":")[0]==a[0]["scope"].split(":")[0] for x in a) or not distinct(a) or len({x["scope"] for x in a})!=len(a) or row["scope"] not in {x["scope"] for x in a} or max(x["at"] for x in a)-min(x["at"] for x in a)>300:return out
  values=[med(nums(x)) for x in a]
  if max(values)*100<min(values)*120:return out
  return result(rows=[dict(scope=x["scope"],median=rational(v),offers=len(x["offers"])) for x,v in zip(a,values)],currency=a[0]["currency"],side=a[0]["side"],transfer_profit_verified=False)
 if k=="D06" and exact(p,("catalog_ref","catalog_at","samples","prior_coverage")) and authority() and bound(p["catalog_ref"]) and integer(p["catalog_at"],1,now) and p["prior_coverage"]=="catalog_new_observed" and isinstance(p["samples"],list) and 2<=len(p["samples"])<=20:
  a=p["samples"]
  if not all(snap(x) and same(a[0],x) and x["scope"]==row["scope"] and x["at"]>=p["catalog_at"] and x["offers"] for x in a) or not distinct(a) or len({x["at"] for x in a})!=len(a):return out
  offers={}; sellers=set()
  for x in a:
   for o in x["offers"]:
    offers.setdefault(o["id"],[]).append(o["price"]);sellers.add(o["seller"])
  if len(offers)<3 or len(sellers)<3:return out
  values=[v for vs in offers.values() for v in vs]
  return result(asking_range=[min(values),max(values)],currency=a[0]["currency"],side=a[0]["side"],observations=len(offers),established_price=False)
 if k=="D07" and exact(p,("base","variant","base_modifiers","variant_modifiers","changed_field")):
  a,b=p["base"],p["variant"];x,y=p["base_modifiers"],p["variant_modifiers"];keys=("upgrade","level","wear","kit","binding","modification")
  if not enough(a) or not enough(b) or a["scope"]!=row["scope"] or not same(a,b,("variant",)) or a["variant"]==b["variant"] or abs(a["at"]-b["at"])>300 or not distinct([a,b]) or not exact(x,keys) or not exact(y,keys) or p["changed_field"] not in keys or not all(type(v) in (str,int,bool) for z in (x,y) for v in z.values()) or [q for q in keys if x[q]!=y[q]]!=[p["changed_field"]]:return out
  first,second=med(nums(a)),med(nums(b))
  if second<=first:return out
  return result(changed_field=p["changed_field"],base_median=rational(first),variant_median=rational(second),difference=rational(second-first),currency=a["currency"],side=a["side"],causation_verified=False)
 if k=="D08" and exact(p,("recipe_version","recipe_ref","currency","ingredients","chance_ppm","fee")) and authority() and fixture(p["recipe_version"]) and bound(p["recipe_ref"]) and currency(p["currency"]) and money(p["fee"],0) and isinstance(p["ingredients"],list) and 1<=len(p["ingredients"])<=30:
  a=p["ingredients"]
  if not all(exact(x,("item_ref","quantity","unit_price","return_on_failure","price_ref","currency")) and x["currency"]==p["currency"] and fixture(x["item_ref"]) and integer(x["quantity"],1,10**9) and money(x["unit_price"]) and integer(x["return_on_failure"],0,x["quantity"]) and bound(x["price_ref"]) for x in a) or len({x["item_ref"] for x in a})!=len(a):return out
  if p["chance_ppm"] is not None and not integer(p["chance_ppm"],1,10**6):return out
  cost=sum(x["quantity"]*x["unit_price"] for x in a)+p["fee"];fail=cost-sum(x["return_on_failure"]*x["unit_price"] for x in a);chance=p["chance_ppm"]
  expectation=Fraction(cost)+Fraction(10**6-chance,chance)*fail if chance is not None else None
  return result(attempt_cost=cost,failure_net_cost=fail,expected_cost_to_success=rational(expectation) if expectation is not None else None,currency=p["currency"],assumptions="fixed prices and independent attempts; not guaranteed")
 if k=="D09" and exact(p,("deadline","timezone_offset_min","region","rewards","account_limit","revision_ref","latest_revision")) and authority() and integer(p["deadline"],now+1) and integer(p["timezone_offset_min"],-720,840) and p["region"]==row["scope"] and isinstance(p["rewards"],list) and 1<=len(p["rewards"])<=100 and all(fixture(x) for x in p["rewards"]) and integer(p["account_limit"],1,10**9) and bound(p["revision_ref"]) and p["latest_revision"]==row["revision"]:
  return result(deadline=p["deadline"],reward_count=len(set(p["rewards"])),account_limit=p["account_limit"],reminder_key=digest([row["object_ref"],row["revision"],p["deadline"]]),expires_at=p["deadline"])
 if k=="D10" and exact(p,("old","new","old_ref","new_ref","conditions_key","currency","kind")) and authority() and all(money(p[x],0) for x in ("old","new")) and p["old"]!=p["new"] and bound(p["old_ref"]) and bound(p["new_ref"]) and p["old_ref"]!=p["new_ref"] and fixture(p["conditions_key"]) and currency(p["currency"]) and p["kind"] in ("reward","commission"):
  d=p["new"]-p["old"];return result(kind=p["kind"],difference_per_operation=d,difference_for_ten=10*d,currency=p["currency"],conditions_key=p["conditions_key"])
 if k=="D11" and exact(p,("candidate","comparables","listing_ref","active","rare_class_ref")) and p["active"] is True and authority() and bound(p["rare_class_ref"]) and bound(p["listing_ref"]) and isinstance(p["comparables"],list) and 3<=len(p["comparables"])<=30 and snap(p["candidate"]):
  x=p["candidate"];a=p["comparables"]
  if x["scope"]!=row["scope"] or x["side"]!="sell" or len(x["offers"])!=1 or x["ref"]!=p["listing_ref"] or not all(enough(y) and same(x,y) and abs(x["at"]-y["at"])<=86400 for y in a) or not distinct(a+[x]):return out
  comparable={};observed={}
  for y in sorted(a,key=lambda z:(z["at"],z["ref"])):
   for o in y["offers"]:
    if o["id"]==x["offers"][0]["id"]:continue
    if o["id"] in observed and observed[o["id"]]==y["at"] and comparable[o["id"]]!=o:return dict(out,state="conflict")
    comparable[o["id"]]=o;observed[o["id"]]=y["at"]
  if len(comparable)<5 or len({o["seller"] for o in comparable.values()})<3:return out
  m=med(o["price"] for o in comparable.values());price=x["offers"][0]["price"]
  if price*100<150*m and price*100>50*m:return out
  return result(asking_price=price,comparison_median=rational(m),offer_count=len(comparable),currency=x["currency"],sold_verified=False)
 if k=="D12" and exact(p,("before","after","currency","variant","metric","window_seconds","complete")) and p["complete"] is True and p["metric"] in ("executed_trade","listing") and currency(p["currency"]) and fixture(p["variant"]) and integer(p["window_seconds"],60,7*86400) and all(isinstance(p[q],list) and 3<=len(p[q])<=500 for q in ("before","after")):
  a,b=p["before"],p["after"];allrows=a+b
  if not all(exact(x,("id","ref","scope","variant","currency","metric","price","quantity","at")) and fixture(x["id"]) and bound(x["ref"]) and x["scope"]==row["scope"] and all(x[q]==p[q] for q in ("currency","variant","metric")) and money(x["price"]) and integer(x["quantity"],1,10**9) and integer(x["at"],1,now) for x in allrows) or len({x["id"] for x in allrows})!=len(allrows) or len({x["ref"] for x in allrows})!=len(allrows):return out
  end=max(x["at"] for x in b);mid=end-p["window_seconds"];start=mid-p["window_seconds"]
  if not all(start<x["at"]<=mid for x in a) or not all(mid<x["at"]<=end for x in b):return out
  old,new=med(x["price"] for x in a),med(x["price"] for x in b);oldq=sum(x["quantity"] for x in a);newq=sum(x["quantity"] for x in b)
  if abs(new-old)*100>old*5 or newq*100<oldq*120:return out
  return result(metric="executed_trade_volume" if p["metric"]=="executed_trade" else "listing_activity_only",old_quantity=oldq,new_quantity=newq,old_median=rational(old),new_median=rational(new),currency=p["currency"],fixture_trade_volume_available=p["metric"]=="executed_trade",live_trade_volume_verified=False)
 return out
