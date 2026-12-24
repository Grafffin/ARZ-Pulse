"""P38 G02–G10: game mechanic/rank evidence, synthetic scoped cases only."""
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
 def ranked(x):
  return exact(x,("season","board","scope","at","complete","state","ref","rows","tie_rule")) and fixture(x["season"]) and fixture(x["board"]) and x["scope"]==row["scope"] and integer(x["at"],1,now) and x["complete"] is True and x["state"] in ("interim","final") and bound(x["ref"]) and x["tie_rule"] in ("shared_rank","unknown","explicit_tiebreak") and isinstance(x["rows"],list) and 1<=len(x["rows"])<=200 and all(exact(r,("case_member","rank","score")) and fixture(r["case_member"]) and integer(r["rank"],1,200) and integer(r["score"],0,10**12) for r in x["rows"]) and len({r["case_member"] for r in x["rows"]})==len(x["rows"]) and (x["tie_rule"]=="shared_rank" or len({r["rank"] for r in x["rows"]})==len(x["rows"])) and all(a["rank"]>=b["rank"] or a["score"]>=b["score"] for a in x["rows"] for b in x["rows"])
 if k=="G02" and exact(p,("track","build","modifications","unit","runs","claim_ref")) and all(fixture(p[x]) for x in ("track","build","modifications")) and p["unit"]=="km/h" and bound(p["claim_ref"]) and isinstance(p["runs"],list) and len(p["runs"])<=50:
  r=[x for x in p["runs"] if exact(x,("track","build","modifications","speed","ref","origin")) and all(x[q]==p[q] for q in ("track","build","modifications")) and integer(x["speed"],1,10000) and bound(x["ref"]) and fixture(x["origin"])]
  if len({x["origin"] for x in r})<2 or len({x["ref"] for x in r})<2:return result(claim_state="author_claim_only",record_verified=False)
  return result(claim_state="repeated_fixture_measurement",speed_range=[min(x["speed"] for x in r),max(x["speed"] for x in r)],unit=p["unit"],record_verified=False)
 if k=="G03" and exact(p,("old_version","new_version","old_property","new_property","activation_ref","restriction_ref","old_ref","new_ref","practical_scenario")) and authority() and all(fixture(p[x]) for x in ("old_version","new_version","old_property","new_property","practical_scenario")) and p["old_version"]!=p["new_version"] and p["old_property"]!=p["new_property"] and all(bound(p[x]) for x in ("activation_ref","restriction_ref","old_ref","new_ref")) and p["old_ref"]!=p["new_ref"] and bound(p["practical_scenario"]):
  return result(old_property=p["old_property"],new_property=p["new_property"],activation_ref=p["activation_ref"],restriction_ref=p["restriction_ref"],scenario_ref=p["practical_scenario"],effect_guaranteed=False)
 if k=="G04" and exact(p,("official_ref","possible_rewards","observed","draw_count","denominator_ref")) and authority() and bound(p["official_ref"]) and isinstance(p["possible_rewards"],list) and 1<=len(p["possible_rewards"])<=100 and all(fixture(x) for x in p["possible_rewards"]) and len(set(p["possible_rewards"]))==len(p["possible_rewards"]) and isinstance(p["observed"],list) and len(p["observed"])<=200:
  obs=p["observed"]
  if not all(exact(x,("draw_ref","reward","source_ref")) and fixture(x["draw_ref"]) and x["reward"] in p["possible_rewards"] and bound(x["source_ref"]) for x in obs) or len({x["draw_ref"] for x in obs})!=len(obs) or len({x["source_ref"] for x in obs})!=len(obs):return out
  count=p["draw_count"]
  if count is not None and (not integer(count,1,10**9) or count<len(obs) or not bound(p["denominator_ref"])):return out
  if count is None and p["denominator_ref"] is not None:return out
  return result(possible_rewards=p["possible_rewards"],observed_reward_counts={r:sum(x["reward"]==r for x in obs) for r in sorted(set(x["reward"] for x in obs))},observed_denominator=count,probability_verified=False)
 if k=="G05" and exact(p,("ranking","target_member","achievement_ref")) and authority() and ranked(p["ranking"]) and fixture(p["target_member"]) and p["target_member"]==row["object_ref"] and bound(p["achievement_ref"]):
  x=next((x for x in p["ranking"]["rows"] if x["case_member"]==p["target_member"]),None)
  if not x or x["rank"]!=1:return out
  return result(rank=1,coverage=len(p["ranking"]["rows"]),stage=p["ranking"]["state"],shared_first=sum(r["rank"]==1 for r in p["ranking"]["rows"])>1,all_time_achievement_verified=False)
 if k=="G06" and exact(p,("old","new","tie_rule_ref")) and ranked(p["old"]) and ranked(p["new"]) and bound(p["tie_rule_ref"]):
  a,b=p["old"],p["new"]
  if any(a[q]!=b[q] for q in ("season","board","scope","tie_rule")) or a["at"]>=b["at"] or a["ref"]==b["ref"] or a["tie_rule"]=="unknown":return out
  old={r["case_member"] for r in a["rows"] if r["rank"]==1};new={r["case_member"] for r in b["rows"] if r["rank"]==1}
  if not old or not new or old==new:return out
  return result(leader_changed=old!=new,shared_first=len(new)>1,stage=b["state"],prize_verified=False)
 if k=="G07" and exact(p,("ranking","target_member","criteria_ref","applicability","applicability_ref","decision","decision_ref")) and authority() and ranked(p["ranking"]) and p["target_member"]==row["object_ref"] and any(r["case_member"]==p["target_member"] for r in p["ranking"]["rows"]) and bound(p["criteria_ref"]) and p["applicability"] in ("eligible","ineligible","unknown") and (p["applicability"]=="unknown" or bound(p["applicability_ref"])) and p["decision"] in ("pending","awarded","denied"):
  if p["decision"]=="pending" and p["decision_ref"] is not None:return out
  if p["decision"]!="pending" and (p["ranking"]["state"]!="final" or not bound(p["decision_ref"]) or p["decision_ref"] in {p["criteria_ref"],p["applicability_ref"]}):return out
  if p["decision"]=="denied" and p["applicability"]!="ineligible":return dict(out,state="conflict")
  return result(eligibility=p["applicability"],attributed_decision=p["decision"],prize_denial_observed=p["decision"]=="denied")
 if k=="G08" and exact(p,("build","scenario","control","runs","expected")) and all(fixture(p[x]) for x in ("build","scenario","control")) and p["scenario"]!=p["control"] and type(p["expected"]) is int and isinstance(p["runs"],list) and 4<=len(p["runs"])<=100:
  a=p["runs"]
  if not all(exact(x,("build","condition","origin","ref","value")) and x["build"]==p["build"] and x["condition"] in (p["scenario"],p["control"]) and fixture(x["origin"]) and bound(x["ref"]) and type(x["value"]) is int for x in a) or len({x["ref"] for x in a})!=len(a):return out
  b=[x for x in a if x["condition"]==p["scenario"]];c=[x for x in a if x["condition"]==p["control"]]
  if any(len({x["origin"] for x in y})<2 for y in (b,c)):return out
  return result(scenario_range=[min(x["value"] for x in b),max(x["value"] for x in b)],control_range=[min(x["value"] for x in c),max(x["value"] for x in c)],build=p["build"],universal_claim=False)
 if k=="G09" and exact(p,("old_item","new_item","old_variant","new_variant","historical_ref","release_ref","availability","availability_ref")) and authority() and p["old_item"]==row["object_ref"] and all(fixture(p[x]) for x in ("old_item","new_item","old_variant","new_variant")) and all(bound(p[x]) for x in ("historical_ref","release_ref","availability_ref")) and p["historical_ref"]!=p["release_ref"] and p["availability"] in ("announced","observed"):
  exact_return=(p["old_item"],p["old_variant"])==(p["new_item"],p["new_variant"])
  return result(relation="exact_item" if exact_return else "analogue_only",availability=p["availability"],full_return_observed=exact_return and p["availability"]=="observed")
 if k=="G10" and exact(p,("before","after","compatibility_ref","property_ref")) and authority() and bound(p["compatibility_ref"]) and bound(p["property_ref"]):
  a,b=p["before"],p["after"];keys=("build","kit","conditions","value","ref","compatible")
  if not all(exact(x,keys) and all(fixture(x[q]) for q in ("build","kit","conditions")) and type(x["value"]) is int and bound(x["ref"]) and x["compatible"] is True for x in (a,b)) or a["build"]==b["build"] or a["ref"]==b["ref"] or a["kit"]!=b["kit"] or a["conditions"]!=b["conditions"] or a["value"]==b["value"]:return out
  return result(before=a["value"],after=b["value"],difference=b["value"]-a["value"],kit=a["kit"],result_guaranteed=False)
 return out
