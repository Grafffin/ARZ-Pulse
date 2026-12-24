"""P38 J05–J10; public game-content fixtures only, no media downloads or identity joins."""
import re
from radar_v1.rules.fixture_contract import base,exact,fixture,integer
def content_hash(v):return isinstance(v,str) and re.fullmatch(r"[a-f0-9]{64}",v) is not None
def evaluate(row,*,now,current_refs):
 out,c=base(row,now,current_refs)
 if c is None:return out
 k,p=c.rule,c.payload
 if k=="J05" and exact(p,("author_channel","channel_ref","old_game_ref","last_prior_at","return_plan_ref","plan_at","new_recording","episode_relation")) and fixture(p["author_channel"]) and c.bound_distinct([p["channel_ref"],p["old_game_ref"],p["return_plan_ref"]]) and integer(p["last_prior_at"],1,now) and integer(p["plan_at"],p["last_prior_at"]+1,now) and p["episode_relation"] in ("new_game_recording","unconfirmed"):
  r=p["new_recording"]
  if r is None:return c.result(return_state="announced_plan",live_return_verified=False)
  if not exact(r,("ref","scope","channel","recorded_at","published_at","episode_hash","prior_hash","freshness_ref")) or r["scope"]!=c.scope or r["channel"]!=p["author_channel"] or not integer(r["recorded_at"],p["plan_at"],now) or not integer(r["published_at"],r["recorded_at"],now) or not content_hash(r["episode_hash"]) or not content_hash(r["prior_hash"]) or r["episode_hash"]==r["prior_hash"] or p["episode_relation"]!="new_game_recording" or not c.bound_distinct([p["old_game_ref"],p["return_plan_ref"],r["ref"],r["freshness_ref"]]):return out
  return c.result(return_state="fixture_new_recording_observed",recorded_at=r["recorded_at"],recording_ref=r["ref"],live_return_verified=False,real_identity_inferred=False)
 if k=="J06" and exact(p,("poll_ref","channel_ref","question","snapshot_at","sample_kind","total_votes","options","multiple_choice")) and c.bound_distinct([p["poll_ref"],p["channel_ref"]]) and isinstance(p["question"],str) and 1<=len(p["question"].strip())<=200 and integer(p["snapshot_at"],1,now) and p["sample_kind"]=="channel_respondents" and integer(p["total_votes"],1,10**9) and type(p["multiple_choice"]) is bool and isinstance(p["options"],list) and 2<=len(p["options"])<=30:
  a=p["options"]
  if not all(exact(x,("option_ref","votes")) and fixture(x["option_ref"]) and integer(x["votes"],0,p["total_votes"]) for x in a) or len({x["option_ref"] for x in a})!=len(a):return out
  total=sum(x["votes"] for x in a)
  if not p["multiple_choice"] and total!=p["total_votes"] or p["multiple_choice"] and total<p["total_votes"]:return out
  return c.result(sample="channel_respondents_only",snapshot_at=p["snapshot_at"],total_votes=p["total_votes"],options=[dict(option_ref=x["option_ref"],votes=x["votes"],share_fraction=[x["votes"],p["total_votes"]]) for x in a],multiple_choice=p["multiple_choice"],all_players_inference=False)
 if k=="J07" and exact(p,("old","reposted","match_ref","freshness_claim_ref")) and c.bound_distinct([p["match_ref"],p["freshness_claim_ref"]]):
  a,b=p["old"],p["reposted"];keys=("scope","episode","build","content_hash","published_at","ref")
  if not all(exact(x,keys) and x["scope"]==c.scope and fixture(x["episode"]) and fixture(x["build"]) and content_hash(x["content_hash"]) and integer(x["published_at"],1,now) and c.bound(x["ref"]) for x in (a,b)) or any(a[q]!=b[q] for q in ("episode","build","content_hash")) or a["published_at"]>=b["published_at"] or not c.bound_distinct([a["ref"],b["ref"],p["match_ref"],p["freshness_claim_ref"]]):return out
  return c.result(reuse="exact_episode_reuse",original_published_at=a["published_at"],repost_published_at=b["published_at"],original_ref=a["ref"],repost_ref=b["ref"],new_story_required=False)
 if k=="J08" and exact(p,("decision_ref","decision_at","positions","decision_state")) and c.authority() and c.bound(p["decision_ref"]) and integer(p["decision_at"],1,now) and p["decision_state"] in ("issued","appealed","corrected") and isinstance(p["positions"],list) and len(p["positions"])==2:
  a=p["positions"]
  if not all(exact(x,("position","statement_ref","evidence_refs","answer_state","answer_ref","at")) and x["position"] in ("supports_decision","disputes_decision") and c.bound(x["statement_ref"]) and integer(x["at"],p["decision_at"],now) and isinstance(x["evidence_refs"],list) and 1<=len(x["evidence_refs"])<=20 and c.bound_distinct(x["evidence_refs"]) and x["answer_state"] in ("not_observed","answered") and (x["answer_ref"] is None if x["answer_state"]=="not_observed" else c.bound(x["answer_ref"]) and x["answer_ref"]!=x["statement_ref"]) for x in a) or {x["position"] for x in a}!={"supports_decision","disputes_decision"} or not c.bound_distinct([p["decision_ref"],a[0]["statement_ref"],a[1]["statement_ref"]]):return out
  return c.result(positions=sorted(a,key=lambda x:x["position"]),decision_state=p["decision_state"],fact_dispute_resolved=False,harassment_endorsed=False)
 if k=="J09" and exact(p,("tip_ref","submitted_at","permission_state","permission_ref","original_ref","origin_check_ref","origin_state","official_claim")) and c.bound(p["tip_ref"]) and integer(p["submitted_at"],1,now) and p["permission_state"] in ("unknown","denied","explicit_fixture_permission") and p["origin_state"] in ("unknown","independent_original_confirmed") and p["official_claim"] is False:
  if p["permission_state"]!="explicit_fixture_permission":
   if p["permission_ref"] is not None and not c.bound(p["permission_ref"]):return out
   return c.result(tip_state="permission_required" if p["permission_state"]=="unknown" else "do_not_use",material_use_allowed=False)
  if not c.bound_distinct([p["tip_ref"],p["permission_ref"]]):return out
  if p["origin_state"]!="independent_original_confirmed":return c.result(tip_state="origin_unverified",material_use_allowed=False)
  if not c.bound_distinct([p["tip_ref"],p["permission_ref"],p["original_ref"],p["origin_check_ref"]]):return out
  return c.result(tip_state="fixture_origin_verified",material_use_allowed=True,publication_ready_override=False,official_authority_verified=False)
 if k=="J10" and exact(p,("original","copies","window_start","window_end","prior_copy_count")) and integer(p["window_start"]) and integer(p["window_end"],1,now) and p["window_start"]<p["window_end"] and integer(p["prior_copy_count"],0,500) and isinstance(p["copies"],list) and 1<=len(p["copies"])<=500:
  a=p["original"];keys=("message_ref","channel_ref","scope","content_hash","published_at","ref")
  if not exact(a,keys) or not all(fixture(a[q]) for q in ("message_ref","channel_ref")) or a["scope"]!=c.scope or not content_hash(a["content_hash"]) or not integer(a["published_at"],1,p["window_end"]) or not c.bound(a["ref"]):return out
  rows=p["copies"];ck=keys+("parent_message_ref","new_fact_count")
  if not all(exact(x,ck) and all(fixture(x[q]) for q in ("message_ref","channel_ref","parent_message_ref")) and x["scope"]==a["scope"] and x["content_hash"]==a["content_hash"] and integer(x["published_at"],p["window_start"],p["window_end"]) and c.bound(x["ref"]) and type(x["new_fact_count"]) is int and x["new_fact_count"]==0 for x in rows):return out
  indexed={a["message_ref"]:a};refs_seen={a["ref"]}
  for x in sorted(rows,key=lambda y:(y["published_at"],y["message_ref"])):
   if x["message_ref"] in indexed:
    if x==indexed[x["message_ref"]]:continue
    return dict(out,state="conflict")
   prev=indexed.get(x["parent_message_ref"])
   if prev is None or prev["published_at"]>=x["published_at"] or x["ref"] in refs_seen:return out
   indexed[x["message_ref"]]=x;refs_seen.add(x["ref"])
  n=len(indexed)-1
  if n<=p["prior_copy_count"]:return out
  return c.result(copy_count=n,prior_copy_count=p["prior_copy_count"],new_copies=n-p["prior_copy_count"],channel_count=len({x["channel_ref"] for x in indexed.values()}),new_story_created=False,independent_confirmation_added=False)
 return out
