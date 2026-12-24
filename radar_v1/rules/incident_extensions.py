"""P38 H07-H10: scoped operational facts, synthetic only.
No live probes, player dossiers or conclusions from collector failure.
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
 if k=="H07" and exact(p,("metric","provider","capacity","window_start","window_end","samples")) and p["metric"] in ("login_queue","online_players") and fixture(p["provider"]) and integer(p["capacity"],1,10**7) and integer(p["window_start"]) and integer(p["window_end"],1,now) and p["window_start"]<p["window_end"] and isinstance(p["samples"],list) and 3<=len(p["samples"])<=200:
  samples=p["samples"]
  if not all(exact(x,("metric","provider","scope","at","count","ref","complete")) and x["metric"]==p["metric"] and x["provider"]==p["provider"] and x["scope"]==row["scope"] and integer(x["at"],p["window_start"],p["window_end"]) and integer(x["count"],0,10**7) and (p["metric"]=="login_queue" or x["count"]<=p["capacity"]) and bound(x["ref"]) and x["complete"] is True for x in samples):return out
  if len({x["ref"] for x in samples})!=len(samples) or len({x["at"] for x in samples})!=len(samples):return out
  points=sorted(samples,key=lambda x:x["at"]);peak=max(points,key=lambda x:x["count"])
  if peak["count"]<=points[0]["count"]:return out
  return result(metric=p["metric"],peak=peak["count"],peak_at=peak["at"],baseline=points[0]["count"],capacity=p["capacity"],observed_window=[points[0]["at"],points[-1]["at"]],sample_count=len(points),all_time_record=False,source_refs=[x["ref"] for x in points])
 if k=="H08" and exact(p,("build","platform","symptom_code","reports","support_ref")) and fixture(p["build"]) and p["platform"]==row["scope"].split(":")[0] and p["symptom_code"] in ("crash","login","freeze","render","audio","connection") and isinstance(p["reports"],list) and 1<=len(p["reports"])<=200 and (p["support_ref"] is None or bound(p["support_ref"])):
  reports=[x for x in p["reports"] if exact(x,("build","scope","symptom_code","origin","ref","at","reproduced")) and x["build"]==p["build"] and x["scope"]==row["scope"] and x["symptom_code"]==p["symptom_code"] and fixture(x["origin"]) and bound(x["ref"]) and integer(x["at"],max(1,now-7*86400),now) and x["reproduced"] is True]
  origins={x["origin"] for x in reports};sources={x["ref"] for x in reports}
  support=authority() and bound(p["support_ref"])
  if len(origins)<2 or len(sources)<2:return out
  return result(build=p["build"],platform=p["platform"],symptom_code=p["symptom_code"],independent_origin_count=len(origins),support_statement_observed=support,source_refs=sorted(sources),cause_verified=False)
 if k=="H09" and exact(p,("operation","from_scopes","to_scopes","scheduled_at","timezone_offset_min","property_policy","announcement_ref","launch_ref","launched_at")) and authority() and p["operation"] in ("opening","merge","transfer") and all(isinstance(p[x],list) and len(p[x])<=50 and all(scope(q) for q in p[x]) and len(set(p[x]))==len(p[x]) for x in ("from_scopes","to_scopes")) and p["to_scopes"] and row["scope"] in p["from_scopes"]+p["to_scopes"] and integer(p["scheduled_at"]) and integer(p["timezone_offset_min"],-720,840) and p["property_policy"] in ("preserved_as_announced","migration_rules_announced","not_specified") and bound(p["announcement_ref"]):
  if p["operation"]=="opening" and p["from_scopes"] or p["operation"]=="merge" and (len(p["from_scopes"])<2 or len(p["to_scopes"])!=1) or p["operation"]=="transfer" and not p["from_scopes"]:return out
  if (p["launch_ref"] is None)!=(p["launched_at"] is None):return out
  if p["launch_ref"] is not None and (not bound(p["launch_ref"]) or not integer(p["launched_at"],1,now)):return out
  verified=bound(p["launch_ref"]) and p["launch_ref"]!=p["announcement_ref"] and integer(p["launched_at"],1,now)
  return result(operation=p["operation"],from_scopes=p["from_scopes"],to_scopes=p["to_scopes"],scheduled_at=p["scheduled_at"],launch_state="fixture_launch_observed" if verified else "announced_only",property_policy=p["property_policy"],actual_property_preservation_verified=False)
 if k=="H10" and exact(p,("event_key","window_start","window_end","asset_kind","cases","support_ref")) and fixture(p["event_key"]) and p["asset_kind"] in ("vehicle","property","inventory","currency") and integer(p["window_start"]) and integer(p["window_end"],1,now) and p["window_start"]<p["window_end"] and isinstance(p["cases"],list) and 1<=len(p["cases"])<=200 and (p["support_ref"] is None or bound(p["support_ref"])):
  matches=[x for x in p["cases"] if exact(x,("case_ref","scope","at","event_key","asset_kind","statement_ref","independent_proof_ref","origin","state")) and fixture(x["case_ref"]) and x["scope"]==row["scope"] and x["event_key"]==p["event_key"] and x["asset_kind"]==p["asset_kind"] and integer(x["at"],p["window_start"],p["window_end"]) and bound(x["statement_ref"]) and bound(x["independent_proof_ref"]) and x["statement_ref"]!=x["independent_proof_ref"] and fixture(x["origin"]) and x["state"]=="fixture_case_confirmed"]
  bycase={}
  for x in matches:
   if x["case_ref"] in bycase and x!=bycase[x["case_ref"]]:return dict(out,state="conflict")
   bycase[x["case_ref"]]=x
  values=list(bycase.values()); proof={r for x in values for r in (x["statement_ref"],x["independent_proof_ref"])}
  if len(values)<3 or len(proof)!=2*len(values) or len({x["origin"] for x in values})<3:return out
  return result(asset_kind=p["asset_kind"],unique_confirmed_cases=len(values),observed_window=[p["window_start"],p["window_end"]],support_statement_observed=authority() and bound(p["support_ref"]),common_cause_verified=False,source_refs=sorted(proof))
 return out
