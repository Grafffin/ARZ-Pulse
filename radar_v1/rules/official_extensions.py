"""P38 F02/F04/F06–F14 typed official fixture extensions.
Current referenced evidence required, no live acquisition or causal inference.
"""
import re
from cases.brief.dependencies import digest
FIELDS={"mode","rule","scope","object_ref","revision","source_refs","authority_ref","payload","digest"}
MAX=4102444800
def _fixture(x):return isinstance(x,str) and re.fullmatch(r"fixture:[A-Za-z0-9._:-]{1,110}",x) is not None
def _scope(x):return isinstance(x,str) and re.fullmatch(r"(pc|mobile|global):[A-Za-z0-9._:-]{1,60}",x) is not None
def _int(x,lo=1,hi=MAX):return type(x) is int and lo<=x<=hi
def _text(x,n=200):return isinstance(x,str) and 0<len(x.strip())<=n
def _condition(x):return isinstance(x,dict) and set(x)=={"op","value"} and x["op"] in (">",">=","<","<=") and _int(x["value"],0,100000)
def _eligible(x,v):
 if v is None:return None
 return {">":v>x["value"],">=":v>=x["value"],"<":v<x["value"],"<=":v<=x["value"]}[x["op"]]
def _exact(x,keys):return isinstance(x,dict) and set(x)==set(keys)
def evaluate(row,*,now,current_refs):
 out=dict(rule=None,state="watch",reason="unsupported_or_incomplete",publication_ready=False,fixture_only=True)
 if not isinstance(row,dict) or set(row)!=FIELDS or row["mode"]!="synthetic" or row["digest"]!=digest({k:v for k,v in row.items() if k!="digest"}):return dict(out,state="blocked",reason="unbound_observation")
 if not _int(now) or not _scope(row["scope"]) or not _fixture(row["object_ref"]) or not _int(row["revision"],1,1_000_000) or not isinstance(row["source_refs"],list) or not row["source_refs"] or len(row["source_refs"])>20 or not all(_fixture(r) for r in row["source_refs"]) or not isinstance(current_refs,set) or not set(row["source_refs"])<=current_refs or not _fixture(row["authority_ref"]) or row["authority_ref"] not in current_refs:
  return dict(out,state="blocked",reason="scope_or_current_proof_missing")
 p=row["payload"];k=row["rule"];src=set(row["source_refs"])
 def result(**kw):return dict(out,rule=k,state="research",reason="typed_fixture_observation",source_refs=sorted(src),**kw)
 def bound(ref):return ref in src if isinstance(ref,str) else False
 if k=="F02" and _exact(p,("milestones",)) and isinstance(p["milestones"],list) and 1<=len(p["milestones"])<=20:
  dates=[]
  for m in p["milestones"]:
   if not _exact(m,("name","status","date","platform","source_ref")) or not _text(m["name"]) or m["status"] not in ("promise","target","exact_deadline") or m["platform"] not in ("pc","mobile","all") or not bound(m["source_ref"]):return out
   if row["scope"].split(":")[0] in ("pc","mobile") and m["platform"] not in (row["scope"].split(":")[0],"all"):return out
   if m["status"]=="exact_deadline" and not _int(m["date"]):return out
   if m["date"] is not None and not _int(m["date"]):return out
   dates.append(dict(m,reminder_key=digest([row["object_ref"],row["revision"],m["source_ref"],m["date"]]) if m["status"]=="exact_deadline" and m["date"]>now else None))
  return result(milestones=dates,execution_verified=False)
 if k=="F04" and _exact(p,("conditions","example_level","example_inactive_days")) and _exact(p["conditions"],("level","inactive_days")) and all(_condition(x) for x in p["conditions"].values()) and all(x is None or _int(x,0,100000) for x in (p["example_level"],p["example_inactive_days"])):
  v=[_eligible(p["conditions"]["level"],p["example_level"]),_eligible(p["conditions"]["inactive_days"],p["example_inactive_days"])]
  return result(eligible=False if False in v else True if all(x is True for x in v) else None,conditions=p["conditions"])
 if k=="F06" and _exact(p,("before","after","official_comment_ref")):
  a,b=p["before"],p["after"];keys=("variant","conditions_key","build","scope","value","at","source_ref")
  if all(_exact(x,keys) and _fixture(x["variant"]) and _fixture(x["conditions_key"]) and _fixture(x["build"]) and x["scope"]==row["scope"] and _int(x["at"],1,now) and type(x["value"]) is int and bound(x["source_ref"]) for x in (a,b)) and a["at"]<b["at"] and a["variant"]==b["variant"] and a["conditions_key"]==b["conditions_key"] and a["value"]!=b["value"] and (p["official_comment_ref"] is None or bound(p["official_comment_ref"])):
   return result(before=a["value"],after=b["value"],before_build=a["build"],after_build=b["build"],hidden_nerf_verified=False,official_comment_ref=p["official_comment_ref"])
 if k=="F07" and _exact(p,("other_project","analogy_ref","arizona_relation_ref")) and _fixture(p["other_project"]) and p["other_project"]!="fixture:arizona" and bound(p["analogy_ref"]) and (p["arizona_relation_ref"] is None or bound(p["arizona_relation_ref"])):
  return result(state_detail="reference_analogy_only",arizona_implementation_verified=False)
 if k=="F08" and _exact(p,("reward_kind","valid_until","platform","limit","official_method","release_state")) and p["reward_kind"] in ("promo","gift","bonus") and _int(p["valid_until"]) and p["platform"] in ("pc","mobile","all") and _int(p["limit"],1,100000) and _text(p["official_method"]) and not re.search(r"https?://|www\.",p["official_method"],re.I) and (row["scope"].split(":")[0]=="global" or p["platform"] in (row["scope"].split(":")[0],"all")) and p["release_state"] in ("announced","issued_reported") and p["valid_until"]>now:
  return result(release_state=p["release_state"],valid_until=p["valid_until"],platform=p["platform"],limit=p["limit"],official_method=p["official_method"],receipt_verified=False)
 if k=="F09" and _exact(p,("old_end","new_end","initial_ref","correction_ref","timezone_offset_min","region")) and _int(p["old_end"]) and _int(p["new_end"]) and p["old_end"]!=p["new_end"] and bound(p["initial_ref"]) and bound(p["correction_ref"]) and p["initial_ref"]!=p["correction_ref"] and _int(p["timezone_offset_min"],-720,840) and p["region"]==row["scope"]:
  return result(previous_deadline=p["old_end"],current_deadline=p["new_end"],old_reminder_invalidated=True,reminder_key=digest([row["object_ref"],row["revision"],p["new_end"]]) if p["new_end"]>now else None)
 if k=="F10" and _exact(p,("promised","observations","correction_ref","conditions_key")) and type(p["promised"]) is int and _fixture(p["conditions_key"]) and isinstance(p["observations"],list) and len(p["observations"])<=20 and (p["correction_ref"] is None or bound(p["correction_ref"])):
  if not all(_exact(x,("value","conditions_key","origin","source_ref")) and type(x["value"]) is int and _fixture(x["conditions_key"]) and _fixture(x["origin"]) and bound(x["source_ref"]) for x in p["observations"]):return out
  obs=[x for x in p["observations"] if _exact(x,("value","conditions_key","origin","source_ref")) and type(x["value"]) is int and x["conditions_key"]==p["conditions_key"] and _fixture(x["origin"]) and bound(x["source_ref"])]
  dif=[x for x in obs if x["value"]!=p["promised"]]
  if (len({x["origin"] for x in dif})>=2 and len({x["source_ref"] for x in dif})>=2) or dif and bound(p["correction_ref"]):
   return result(promised=p["promised"],observed_values=sorted({x["value"] for x in dif}),independent_groups=len({x["origin"] for x in dif}),reason_detail="disagreement_not_causal")
 if k=="F11" and _exact(p,("before_build","after_build","patch_ref","result_checks")) and _fixture(p["before_build"]) and _fixture(p["after_build"]) and p["before_build"]!=p["after_build"] and bound(p["patch_ref"]) and isinstance(p["result_checks"],list) and len(p["result_checks"])<=20:
  if not all(_exact(x,("build","origin","state","source_ref")) and _fixture(x["build"]) and _fixture(x["origin"]) and x["state"] in ("fixed_observed","issue_observed") and bound(x["source_ref"]) for x in p["result_checks"]):return out
  checks=[x for x in p["result_checks"] if _exact(x,("build","origin","state","source_ref")) and x["build"]==p["after_build"] and _fixture(x["origin"]) and x["state"] in ("fixed_observed","issue_observed") and bound(x["source_ref"])]
  good={x["origin"] for x in checks if x["state"]=="fixed_observed"};bad={x["origin"] for x in checks if x["state"]=="issue_observed"}
  return result(patch_claim="announced_fix",result_state="conflicting_observations" if good and bad else "fixture_result_observed" if len(good)>=2 and len({x["source_ref"] for x in checks if x["state"]=="fixed_observed"})>=2 else "not_independently_established",verified_live=False)
 if k=="F12" and _exact(p,("end","starting_points","daily_min","daily_max","daily_cap","points_per_level","timezone_offset_min")) and _int(p["end"]) and p["end"]>now and all(_int(p[x],0,10**9) for x in ("starting_points","daily_min","daily_max","daily_cap")) and 0<=p["daily_min"]<=p["daily_max"]<=p["daily_cap"] and _int(p["points_per_level"],1,10**9) and _int(p["timezone_offset_min"],-720,840):
  # Full remaining local days only, exclude partial-day assumptions.
  z=p["timezone_offset_min"]*60;first=(now+z+86399)//86400;last=(p["end"]+z)//86400;days=max(0,last-first)
  lo=(p["starting_points"]+days*p["daily_min"])//p["points_per_level"];hi=(p["starting_points"]+days*p["daily_max"])//p["points_per_level"]
  return result(full_remaining_days=days,low_level=lo,high_level=hi,assumptions="full local calendar days; not guaranteed")
 if k=="F13" and _exact(p,("end","timezone_offset_min","eligibility_confirmed","latest_revision","source_complete")) and _int(p["end"]) and _int(p["timezone_offset_min"],-720,840) and p["eligibility_confirmed"] is True and p["source_complete"] is True and p["latest_revision"]==row["revision"] and 0<p["end"]-now<=86400:
  return result(deadline=p["end"],reminder_key=digest([row["object_ref"],row["revision"],p["end"]]),expires_at=p["end"])
 if k=="F14" and _exact(p,("authorized","video_ref","question","answer","start_ms","end_ms","duration_ms","modality","answer_role")) and p["authorized"] is True and bound(p["video_ref"]) and _text(p["question"],400) and _text(p["answer"],400) and all(_int(p[x],0,10**9) for x in ("start_ms","end_ms","duration_ms")) and 0<=p["start_ms"]<p["end_ms"]<=p["duration_ms"] and p["modality"] in ("statement","plan","promise") and p["answer_role"]=="official_speaker":
  return result(question=p["question"],attributed_answer=p["answer"],modality=p["modality"],time_range=[p["start_ms"],p["end_ms"]],execution_verified=False)
 return out
