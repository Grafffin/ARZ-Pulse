"""G01/I01/K01/K08 typed synthetic notices, exact current source references.
Replaces initial smoke-only fixture contracts; not a live parser.
"""
from radar_v1.rules.fixture_contract import base,exact,fixture,integer

def evaluate(row,*,now,current_refs):
 out,c=base(row,now,current_refs)
 if c is None:return out
 k,p=c.rule,c.payload
 if k=="G01" and exact(p,("vehicle_id","configuration","availability","announcement_ref","parameter_ref","access_ref","availability_ref","available_at")) and c.authority() and p["vehicle_id"]==c.obj and fixture(p["configuration"]) and p["availability"] in ("announced","available_observed") and c.bound_distinct([p["announcement_ref"],p["parameter_ref"],p["access_ref"]]):
  if p["availability"]=="announced":
   if p["availability_ref"] is not None or p["available_at"] is not None:return out
  elif not c.bound_distinct([p["announcement_ref"],p["availability_ref"]]) or not integer(p["available_at"],1,now):return out
  return c.result(vehicle_id=p["vehicle_id"],configuration=p["configuration"],availability=p["availability"],access_ref=p["access_ref"],parameter_ref=p["parameter_ref"],live_availability_verified=False)
 if k=="I01" and exact(p,("announcement_ref","responsible_role","role_ref","application_ref","eligibility_ref","deadline","region","timezone_offset_min")) and c.authority() and p["responsible_role"] in ("game_staff","event_organizer") and p["region"]==c.scope and c.bound_distinct([p["announcement_ref"],p["role_ref"],p["application_ref"],p["eligibility_ref"]]) and integer(p["deadline"],now+1) and integer(p["timezone_offset_min"],-720,840):
  return c.result(deadline=p["deadline"],application_ref=p["application_ref"],eligibility_ref=p["eligibility_ref"],responsible_role=p["responsible_role"],timezone_offset_min=p["timezone_offset_min"])
 if k in ("K01","K08") and exact(p,("old","new","exact_relation_ref")) and c.bound(p["exact_relation_ref"]):
  a,b=p["old"],p["new"];keys=("scope","object_ref","claim_key","field","value","date","source_ref","revision","modality")
  if not all(exact(x,keys) and x["scope"]==c.scope and x["object_ref"]==c.obj and fixture(x["claim_key"]) and fixture(x["field"]) and type(x["value"]) in (str,int) and (not isinstance(x["value"],str) or 1<=len(x["value"])<=200) and integer(x["date"],1,now) and c.bound(x["source_ref"]) and integer(x["revision"],1,10**6) and x["modality"] in ("reported","official_statement","correction") for x in (a,b)):return out
  if any(a[q]!=b[q] for q in ("claim_key","field")) or a["date"]>=b["date"] or a["revision"]>=b["revision"] or a["value"]==b["value"] or not c.bound_distinct([a["source_ref"],b["source_ref"],p["exact_relation_ref"]]):return out
  if k=="K08" and b["modality"]!="correction":return out
  if k=="K01" and b["modality"]=="correction":return out
  return c.result(previous_ref=a["source_ref"],current_ref=b["source_ref"],current_value=b["value"],modality=b["modality"],correction_priority=k=="K08",previous_claim_suppressed=k=="K08",fact_verified=False)
 return out
