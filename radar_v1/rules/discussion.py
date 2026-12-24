"""J02–J04 stricter fixture review, never live-media acquisition or identity inference."""
import re
from collections import Counter
from cases.brief.dependencies import digest
from events.relations import editorial_relation
from radar_v1.rules.video import video_pointer
from signals.aggregate import choose_revisions,revision_key
from signals.early import early_triage
from signals.calibration import calibrate

def _sealed(x,fields):
 return isinstance(x,dict) and set(x)==fields and x.get("mode")=="synthetic" and x.get("digest")==digest({k:v for k,v in x.items() if k!="digest"})

STATEMENT={"mode","video_ref","content_token","before_start_ms","after_end_ms","modality","statement","speaker_role","role_ref","digest"}
CLAIM={"mode","source_ref","evidence_ref","episode_id","subject_object","field","value","negated","digest"}

def episode_review(source,target,observation,*,now,episode,context):
 out=video_pointer(source,target,observation,now=now,episode=episode)
 out["rule"]=None;out["attributed_statement"]=None
 if out["state"]!="fixture_episode_pointer":return out
 if not _sealed(context,STATEMENT) or context["video_ref"]!=observation["source"] or context["content_token"]!=episode["content_token"]:
  out["reason"]="context_unbound";return out
 if not all(type(context[k]) is int for k in ("before_start_ms","after_end_ms")) or not 0<=context["before_start_ms"]<episode["start_ms"]<episode["end_ms"]<context["after_end_ms"]<=episode["duration_ms"]:
  out["reason"]="missing_before_after_context";return out
 if context["modality"] not in ("statement","joke","uncertain") or not isinstance(context["statement"],str) or not 1<=len(context["statement"])<=400:
  out["reason"]="invalid_statement";return out
 if context["modality"]!="statement":
  out["reason"]="joke_or_uncertain_not_literal";return out
 if (context["speaker_role"] not in ("commentator","official_speaker","participant") or context["role_ref"]!=episode["role_ref"] or context["speaker_role"]!=episode["role"]
     or context["role_ref"] not in source["signal"]["evidence_refs"] or out["speaker_role"] is None):
  out["reason"]="speaker_role_unproved";return out
 out["rule"]="J02";out["attributed_statement"]=dict(text=context["statement"],role=context["speaker_role"],role_ref=context["role_ref"],content_token=context["content_token"],modality="fixture_reported_statement",authority_verified=False)
 out["reason"]="fixture_attributed_with_context";return out

def correction_review(source,target,observation,*,now,proof,old_claim,new_claim):
 r=editorial_relation(source,target,observation,now=now,proof=proof)
 result=dict(rule=None,state="watch",reason=r["reason"],relation=r.get("relation"),old_value=None,new_value=None,claim_verified=False,publication_ready=False)
 if r["status"]!="linked" or not r.get("relation") or r["relation"]["kind"]!="corrects":return result
 if not _sealed(old_claim,CLAIM) or not _sealed(new_claim,CLAIM):
  return dict(result,reason="unbound_claim")
 for claim,record,ref in ((old_claim,target,observation["target"]),(new_claim,source,observation["source"])):
  if claim["source_ref"]!=ref or claim["evidence_ref"] not in record["signal"]["evidence_refs"] or claim["episode_id"]!=r["relation"]["episode"] or not isinstance(claim["subject_object"],str) or not claim["subject_object"].startswith("fixture:") or not isinstance(claim["field"],str) or not re.fullmatch(r"[a-z_]{1,60}",claim["field"]) or type(claim["negated"]) is not bool:
   return dict(result,reason="claim_scope_or_revision")
  if type(claim["value"]) not in (int,str) or isinstance(claim["value"],str) and len(claim["value"])>200:return dict(result,reason="claim_value_invalid")
 if any(old_claim[k]!=new_claim[k] for k in ("episode_id","subject_object","field")) or type(old_claim["value"])!=type(new_claim["value"]):
  return dict(result,reason="different_claim")
 if (old_claim["value"],old_claim["negated"])==(new_claim["value"],new_claim["negated"]):
  return dict(result,reason="no_observed_change")
 return dict(result,rule="J03",state="correction_candidate",reason="exact_reported_claim_change",
             old_value={"value":old_claim["value"],"negated":old_claim["negated"],"ref":old_claim["evidence_ref"]},
             new_value={"value":new_claim["value"],"negated":new_claim["negated"],"ref":new_claim["evidence_ref"]},remaining_unknown="authority_and_execution_not_verified")

def discussion_summary(signals,engagement,*,now,event_members,basis_ref):
 """Exact current member refs from prior event review, not text similarity."""
 if not isinstance(event_members,list) or len(event_members)>200 or any(not isinstance(x,dict) or set(x)!={"source_id","message_id","revision"} or not isinstance(x["source_id"],str) or not isinstance(x["message_id"],str) or type(x["revision"]) is not int for x in event_members):
  raise ValueError("bounded_event_members")
 if not isinstance(signals,(list,tuple)) or len(signals)>20000 or any(not isinstance(s,dict) or not str(s.get("source_id","")).startswith("fixture:") for s in signals):raise ValueError("synthetic_discussion_only")
 requested={(r["source_id"],r["message_id"],r["revision"]) for r in event_members}
 current=choose_revisions(signals,now,Counter())
 rows=[r for r in current if revision_key(r) in requested]
 out=dict(rule=None,state="watch",reason="missing_current_basis",known_origin_count=0,unknown_origin_signals=0,copy_count=0,current_signals=0,pace_per_hour=None,reaction_percentile=None,basis_ref=None,claim_verified=False,publication_ready=False)
 if not rows or len(rows)!=len(requested) or not isinstance(basis_ref,str) or not any(basis_ref in r["evidence_refs"] for r in rows):return out
 # Same established world/server, unknown scope cannot be joined.
 if rows[0]["server"] is None or any(r["server"]!=rows[0]["server"] for r in rows):return dict(out,reason="scope_mismatch")
 triage=early_triage(rows,engagement,now=now)
 scope=triage["scopes"][0];w=scope["windows"]["15m"]
 prior=[r for r in rows if r["published_at"] is not None and now-1800<r["published_at"]<=now-900]
 prior_groups={r["origin_group"] for r in prior if r["origin_group"] is not None}
 known=w["known_origin_count"];pace=known*4 if known else None
 ratio=known/len(prior_groups) if known and prior_groups else None
 calibration=calibrate(signals,engagement,now=now,min_samples=20)
 percentiles=[m["engagement_percentile"] for m in calibration["members"] if revision_key(m["member"]) in requested and m["engagement_percentile"] is not None]
 # A rate of known publication origins measures activity, not independent
 # confirmation of a claim. Copies do not increase that rate.
 return dict(out,rule="J04" if w["signals"]>=2 else None,state="discussion_candidate" if w["signals"]>=2 else "watch",
             reason="observed_discussion" if w["signals"]>=2 else "one_signal",basis_ref=basis_ref,
             known_origin_count=known,unknown_origin_signals=w["unknown_origin_signals"],copy_count=w["exact_copy_extra_signals"],
             current_signals=w["signals"],pace_per_hour=pace,prior_window_origin_count=len(prior_groups),relative_pace=ratio,
             reaction_percentile=round(sum(percentiles)/len(percentiles),3) if percentiles else None,
             calibrated_members=len(percentiles),independent_confirmation=False)
