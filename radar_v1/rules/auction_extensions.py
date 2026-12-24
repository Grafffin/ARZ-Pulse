"""P38 C06-C12: bounded, typed auction/asset evidence; synthetic only.
Result, transfer and valuation remain three distinct claims.
"""
import re
from cases.brief.dependencies import digest
MAX=4102444800
FIELDS={"mode","rule","scope","object_ref","revision","source_refs","authority_ref","payload","digest"}
def fixture(v):return isinstance(v,str) and re.fullmatch(r"fixture:[A-Za-z0-9._:-]{1,110}",v) is not None
def scope(v):return isinstance(v,str) and re.fullmatch(r"(pc|mobile):[A-Za-z0-9._:-]{1,60}",v) is not None
def integer(v,lo=1,hi=MAX):return type(v) is int and lo<=v<=hi
def exact(v,keys):return isinstance(v,dict) and set(v)==set(keys)
def evaluate(row,*,now,current_refs):
 out=dict(rule=None,state="watch",fixture_only=True,publication_ready=False)
 if not exact(row,FIELDS) or row["mode"]!="synthetic" or row["digest"]!=digest({k:v for k,v in row.items() if k!="digest"}):return dict(out,state="blocked",reason="unbound_observation")
 if not scope(row["scope"]) or not fixture(row["object_ref"]) or not integer(row["revision"],1,10**6) or not integer(now) or not isinstance(row["source_refs"],list) or not 1<=len(row["source_refs"])<=500 or not all(fixture(x) for x in row["source_refs"]) or not isinstance(current_refs,set) or not set(row["source_refs"])<=current_refs:return dict(out,state="blocked",reason="missing_current_source")
 k=row["rule"];p=row["payload"];refs=set(row["source_refs"]);auth=row["authority_ref"]
 def bound(r):return isinstance(r,str) and r in refs
 def result(**kw):return dict(out,rule=k,state="research",**kw)
 def authority():return fixture(auth) and auth in current_refs
 def currency(v):return v in ("SA$","VC$","AZ","TOKEN")
 def completed(x):return exact(x,("lot_ref","object_ref","class_ref","scope","currency","amount","at","status","result_ref")) and all(fixture(x[q]) for q in ("lot_ref","object_ref","class_ref")) and scope(x["scope"]) and currency(x["currency"]) and integer(x["amount"],1,10**18) and integer(x["at"],1,now) and x["status"]=="final_observed" and bound(x["result_ref"])
 if k in ("C06","C07") and exact(p,("target","history","window_start","window_end","coverage")) and authority() and completed(p["target"]) and p["target"]["scope"]==row["scope"] and p["target"]["object_ref"]==row["object_ref"] and integer(p["window_start"]) and integer(p["window_end"],1,now) and p["window_start"]<p["window_end"] and p["coverage"] in ("bounded_complete","bounded_observed") and isinstance(p["history"],list) and 1<=len(p["history"])<=200:
  t=p["target"]
  if not p["window_start"]<=t["at"]<=p["window_end"]:return out
  hist=[]
  for x in p["history"]:
   if not completed(x) or any(x[q]!=t[q] for q in ("class_ref","scope","currency")) or not p["window_start"]<=x["at"]<=p["window_end"] or x["lot_ref"]==t["lot_ref"]:return out
   hist.append(x)
  if len({x["lot_ref"] for x in hist})!=len(hist) or len({x["result_ref"] for x in hist}|{t["result_ref"]})!=len(hist)+1:return out
  amounts=[x["amount"] for x in hist];n=len(amounts)
  if k=="C06":
   if n<10:return out
   # Conservative exact rank: count ties as <= instead of calling ties cheap.
   rank=sum(x<=t["amount"] for x in amounts)
   if rank*100>n*10:return out
   return result(amount=t["amount"],currency=t["currency"],comparison_count=n,percentile_fraction=[rank,n],observed_window=[p["window_start"],p["window_end"]],sale_or_ownership_verified=False)
  if n<3 or t["amount"]<=max(amounts):return out
  return result(amount=t["amount"],currency=t["currency"],comparison_count=n+1,record_scope="maximum_among_known_results_in_window",observed_window=[p["window_start"],p["window_end"]],coverage=p["coverage"],all_time_record=False)
 if k=="C08" and exact(p,("case_ref","relation_ref","wins","return_refs")) and authority() and p["case_ref"]==row["object_ref"] and bound(p["relation_ref"]) and isinstance(p["wins"],list) and 2<=len(p["wins"])<=100 and isinstance(p["return_refs"],list) and len(p["return_refs"])<=100:
  wins=p["wins"]
  if not all(exact(x,("lot_ref","object_ref","scope","result_ref","case_ref","status")) and all(fixture(x[q]) for q in ("lot_ref","object_ref")) and x["scope"]==row["scope"] and x["case_ref"]==p["case_ref"] and bound(x["result_ref"]) and x["status"]=="final_observed" for x in wins):return out
  for q in ("lot_ref","object_ref","result_ref"):
   if len({x[q] for x in wins})!=len(wins):return out
  returns=p["return_refs"]; win_refs={x["result_ref"] for x in wins}
  if not all(exact(x,("result_ref","return_act_ref")) and x["result_ref"] in win_refs and bound(x["return_act_ref"]) and x["return_act_ref"] not in win_refs for x in returns):return out
  if len({x["result_ref"] for x in returns})!=len(returns) or len({x["return_act_ref"] for x in returns})!=len(returns):return out
  return result(final_wins=len(wins),returned_results=len(returns),current_ownership_verified=False,spending_verified=False)
 if k=="C09" and exact(p,("scope_set","observations","window_start","window_end")) and authority() and isinstance(p["scope_set"],list) and 1<=len(p["scope_set"])<=50 and all(scope(x) for x in p["scope_set"]) and row["scope"] in p["scope_set"] and integer(p["window_start"]) and integer(p["window_end"],1,now) and p["window_start"]<p["window_end"] and isinstance(p["observations"],list) and 2<=len(p["observations"])<=200:
  obs=p["observations"]
  if not all(exact(x,("object_ref","scope","kind","status","at","ref","previous_status","previous_at","previous_ref")) and fixture(x["object_ref"]) and x["scope"] in p["scope_set"] and x["kind"] in ("business","kiosk") and x["status"] in ("state_owned_observed","auction_open_observed") and integer(x["at"],p["window_start"],p["window_end"]) and bound(x["ref"]) and x["previous_status"]=="privately_held_observed" and integer(x["previous_at"],1,x["at"]-1) and bound(x["previous_ref"]) and x["ref"]!=x["previous_ref"] for x in obs):return out
  keys={(x["scope"],x["object_ref"]) for x in obs}
  if len(keys)<3 or len({r for x in obs for r in (x["ref"],x["previous_ref"])})!=2*len(obs) or len(keys)!=len(obs):return out
  return result(scopes=[dict(scope=s,count=sum(x[0]==s for x in keys)) for s in sorted({s for s,_ in keys})],unique_objects=len(keys),cause_verified=False,observed_window=[p["window_start"],p["window_end"]])
 if k=="C10" and exact(p,("currency","amount","conditions_ref","unit_label","conversion")) and authority() and p["currency"] in ("AZ","TOKEN") and integer(p["amount"],1,10**18) and bound(p["conditions_ref"]) and p["unit_label"]==p["currency"] and p["conversion"] is None:
  return result(amount=p["amount"],original_unit=p["currency"],conversion=None,sale_verified=False)
 if k=="C11" and exact(p,("round","lot_ref","opening_ref","bid_ref","appeal_ref","decision_ref","start","end","bid_at","timezone_offset_min","minimum_step","previous_bid","amount","decision")) and authority() and p["lot_ref"]==row["object_ref"] and integer(p["round"],1,1000) and all(bound(p[x]) for x in ("opening_ref","bid_ref","appeal_ref")) and len({p[x] for x in ("opening_ref","bid_ref","appeal_ref")})==3 and integer(p["start"]) and integer(p["end"],1,now) and p["start"]<p["end"] and integer(p["bid_at"],1,now) and integer(p["timezone_offset_min"],-720,840) and all(integer(p[x],1,10**18) for x in ("minimum_step","previous_bid","amount")) and p["decision"] in ("pending","upheld","reversed","remand"):
  if p["decision"]!="pending" and (not bound(p["decision_ref"]) or p["decision_ref"] in {p["opening_ref"],p["bid_ref"],p["appeal_ref"]}):return out
  if p["decision"]=="pending" and p["decision_ref"] is not None:return out
  return result(round=p["round"],timing_consistent=p["start"]<=p["bid_at"]<p["end"],step_consistent=p["amount"]>=p["previous_bid"]+p["minimum_step"],attributed_decision=p["decision"],result_cancelled_by_system=False)
 if k=="C12" and exact(p,("act_ref","action","effective_at","objects","scope","basis_ref")) and authority() and p["scope"]==row["scope"] and p["action"] in ("transfer","return","seizure") and bound(p["act_ref"]) and bound(p["basis_ref"]) and p["act_ref"]!=p["basis_ref"] and integer(p["effective_at"],1,now) and isinstance(p["objects"],list) and 1<=len(p["objects"])<=100 and all(fixture(x) for x in p["objects"]) and len(set(p["objects"]))==len(p["objects"]) and row["object_ref"] in p["objects"]:
  return result(action=p["action"],effective_at=p["effective_at"],explicit_asset_count=len(p["objects"]),case_object=row["object_ref"],other_assets_inferred=False)
 return out
