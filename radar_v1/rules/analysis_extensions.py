"""P38 K02–K07/K09–K14: editorial aggregate rules, synthetic only.
Every numeric denominator is explicit; no real person profiling or live claim.
"""
from collections import Counter
from fractions import Fraction
from statistics import median
from radar_v1.rules.fixture_contract import base,exact,fixture,integer,scope

def rat(x):return [x.numerator,x.denominator]
def med(v):return median(Fraction(x) for x in v)
def p90(v):return sorted(v)[(9*len(v)+9)//10-1]
def evaluate(row,*,now,current_refs):
 out,c=base(row,now,current_refs,global_ok=True)
 if c is None:return out
 k,p=c.rule,c.payload
 def windows(p):
  return all(integer(p[q],1,now) for q in ("start","middle","end")) and p["start"]<p["middle"]<p["end"] and p["middle"]-p["start"]==p["end"]-p["middle"]
 def in_window(x,side,p):return p["start"]<x<=p["middle"] if side=="before" else p["middle"]<x<=p["end"]
 def unique(rows,id_field,ref_field):return len({x[id_field] for x in rows})==len(rows) and len({x[ref_field] for x in rows})==len(rows)
 if k=="K02" and exact(p,("rule_ref","rule_version","case_type","start","middle","end","complete","before","after")) and c.authority() and c.bound(p["rule_ref"]) and fixture(p["rule_version"]) and p["case_type"] in ("moderation_sanction","appeal_decision") and windows(p) and p["end"]-p["middle"]==7*86400 and p["complete"] is True and all(isinstance(p[q],list) and 5<=len(p[q])<=500 for q in ("before","after")):
  a,b=p["before"],p["after"]
  if not all(exact(x,("case_ref","scope","rule_version","case_type","decision_ref","at","duration_seconds","state")) and fixture(x["case_ref"]) and x["scope"]==c.scope and x["rule_version"]==p["rule_version"] and x["case_type"]==p["case_type"] and c.bound(x["decision_ref"]) and integer(x["at"],1,now) and integer(x["duration_seconds"],0,10**9) and x["state"]=="fixture_final_decision" and in_window(x["at"],q,p) for q in ("before","after") for x in p[q]) or not unique(a+b,"case_ref","decision_ref"):return out
  old,new=med(x["duration_seconds"] for x in a),med(x["duration_seconds"] for x in b)
  if old==new:return out
  return c.result(before_median_seconds=rat(old),after_median_seconds=rat(new),before_n=len(a),after_n=len(b),window=[p["start"],p["middle"],p["end"]],server_wide_inference=False)
 if k=="K03" and exact(p,("currency","asset_class","week_start","week_end","coverage","lots")) and c.authority() and p["currency"] in ("SA$","VC$","AZ","TOKEN") and fixture(p["asset_class"]) and integer(p["week_start"]) and integer(p["week_end"],1,now) and p["week_end"]-p["week_start"]==7*86400 and p["coverage"] in ("bounded_complete","bounded_observed") and isinstance(p["lots"],list) and 3<=len(p["lots"])<=500:
  a=p["lots"]
  if not all(exact(x,("lot_ref","round","scope","currency","asset_class","status","at","amount","start_price","result_ref")) and fixture(x["lot_ref"]) and integer(x["round"],1,1000) and scope(x["scope"]) and x["currency"] in ("SA$","VC$","AZ","TOKEN") and fixture(x["asset_class"]) and x["status"] in ("final","cancelled","waiting","conflict") and integer(x["at"],p["week_start"],p["week_end"]) and c.bound(x["result_ref"]) and (integer(x["amount"],1,10**18) and integer(x["start_price"],1,10**18) if x["status"]=="final" else x["amount"] is None) for x in a):return out
  if len({(x["scope"],x["lot_ref"],x["round"]) for x in a})!=len(a) or len({x["result_ref"] for x in a})!=len(a):return out
  # The latest known round replaces earlier rounds of the same scoped lot.
  latest={}
  for x in sorted(a,key=lambda x:x["round"]):latest[(x["scope"],x["lot_ref"])]=x
  eligible=[];excluded=Counter({"older_round":len(a)-len(latest)})
  for x in latest.values():
   if x["scope"]!=c.scope:excluded["other_scope"]+=1
   elif x["status"]!="final":excluded[x["status"]]+=1
   elif (x["currency"],x["asset_class"])!=(p["currency"],p["asset_class"]):excluded["not_comparable"]+=1
   elif x["amount"]<x["start_price"]:excluded["invalid_result"]+=1
   else:eligible.append(x)
  if len(eligible)<3:return out
  top=sorted(eligible,key=lambda x:(-Fraction(x["amount"],x["start_price"]),x["result_ref"]))[:3]
  return c.result(currency=p["currency"],asset_class=p["asset_class"],known_comparable_count=len(eligible),excluded=dict(sorted(excluded.items())),top=[dict(result_ref=x["result_ref"],amount=x["amount"],start_price=x["start_price"],ratio=rat(Fraction(x["amount"],x["start_price"]))) for x in top],ranking_basis="result_to_start_ratio",ownership_verified=False)
 if k=="K04" and exact(p,("feature","version","configured_scopes","observations","as_of","coverage_ref")) and p["feature"]==c.obj and fixture(p["version"]) and integer(p["as_of"],1,now) and c.bound(p["coverage_ref"]) and isinstance(p["configured_scopes"],list) and 2<=len(p["configured_scopes"])<=100 and all(scope(x) for x in p["configured_scopes"]) and len(set(p["configured_scopes"]))==len(p["configured_scopes"]) and isinstance(p["observations"],list) and len(p["observations"])<=200:
  a=p["observations"]
  if not all(exact(x,("scope","version","state","at","ref")) and x["scope"] in p["configured_scopes"] and x["state"] in ("announced","observed_live") and fixture(x["version"]) and integer(x["at"],1,p["as_of"]) and c.bound(x["ref"]) for x in a):return out
  by={}
  for x in a:
   if x["version"]!=p["version"]:continue
   old=by.get(x["scope"])
   if old and old["at"]==x["at"] and old!=x:return dict(out,state="conflict")
   if old is None or x["at"]>old["at"]:by[x["scope"]]=x
  rows=[dict(scope=s,state=by[s]["state"] if s in by else "unknown",ref=by[s]["ref"] if s in by else None) for s in sorted(p["configured_scopes"])]
  if len({x["state"] for x in rows})<2:return out
  return c.result(version=p["version"],as_of=p["as_of"],coverage_count=len(by),configured_count=len(rows),rows=rows,all_servers_inference=False)
 if k=="K05" and exact(p,("update_ref","metric","provider","conditions","unit","start","middle","end","stable_source","before","after","external_factors","factor_coverage")) and c.bound(p["update_ref"]) and fixture(p["provider"]) and fixture(p["conditions"]) and p["metric"] in ("median_listing_price","case_count") and (p["unit"] in ("SA$","VC$","AZ") if p["metric"]=="median_listing_price" else p["unit"]=="count") and windows(p) and p["end"]-p["middle"]==7*86400 and p["stable_source"] is True and p["factor_coverage"] in ("known_factors_recorded","unknown") and isinstance(p["external_factors"],list) and c.bound_distinct(p["external_factors"]) and all(isinstance(p[q],list) and len(p[q])==7 for q in ("before","after")):
  a,b=p["before"],p["after"]
  if not all(exact(x,("scope","provider","conditions","metric","unit","day","value","ref","complete")) and x["scope"]==c.scope and all(x[r]==p[r] for r in ("provider","conditions","metric","unit")) and integer(x["day"],1,now) and x["complete"] is True and integer(x["value"],0,10**18) and c.bound(x["ref"]) and in_window(x["day"],q,p) for q in ("before","after") for x in p[q]) or len({x["ref"] for x in a+b})!=14:return out
  for rows,start in ((a,p["start"]),(b,p["middle"])):
   if {int((x["day"]-start-1)//86400) for x in rows}!=set(range(7)):return out
  old,new=med(x["value"] for x in a),med(x["value"] for x in b)
  return c.result(metric=p["metric"],unit=p["unit"],before=rat(old),after=rat(new),delta=rat(new-old),before_days=7,after_days=7,known_factor_refs=p["external_factors"],causation_verified=False)
 if k=="K06" and exact(p,("promise_ref","promise_key","original_deadline","correction","completion","last_checked_at")) and c.authority() and c.bound(p["promise_ref"]) and fixture(p["promise_key"]) and integer(p["original_deadline"],1,now) and integer(p["last_checked_at"],p["original_deadline"],now):
  correction=p["correction"];completion=p["completion"];deadline=p["original_deadline"]
  if correction is not None:
   if not exact(correction,("previous_ref","new_deadline","ref","at")) or correction["previous_ref"]!=p["promise_ref"] or not c.bound_distinct([p["promise_ref"],correction["ref"]]) or not integer(correction["new_deadline"]) or not integer(correction["at"],1,p["last_checked_at"]) or correction["new_deadline"]==deadline:return out
   deadline=correction["new_deadline"]
  st="extended_announced" if deadline>p["last_checked_at"] else "not_observed_as_of"
  if completion is not None:
   if not exact(completion,("promise_key","at","ref","state")) or completion["promise_key"]!=p["promise_key"] or completion["state"]!="fixture_completed" or not c.bound_distinct([p["promise_ref"],completion["ref"]]) or not integer(completion["at"],1,p["last_checked_at"]):return out
   st="fixture_completion_observed"
  return c.result(status_as_of=st,checked_at=p["last_checked_at"],original_deadline=p["original_deadline"],current_deadline=deadline,nonfulfilment_verified=False)
 if k=="K07" and exact(p,("mechanic","version","topics","answers")) and p["mechanic"]==c.obj and fixture(p["version"]) and isinstance(p["topics"],list) and 3<=len(p["topics"])<=200 and isinstance(p["answers"],list) and 1<=len(p["answers"])<=200 and c.authority():
  a,b=p["topics"],p["answers"]
  if not all(exact(x,("topic_ref","question_key","mechanic","version","scope","ref")) and fixture(x["topic_ref"]) and fixture(x["question_key"]) and x["mechanic"]==c.obj and x["version"]==p["version"] and x["scope"]==c.scope and c.bound(x["ref"]) for x in a) or not unique(a,"topic_ref","ref"):return out
  if not all(exact(x,("question_key","mechanic","version","scope","answer_ref","state","revision")) and fixture(x["question_key"]) and x["mechanic"]==c.obj and fixture(x["version"]) and x["scope"]==c.scope and c.bound(x["answer_ref"]) and x["state"] in ("confirmed_fixture_answer","withdrawn") and integer(x["revision"],1,10**6) for x in b):return out
  latest={}
  for x in b:
   if x["version"]!=p["version"]:continue
   old=latest.get(x["question_key"])
   if old and old["revision"]==x["revision"] and old!=x:return dict(out,state="conflict")
   if old is None or x["revision"]>old["revision"]:latest[x["question_key"]]=x
  counts=Counter(x["question_key"] for x in a)
  faq=[dict(question_key=q,unique_topics=n,answer_ref=latest[q]["answer_ref"],version=p["version"]) for q,n in sorted(counts.items()) if n>=3 and q in latest and latest[q]["state"]=="confirmed_fixture_answer"]
  if not faq:return out
  return c.result(faq=faq,unknown_questions=sum(q not in latest or latest[q]["state"]!="confirmed_fixture_answer" for q in counts))
 if k=="K09" and exact(p,("window_start","window_end","entries")) and c.authority() and integer(p["window_start"]) and integer(p["window_end"]) and 0<p["window_end"]-p["window_start"]<=7*86400 and p["window_end"]>now and isinstance(p["entries"],list) and 2<=len(p["entries"])<=200:
  a=p["entries"]
  if not all(exact(x,("event_key","scope","deadline","timezone_offset_min","ref","revision","state")) and fixture(x["event_key"]) and scope(x["scope"]) and integer(x["deadline"]) and integer(x["timezone_offset_min"],-720,840) and c.bound(x["ref"]) and integer(x["revision"],1,10**6) and x["state"] in ("announced","finished","cancelled") for x in a):return out
  latest={}
  for x in a:
   key=(x["scope"],x["event_key"]);old=latest.get(key)
   if old and old["revision"]==x["revision"] and old!=x:return dict(out,state="conflict")
   if old is None or x["revision"]>old["revision"]:latest[key]=x
  rows=[x for x in latest.values() if x["state"]=="announced" and max(now,p["window_start"])<x["deadline"]<=p["window_end"]]
  if not rows:return out
  return c.result(entries=sorted(rows,key=lambda x:(x["deadline"],x["scope"],x["event_key"])),excluded_count=len(latest)-len(rows),publication_schedule=False)
 if k=="K10" and exact(p,("case_ref","last_stage","last_observed_at","last_ref","check_refs","minimum_wait_seconds","importance","resolved")) and p["case_ref"]==c.obj and p["last_stage"] in ("announced","pending_decision","under_review","awaiting_result") and integer(p["last_observed_at"],1,now) and c.bound(p["last_ref"]) and isinstance(p["check_refs"],list) and 1<=len(p["check_refs"])<=20 and c.bound_distinct(p["check_refs"]) and integer(p["minimum_wait_seconds"],60,30*86400) and p["importance"] in ("high","normal") and p["resolved"] is False:
  due=p["last_observed_at"]+p["minimum_wait_seconds"]
  if now<due:return out
  return c.result(queue="follow_up_only",due_at=due,stage=p["last_stage"],queue_key=f"{c.scope}:{c.obj}:{c.rev}",news_created=False,absence_proves_failure=False)
 if k=="K11" and exact(p,("official_ref","conditions_ref","discussion_snapshot_ref","discussion_count","groups","disjoint_group_proof_ref")) and c.authority() and c.bound_distinct([p["official_ref"],p["conditions_ref"],p["discussion_snapshot_ref"]]) and integer(p["discussion_count"],0,10**9) and p["discussion_count"]<=10 and isinstance(p["groups"],list) and 1<=len(p["groups"])<=100 and (p["disjoint_group_proof_ref"] is None or c.bound(p["disjoint_group_proof_ref"])):
  a=p["groups"]
  if not all(exact(x,("group_key","scope","eligibility_ref","count","count_ref")) and fixture(x["group_key"]) and scope(x["scope"]) and c.bound(x["eligibility_ref"]) and (x["count"] is None and x["count_ref"] is None or integer(x["count"],0,10**9) and c.bound(x["count_ref"])) for x in a) or len({(x["scope"],x["group_key"]) for x in a})!=len(a):return out
  counts=[x["count"] for x in a]
  aggregate=sum(counts) if all(x is not None for x in counts) and c.bound(p["disjoint_group_proof_ref"]) and len({x["count_ref"] for x in a})==len(a) else None
  return c.result(affected_groups=len(a),confirmed_count=aggregate,discussion_count=p["discussion_count"],audience_estimated=False,coverage="explicit_eligible_groups_only")
 if k=="K12" and exact(p,("period_start","period_end","events","max_items")) and integer(p["period_start"]) and integer(p["period_end"],1,now) and p["period_start"]<p["period_end"] and integer(p["max_items"],1,20) and isinstance(p["events"],list) and 1<=len(p["events"])<=500:
  a=p["events"]
  if not all(exact(x,("event_key","scope","revision","at","ref","state","reason","corrects_ref")) and fixture(x["event_key"]) and scope(x["scope"]) and integer(x["revision"],1,10**6) and integer(x["at"],p["period_start"],p["period_end"]) and c.bound(x["ref"]) and x["state"] in ("current","corrected","withdrawn","conflict") and x["reason"] in ("official_change","game_result","important_correction","rare_event") and (x["corrects_ref"] is None or c.bound(x["corrects_ref"])) for x in a):return out
  groups={}
  for x in a:groups.setdefault((x["scope"],x["event_key"]),[]).append(x)
  visible=[];excluded=Counter()
  for values in groups.values():
   revisions={}
   for x in values:
    if x["revision"] in revisions and revisions[x["revision"]]!=x:return dict(out,state="conflict")
    revisions[x["revision"]]=x
   latest=revisions[max(revisions)];excluded["older_revisions"]+=len(revisions)-1
   if latest["state"] in ("withdrawn","conflict"):excluded[latest["state"]]+=1;continue
   if latest["state"]=="corrected" and not any(x["ref"]==latest["corrects_ref"] and x["revision"]<latest["revision"] and x["at"]<=latest["at"] for x in revisions.values()):excluded["unbound_correction"]+=1;continue
   visible.append(latest)
  visible.sort(key=lambda x:(x["state"]!="corrected",-x["at"],x["scope"],x["event_key"]))
  excluded["limit"]+=max(0,len(visible)-p["max_items"])
  return c.result(items=visible[:p["max_items"]],unique_events=len(visible),excluded=dict(sorted(excluded.items())),period=[p["period_start"],p["period_end"]])
 if k=="K13" and exact(p,("rule_version","case_type","period_start","period_end","cases","complete")) and fixture(p["rule_version"]) and p["case_type"]=="appeal" and integer(p["period_start"]) and integer(p["period_end"],1,now) and p["period_start"]<p["period_end"] and type(p["complete"]) is bool and isinstance(p["cases"],list) and 1<=len(p["cases"])<=500:
  a=p["cases"]
  if not all(exact(x,("case_ref","scope","rule_version","at","state","ref")) and fixture(x["case_ref"]) and x["scope"]==c.scope and x["rule_version"]==p["rule_version"] and integer(x["at"],p["period_start"],p["period_end"]) and x["state"] in ("pending","withdrawn","upheld","changed","unknown") and c.bound(x["ref"]) for x in a) or not unique(a,"case_ref","ref"):return out
  counts=Counter(x["state"] for x in a);n=counts["upheld"]+counts["changed"]
  return c.result(counts={q:counts[q] for q in ("pending","withdrawn","upheld","changed","unknown")},completed_n=n,changed_fraction=rat(Fraction(counts["changed"],n)) if n else None,coverage_complete=p["complete"],all_administrators_inference=False)
 if k=="K14" and exact(p,("case_type","start","middle","end","before","after","coverage_complete")) and p["case_type"] in ("complaint","appeal","support") and windows(p) and p["coverage_complete"] is True and all(isinstance(p[q],list) and 3<=len(p[q])<=500 for q in ("before","after")):
  a,b=p["before"],p["after"]
  if not all(exact(x,("case_ref","scope","case_type","filed_at","response_at","response_kind","ref")) and fixture(x["case_ref"]) and x["scope"]==c.scope and x["case_type"]==p["case_type"] and integer(x["filed_at"],1,now) and in_window(x["filed_at"],q,p) and x["response_kind"] in ("substantive","autoack","open","unknown") and (x["response_at"] is None if x["response_kind"] in ("open","unknown") else integer(x["response_at"],x["filed_at"],now)) and c.bound(x["ref"]) for q in ("before","after") for x in p[q]) or not unique(a+b,"case_ref","ref"):return out
  summaries=[]
  for vals in (a,b):
   waits=[x["response_at"]-x["filed_at"] for x in vals if x["response_kind"]=="substantive"];counts=Counter(x["response_kind"] for x in vals)
   if len(waits)<3:return out
   summaries.append(dict(median_seconds=rat(med(waits)),p90_seconds=p90(waits),substantive_n=len(waits),open_n=counts["open"],autoack_n=counts["autoack"],unknown_n=counts["unknown"]))
  return c.result(before=summaries[0],after=summaries[1],method="nearest_rank_p90_and_exact_median",period=[p["start"],p["middle"],p["end"]],all_cases_inference=False)
 return out
