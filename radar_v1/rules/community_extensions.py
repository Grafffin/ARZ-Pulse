"""P38 I02–I08: in-game community/RP episodes, not real-life dossiers."""
from radar_v1.rules.fixture_contract import base,exact,fixture,integer,scope

def evaluate(row,*,now,current_refs):
 out,c=base(row,now,current_refs)
 if c is None:return out
 k,p=c.rule,c.payload
 if k=="I02" and exact(p,("organizer_role","organizer_ref","rules_ref","schedule_ref","stages","start_ref","actual_start","final_ref")) and p["organizer_role"] in ("game_staff","event_organizer","player_group") and c.bound_distinct([p["organizer_ref"],p["rules_ref"],p["schedule_ref"]]) and isinstance(p["stages"],list) and 1<=len(p["stages"])<=30:
  a=p["stages"]
  if not all(exact(x,("stage_ref","planned_at","state","observed_at","evidence_ref")) and fixture(x["stage_ref"]) and integer(x["planned_at"]) and x["state"] in ("planned","observed_started","observed_finished") and (x["state"]=="planned" and x["observed_at"] is None and x["evidence_ref"] is None or x["state"]!="planned" and integer(x["observed_at"],1,now) and c.bound(x["evidence_ref"])) for x in a):return out
  if len({x["stage_ref"] for x in a})!=len(a) or any(x["planned_at"]>=y["planned_at"] for x,y in zip(a,a[1:])):return out
  observed=[x for x in a if x["state"]!="planned"]
  if not observed:
   if p["actual_start"] is not None or p["start_ref"] is not None or p["final_ref"] is not None:return out
   return c.result(event_state="announced_only",stages=a,actual_start=None)
  if not integer(p["actual_start"],1,now) or not c.bound(p["start_ref"]) or p["start_ref"] in {p["rules_ref"],p["schedule_ref"]} or p["actual_start"]>min(x["observed_at"] for x in observed):return out
  if any(x["state"]=="planned" for x in a[:len(observed)]) or any(x["observed_at"]>y["observed_at"] for x,y in zip(observed,observed[1:])):return out
  final=p["final_ref"] is not None
  if final and (not c.bound(p["final_ref"]) or p["final_ref"] in {p["start_ref"],p["schedule_ref"]} or any(x["state"]!="observed_finished" for x in a)):return out
  return c.result(event_state="fixture_finished" if final else "fixture_started",stages=a,actual_start=p["actual_start"],final_ref=p["final_ref"])
 if k=="I03" and exact(p,("tournament_ref","bracket_ref","rules_ref","match","appeal")) and c.authority() and p["tournament_ref"]==c.obj and c.bound_distinct([p["bracket_ref"],p["rules_ref"]]):
  m=p["match"]
  if not exact(m,("match_ref","teams","score","result_kind","result_ref","final")) or not fixture(m["match_ref"]) or not isinstance(m["teams"],list) or len(m["teams"])!=2 or not all(fixture(x) for x in m["teams"]) or len(set(m["teams"]))!=2 or not isinstance(m["score"],list) or len(m["score"])!=2 or not all(integer(x,0,10**6) for x in m["score"]) or m["result_kind"] not in ("played","technical") or m["final"] is not True or not c.bound(m["result_ref"]):return out
  appeal=p["appeal"];new=None
  if appeal is not None:
   if not exact(appeal,("match_ref","prior_result_ref","teams","state","decision_ref","revised_score","revised_kind")) or appeal["match_ref"]!=m["match_ref"] or appeal["prior_result_ref"]!=m["result_ref"] or appeal["teams"]!=m["teams"] or appeal["state"] not in ("pending","upheld","reversed") or (appeal["state"]=="pending" and (appeal["decision_ref"] is not None or appeal["revised_score"] is not None or appeal["revised_kind"] is not None)):return out
   if appeal["state"]!="pending" and (not c.bound_distinct([m["result_ref"],appeal["decision_ref"]]) or not isinstance(appeal["revised_score"],list) or len(appeal["revised_score"])!=2 or not all(integer(x,0,10**6) for x in appeal["revised_score"]) or appeal["revised_kind"] not in ("played","technical")):return out
   if appeal["state"]=="upheld" and (appeal["revised_score"]!=m["score"] or appeal["revised_kind"]!=m["result_kind"]):return dict(out,state="conflict")
   if appeal["state"]=="reversed":new=dict(score=appeal["revised_score"],kind=appeal["revised_kind"],ref=appeal["decision_ref"])
  return c.result(prior=dict(score=m["score"],kind=m["result_kind"],ref=m["result_ref"]),current=new or dict(score=m["score"],kind=m["result_kind"],ref=m["result_ref"]),appeal_state=appeal["state"] if appeal else "not_observed",prize_verified=False)
 if k=="I04" and exact(p,("metric","key","before","after","reset_at","reset_ref")) and p["metric"] in ("territory_count","family_rank") and p["key"]==c.obj and integer(p["reset_at"],1,now) and c.bound(p["reset_ref"]):
  a,b=p["before"],p["after"];keys=("scope","season","faction_key","at","value","ref","complete")
  if not all(exact(x,keys) and x["scope"]==c.scope and fixture(x["season"]) and x["faction_key"]==p["key"] and integer(x["at"],p["reset_at"],now) and integer(x["value"],0 if p["metric"]=="territory_count" else 1,10**6) and c.bound(x["ref"]) and x["complete"] is True for x in (a,b)) or a["season"]!=b["season"] or a["at"]>=b["at"] or a["ref"]==b["ref"] or a["value"]==b["value"]:return out
  return c.result(metric=p["metric"],before=a["value"],after=b["value"],period=[a["at"],b["at"]],delta=b["value"]-a["value"],violation_verified=False)
 if k=="I05" and exact(p,("transition","previous_org","current_org","previous_ref","announcement_ref","effective_at","observed_ref")) and c.authority() and p["transition"] in ("closure","merge","return") and fixture(p["previous_org"]) and p["previous_org"]==c.obj and (p["current_org"] is None if p["transition"]=="closure" else fixture(p["current_org"])) and c.bound_distinct([p["previous_ref"],p["announcement_ref"]]) and integer(p["effective_at"]):
  if p["transition"]=="merge" and p["current_org"]==p["previous_org"] or p["transition"]=="return" and p["current_org"]!=p["previous_org"]:return out
  verified=p["observed_ref"] is not None
  if verified and (not c.bound_distinct([p["previous_ref"],p["announcement_ref"],p["observed_ref"]]) or p["effective_at"]>now):return out
  return c.result(transition=p["transition"],effective_at=p["effective_at"],old_org=p["previous_org"],new_org=p["current_org"],state_detail="fixture_transition_observed" if verified else "announced_only",identity_by_name=False)
 if k=="I06" and exact(p,("setting","document_ref","event_ref","roles","outcome","moderation_claim")) and p["setting"]=="in_game_rp" and p["moderation_claim"] is False and p["event_ref"]==c.obj and c.bound(p["document_ref"]) and isinstance(p["roles"],list) and 2<=len(p["roles"])<=20 and all(x in ("rp_judge","rp_claimant","rp_defendant","rp_witness","rp_officer") for x in p["roles"]) and p["outcome"] in ("rp_acquittal","rp_ruling","rp_settlement","rp_case_dismissed"):
  return c.result(label="in_game_rp",roles=sorted(set(p["roles"])),attributed_outcome=p["outcome"],project_moderation_verified=False)
 if k=="I07" and exact(p,("kind","conditions_ref","application_ref","deadline","round","previous_round_ref","announcement_ref","result_ref","result_state")) and c.authority() and p["kind"] in ("recruitment","election") and c.bound_distinct([p["conditions_ref"],p["application_ref"],p["announcement_ref"]]) and integer(p["deadline"]) and integer(p["round"],1,1000) and (p["previous_round_ref"] is None if p["round"]==1 else c.bound(p["previous_round_ref"]) and p["previous_round_ref"]!=p["announcement_ref"]) and p["result_state"] in ("pending","final","repeat_announced"):
  if p["result_state"]=="pending" and p["result_ref"] is not None:return out
  if p["result_state"]!="pending" and (not c.bound(p["result_ref"]) or p["result_ref"]==p["announcement_ref"] or now<p["deadline"]):return out
  return c.result(kind=p["kind"],round=p["round"],application_ref=p["application_ref"],deadline=p["deadline"],state_detail="open" if p["result_state"]=="pending" and now<p["deadline"] else "closed_waiting" if p["result_state"]=="pending" else p["result_state"],result_ref=p["result_ref"],personal_applications_included=False)
 if k=="I08" and exact(p,("event_ref","event_kind","organizer_role","occurred_at","event_proof_ref","permission_ref","permission_state","materials","scale")) and p["event_ref"]==c.obj and p["event_kind"] in ("game_meet","rp_show","charity_in_game","community_competition") and p["organizer_role"]=="player_group" and integer(p["occurred_at"],1,now) and c.bound_distinct([p["event_proof_ref"],p["permission_ref"]]) and p["permission_state"]=="explicit_fixture_permission" and isinstance(p["materials"],list) and 1<=len(p["materials"])<=20 and c.bound_distinct(p["materials"]):
  x=p["scale"]
  if not exact(x,("metric","count","ref")) or x["metric"] not in ("observed_participants","registered_game_entries") or not integer(x["count"],1,10**6) or not c.bound(x["ref"]):return out
  return c.result(event_kind=p["event_kind"],occurred_at=p["occurred_at"],scale=x,materials=p["materials"],permission_ref=p["permission_ref"],personal_identity_inferred=False)
 return out
