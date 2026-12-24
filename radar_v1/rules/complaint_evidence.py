"""P38 typed fixture complaint episodes, A01–A16 (no personal identity lookup).

All references are fictional, explicit case/measure keys; no nickname join.
A typed event does not become an adjudicated fact merely by having an amount,
date or author role. Real forum data uses read-only readiness, not this policy.
"""
from collections import defaultdict
from statistics import median
import re
from cases.brief.dependencies import digest
from cases.decisions.rule_applicability import compare as compare_rule

FIELDS={"mode","scope","case_ref","measure_ref","revision","subject_ref","actor_ref","role","kind","at","source_ref","authority_ref","payload","digest"}
FIELDS_BY_KIND={
 "allegation":{"sanction_kind","duration","unit","reason","rule_id","rule_version","occurred_at","item_refs"},
 "decision":{"outcome","scope","reason","previous_ref"},
 "duration_changed":{"before","after","before_unit","after_unit","original_ref","effective_from"},
 "item_decisions":{"items"},
 "review_pending":{"deadline"},
 "listing":{"status","original_id","reply_id","availability","prefix_outcome"},
 "related_case":{"target_case","relation","target_subject","target_measure","target_scope"},
 "incident":{"incident_ref"},
 "staff_action":{"staff_subject","measure","reason"},
 "compensation_announced":{"amount","currency","recipient"},
 "compensation_received":{"amount","currency","recipient","announcement_ref"},
 "error_ack":{"reason"},"revoked":{"reason","original_ref"},
}
OUTCOMES={"accepted","rejected","partial","upheld","changed","revoked"}
DUR_UNITS={"minutes","hours","days"}
MAX_TIME=4102444800
def _int(x,lo=1,hi=MAX_TIME):return type(x) is int and lo<=x<=hi
def _fixture(x):return isinstance(x,str) and re.fullmatch(r"fixture:[A-Za-z0-9._:-]{1,110}",x) is not None
def _scope(x):return isinstance(x,str) and re.fullmatch(r"(pc|mobile):[A-Za-z0-9._:-]{1,60}",x) is not None
def _text(x,n=160):return isinstance(x,str) and 0<len(x.strip())<=n and x==x.strip()
def _nullable_text(x):return x is None or _text(x)
def _valid(r,now):
 if not isinstance(r,dict) or set(r)!=FIELDS or r["mode"]!="synthetic" or r["digest"]!=digest({k:v for k,v in r.items() if k!="digest"}):raise ValueError("unbound_complaint_observation")
 if not (_scope(r["scope"]) and all(_fixture(r[k]) for k in ("case_ref","measure_ref","subject_ref","actor_ref","source_ref")) and _int(r["revision"],1,1_000_000) and _int(r["at"],1,now) and (r["authority_ref"] is None or _fixture(r["authority_ref"])) and r["role"] in ("applicant","decision_author","listing","participant") and r["kind"] in FIELDS_BY_KIND):return False
 p=r["payload"];k=r["kind"]
 if not isinstance(p,dict) or set(p)!=FIELDS_BY_KIND[k]:return False
 if k=="allegation":return r["role"]=="applicant" and p["sanction_kind"] in ("ban","mute","jail","warn","unknown") and (p["duration"] is None and p["unit"] is None or _int(p["duration"],1,999999) and p["unit"] in DUR_UNITS) and _nullable_text(p["reason"]) and (p["rule_id"] is None or isinstance(p["rule_id"],str) and re.fullmatch(r"[1-9][0-9]{0,2}(?:\.[0-9]{1,3}){1,3}",p["rule_id"])) and (p["rule_version"] is None or _fixture(p["rule_version"])) and (p["occurred_at"] is None or _int(p["occurred_at"],1,r["at"])) and isinstance(p["item_refs"],list) and len(p["item_refs"])<=20 and all(_fixture(x) for x in p["item_refs"]) and len(set(p["item_refs"]))==len(p["item_refs"])
 if k=="decision":return r["role"]=="decision_author" and p["outcome"] in OUTCOMES and p["scope"] in ("complaint","sanction") and _nullable_text(p["reason"]) and (p["previous_ref"] is None or _fixture(p["previous_ref"]))
 if k=="duration_changed":return r["role"]=="decision_author" and _int(p["before"],1,999999) and _int(p["after"],1,999999) and p["before_unit"] in DUR_UNITS and p["after_unit"] in DUR_UNITS and _fixture(p["original_ref"]) and (p["effective_from"] is None or _int(p["effective_from"],1,r["at"]))
 if k=="item_decisions":return r["role"]=="decision_author" and isinstance(p["items"],list) and 1<=len(p["items"])<=20 and all(isinstance(x,dict) and set(x)=={"item_ref","outcome"} and _fixture(x["item_ref"]) and x["outcome"] in ("accepted","rejected","pending") for x in p["items"])
 if k=="review_pending":return r["role"]=="decision_author" and (p["deadline"] is None or _int(p["deadline"]))
 if k=="listing":return r["role"]=="listing" and p["status"] in ("open","closed","unknown") and (p["original_id"] is None or _fixture(p["original_id"])) and (p["reply_id"] is None or _fixture(p["reply_id"])) and p["availability"] in ("not_observed","access_denied","deleted_explicit","observed") and p["prefix_outcome"] in ("accepted","rejected","unknown")
 if k=="related_case":return all(_fixture(p[k]) for k in ("target_case","target_subject","target_measure")) and _scope(p["target_scope"]) and p["relation"] in ("repeat","counterclaim")
 if k=="incident":return _fixture(p["incident_ref"])
 if k=="staff_action":return r["role"]=="decision_author" and _fixture(p["staff_subject"]) and _text(p["measure"]) and _nullable_text(p["reason"])
 if k in ("compensation_announced","compensation_received"):return (k!="compensation_announced" or r["role"]=="decision_author") and (k!="compensation_received" or r["role"] in ("applicant","participant","decision_author")) and _int(p["amount"],1,10**18) and p["currency"] in ("SA$","VC$","AZ") and _fixture(p["recipient"]) and (k=="compensation_announced" or _fixture(p["announcement_ref"]))
 if k=="error_ack":return r["role"]=="decision_author" and _text(p["reason"])
 if k=="revoked":return r["role"]=="decision_author" and _text(p["reason"]) and _fixture(p["original_ref"])
 return False

def complaint_policy(rows,*,now,rule_events=None,rule_versions=(),current_tokens=None,baseline=None):
 if not isinstance(rows,list) or len(rows)>500 or not _int(now):raise ValueError("bounded_complaint_fixture")
 groups=defaultdict(list);invalid=0
 for r in rows:
  if not _valid(r,now):invalid+=1;continue
  groups[(r["scope"],r["case_ref"],r["measure_ref"])].append(r)
 cards=[]
 for (scope,case,measure),items in sorted(groups.items()):
  byrev=defaultdict(list)
  for r in items:byrev[r["revision"]].append(r)
  conflict=any(any(x!=v[0] for x in v) for v in byrev.values())
  history=[byrev[k][0] for k in sorted(byrev)]
  if len({r["source_ref"] for r in history})!=len(history) or any(a["at"]>b["at"] for a,b in zip(history,history[1:])):conflict=True
  if len({r["subject_ref"] for r in history})!=1:conflict=True
  subject=history[0]["subject_ref"];by=defaultdict(list)
  for r in history:by[r["kind"]].append(r)
  events=[];reasons=[]
  def add(code,refs,**details):events.append(dict(rule=code,source_refs=sorted(set(refs)),**details,publication_ready=False))
  original=by["allegation"][-1] if by["allegation"] else None
  if original and original["payload"]["sanction_kind"]=="ban" and not conflict:
   add("A01",[original["source_ref"]],state="attributed_allegation",duration=original["payload"]["duration"],unit=original["payload"]["unit"])
  decisions=[r for r in by["decision"] if r["authority_ref"] is not None]
  verdicts={};superseded=[]
  for r in decisions:
   p=r["payload"];verdict=verdicts.get(p["scope"])
   if verdict and p["outcome"]!=verdict["payload"]["outcome"]:
    if p["previous_ref"]!=verdict["source_ref"]:
     conflict=True;reasons.append("decision_without_exact_replacement")
    else:
     superseded.append(verdict["source_ref"])
     if {p["outcome"],verdict["payload"]["outcome"]}=={"accepted","rejected"}:
      add("A04",[verdict["source_ref"],r["source_ref"]],state="fixture_reversal",old=verdict["payload"]["outcome"],new=p["outcome"])
   verdicts[p["scope"]]=r
  verdict=verdicts.get("sanction") or verdicts.get("complaint")
  if by["listing"] and verdicts.get("complaint"):
   listing=by["listing"][-1]["payload"];v=verdicts["complaint"]
   if listing["reply_id"]==v["source_ref"] and listing["prefix_outcome"] in ("accepted","rejected") and v["payload"]["outcome"] in ("accepted","rejected") and listing["prefix_outcome"]!=v["payload"]["outcome"]:
    conflict=True;reasons.append("prefix_mismatch")
  if original and verdict and verdict["payload"]["reason"] and original["payload"]["reason"] and verdict["payload"]["reason"]!=original["payload"]["reason"]:
   add("A03",[original["source_ref"],verdict["source_ref"]],state="attributed_reason_difference",claimed=original["payload"]["reason"],response=verdict["payload"]["reason"],fairness_verified=False)
  if original and rule_events and (scope,case,measure) in rule_events:
   e=rule_events[(scope,case,measure)]
   op=original["payload"]
   if e.get("rule_id")==op["rule_id"] and e.get("kind")==op["sanction_kind"] and e.get("duration_value")==op["duration"] and e.get("duration_unit")==op["unit"] and e.get("case_ref")==case and e.get("subject_ref")==subject and e.get("server_key")==scope and e.get("world")==scope.split(":")[0]+":world" and e.get("occurred_at")==op["occurred_at"]:
    comp=compare_rule(e,list(rule_versions),current_tokens or {})
    if op["rule_version"] and comp["version"] and op["rule_version"]!=comp["version"]:
     comp=dict(comp,comparison="unclear",reason="rule_version_reference_mismatch",applied_relation=None)
    if comp["comparison"] in ("apparent_discrepancy","unclear"):
     add("A02",[original["source_ref"],*comp["source_refs"]],state=comp["comparison"],ordinary_relation=comp["ordinary_relation"],applied_relation=comp["applied_relation"],reason=comp["reason"],violation_verified=False)
  for r in by["error_ack"]:
   if r["authority_ref"]:
    fixed=[x for x in by["revoked"] if x["authority_ref"] and original and x["payload"]["original_ref"]==original["source_ref"] and x["at"]>=r["at"]]
    add("A05",[r["source_ref"]]+[x["source_ref"] for x in fixed],state="error_acknowledged_fixture",execution_verified=False,revocation_statement=bool(fixed))
  for r in by["revoked"]:
   if original and r["authority_ref"] and r["payload"]["original_ref"]==original["source_ref"] and original["at"]<=r["at"]:
    add("A06",[original["source_ref"],r["source_ref"]],state="revocation_statement_fixture",reason=r["payload"]["reason"],execution_verified=False)
  for r in by["duration_changed"]:
   p=r["payload"];o=original["payload"] if original else {}
   seconds={"minutes":60,"hours":3600,"days":86400}
   if original and r["authority_ref"] and p["original_ref"]==original["source_ref"] and p["before"]==o.get("duration") and p["before_unit"]==o.get("unit") and original["at"]<=r["at"] and p["before"]*seconds[p["before_unit"]]!=p["after"]*seconds[p["after_unit"]]:
    start=p["effective_from"] if p["effective_from"]==o.get("occurred_at") else None
    add("A07",[original["source_ref"],r["source_ref"]],state="duration_changed_fixture",before=p["before"],before_unit=p["before_unit"],after=p["after"],after_unit=p["after_unit"],new_end=start+p["after"]*seconds[p["after_unit"]] if start else None,revoked=False)
  for r in by["item_decisions"]:
   d=r["payload"]["items"]
   if original and r["authority_ref"] and len({x["item_ref"] for x in d})==len(d) and {x["item_ref"] for x in d}<=set(original["payload"]["item_refs"]) and {x["outcome"] for x in d}>={"accepted","rejected"}:
    add("A08",[r["source_ref"]],state="separate_item_decisions",items=d,overall_outcome=None)
  if by["review_pending"]:
   p=by["review_pending"][-1];done=any(r["at"]>p["at"] for r in decisions)
   if not done:add("A10",[p["source_ref"]],state="deadline_passed_observed_no_decision" if p["payload"]["deadline"] is not None and now>p["payload"]["deadline"] else "waiting_review",deadline=p["payload"]["deadline"])
  for r in by["related_case"]:
   p=r["payload"];target=(p["target_scope"],p["target_case"],p["target_measure"])
   if target in groups and target!=(scope,case,measure) and p["target_scope"]==scope and any(t["subject_ref"]==p["target_subject"] for t in groups[target]) and (p["relation"]!="counterclaim" or p["target_subject"]!=subject):
    add("A11",[r["source_ref"]],state="related_distinct_case",target_case=p["target_case"],target_measure=p["target_measure"],relation=p["relation"],merge_allowed=False)
  if by["listing"]:
   r=by["listing"][-1];p=r["payload"]
   if p["status"]=="closed" and (not any(x["source_ref"]==p["reply_id"] for x in by["decision"]) or p["availability"]!="observed"):
    add("A12",[r["source_ref"]],state="closed_reply_not_established",availability=p["availability"],
        target_post=p["reply_id"],original_id=p["original_id"],action="verify_exact_post" if p["reply_id"] else "resolve_post_id",overall_outcome=None)
  for r in by["staff_action"]:
   p=r["payload"]
   if r["authority_ref"] and p["staff_subject"]!=subject:
    add("A15",[r["source_ref"]],state="staff_measure_fixture",staff_subject=p["staff_subject"],measure=p["measure"],affected_subject=subject,sanction_outcome_inferred=False)
  for r in by["compensation_announced"]:
   p=r["payload"]
   if not r["authority_ref"] or p["recipient"]!=subject:continue
   receipts=[x for x in by["compensation_received"] if x["payload"]["announcement_ref"]==r["source_ref"] and x["payload"]["recipient"]==subject and x["payload"]["amount"]==p["amount"] and x["payload"]["currency"]==p["currency"] and x["at"]>=r["at"]]
   received=any(x["authority_ref"] and x["role"]=="decision_author" for x in receipts)
   add("A16",[r["source_ref"]]+[x["source_ref"] for x in receipts],state="receipt_statement_fixture" if received else "promised_only",amount=p["amount"] if received else None,currency=p["currency"] if received else None,execution_verified=False)
  if conflict:
   # Conflicting same-scope/current observations override all outcome claims.
   events=[e for e in events if e["rule"] in ("A01","A02","A12")]
   add("A09",[r["source_ref"] for r in history],state="conflict_review",reasons=sorted(set(reasons)),overall_outcome=None)
   verdict=None;verdicts={}
  cards.append(dict(scope=scope,case_ref=case,measure_ref=measure,subject_ref=subject,events=events,state="conflict_review" if conflict else "research",
                    current_outcome=verdict["payload"]["outcome"] if verdict and not conflict and len(verdicts)==1 else None,scope_of_outcome=verdict["payload"]["scope"] if verdict and not conflict and len(verdicts)==1 else None,
                    current_outcomes={k:v["payload"]["outcome"] for k,v in sorted(verdicts.items())} if not conflict else {},
                    superseded_refs=superseded if not conflict else [],confirmed_sanction_fixture=bool(verdicts.get("sanction") and verdicts["sanction"]["payload"]["outcome"] in ("upheld","changed") and not conflict),
                    incident_refs=sorted({r["payload"]["incident_ref"] for r in by["incident"]}),original_rule=original["payload"]["rule_id"] if original else None,original_rule_version=original["payload"]["rule_version"] if original else None,original_at=original["at"] if original else None,
                    fixture_only=True,publication_ready=False))
 # A13 one expressly linked incident; distinct case keys and per-case outcomes.
 incidents=[]
 for scope,incident in sorted({(c["scope"],i) for c in cards for i in c["incident_refs"]}):
  group=[c for c in cards if c["scope"]==scope and incident in c["incident_refs"] and c["state"]!="conflict_review"]
  unique={c["case_ref"] for c in group};subjects={c["subject_ref"] for c in group}
  if len(unique)>=2 and len(subjects)>=2:
   qualified={c["case_ref"] for c in group if c["confirmed_sanction_fixture"]}
   incidents.append(dict(rule="A13",scope=scope,incident_ref=incident,unique_cases=len(unique),confirmed_fixture_cases=len(qualified),unresolved_cases=len(unique-qualified),mass_sanction_verified=False))
 # A14 explicit baseline count series per rule/version/scope (fixture only).
 surges=[]
 if baseline is not None:
  if not isinstance(baseline,dict) or set(baseline)!={"scope","rule_id","rule_version","window_seconds","counts","mode","digest"} or baseline["mode"]!="synthetic" or baseline["digest"]!=digest({k:v for k,v in baseline.items() if k!="digest"}):raise ValueError("unbound_baseline")
  if _int(baseline["window_seconds"],60,86400) and isinstance(baseline["counts"],list) and 20<=len(baseline["counts"])<=100 and all(_int(x,0,10000) for x in baseline["counts"]):
   xs={c["case_ref"] for c in cards if c["state"]!="conflict_review" and c["scope"]==baseline["scope"] and c["original_rule"]==baseline["rule_id"] and c["original_rule_version"]==baseline["rule_version"] and c["original_at"] is not None and now-baseline["window_seconds"]<=c["original_at"]<=now}
   usual=median(baseline["counts"])
   if len(xs)>=3 and len(xs)>=max(usual*2,usual+2):surges.append(dict(rule="A14",scope=baseline["scope"],observed_complaints=len(xs),baseline_n=len(baseline["counts"]),baseline_median=usual,window_seconds=baseline["window_seconds"],mass_sanction_verified=False))
 return dict(cards=cards,incident_summaries=incidents,surges=surges,invalid_rows=invalid,fixture_only=True,publication_ready=False)
