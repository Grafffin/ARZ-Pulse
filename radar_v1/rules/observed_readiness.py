"""Read-only admission matrix for actual normalized ingest snapshots.

This is not a detector or an importer of live observations into fixture
policies. It reports exactly which local rule prerequisites are missing on the
existing evidence. No transport, model, provider request or writes.
"""
from cases.brief.observed import read_event_card,read_story_card,_require_snapshot
from cases.brief.dependencies import digest

def _rule(code,refs=(),missing=(),state=None):
 return dict(rule=code,state=state or ("observed_partial" if refs else "blocked"),
             evidence_refs=sorted(set(refs)),missing=sorted(set(missing)),publication_ready=False)

def _base(card,rules):
 out=dict(schema="observed_rule_readiness.v1",kind=card["kind"],case_key=card["key"],revision=card["revision"],
          source_digest=card["digest"],rules=rules,fixture_policy_applied=False,authority_verified=False,publication_ready=False)
 out["digest"]=digest(out);return out

def read_auction_readiness(app,c,event_id,revision,now):
 _require_snapshot(c,now)
 card=read_event_card(app,c,event_id,revision,now)
 if not card or card["kind"]!="auction":return None
 packet=app.auction_editorial_packet(c,event_id,now)
 if not packet or packet["conflict"]:return None
 opening=[f["ref"] for f in card["facts"] if f["section"]=="opening"]
 result=[f["ref"] for f in card["facts"] if f["section"]=="result"]
 common=["lot_object_id_unverified","round_unverified","authority_unverified"]
 missing_open=common+["in_game_address_unverified","schedule_timezone_unverified","eligibility_unverified","rarity_unverified"]
 missing_result=common+["winner_game_id_unverified","ownership_not_inferred"]
 # Current exact statement only. A scheduled closing time in the first
 # post is not the final deadline until later changes are checked.
 terms=(packet.get("opening") or {}).get("terms",[])
 def term_refs(kind):
  texts={"В первом посте "+str(app.editorial_draft_fact_text(x["kind"],x["value"])) for x in terms if x["kind"]==kind}
  return [f["ref"] for f in card["facts"] if f["section"]=="opening" and f["attributed_text"] in texts]
 end_refs=term_refs("auction_end_time_mentioned")
 start_refs=term_refs("auction_start_time_mentioned")
 object_refs=term_refs("auction_lot_object_mentioned")
 round_refs=term_refs("auction_round_mentioned")
 if end_refs and start_refs:missing_open.remove("schedule_timezone_unverified")
 # IDs/rounds are still attributed, not independently verified; explain
 # that a value is present instead of asserting its absence.
 if object_refs:missing_open.append("stated_object_not_independently_verified")
 if round_refs:missing_open.append("stated_round_not_independently_verified")

 if not packet.get("opening"):missing_open.append("opening_statement_missing")
 if not packet.get("complete_fields"):missing_result.append("explicit_result_incomplete")
 if any(x.get("currency_symbol_unspecified") for x in packet.get("evidence",[])):missing_result.append("currency_type_unspecified")
 rules=[_rule("C01",opening,missing_open),_rule("C02",end_refs,common+(["stated_deadline_not_final"] if end_refs else ["deadline_unverified"])+["last_extension_unverified"]),
        _rule("C03",opening,common+["sequential_valid_bid_timestamps_missing"]),
        _rule("C04",result,missing_result),_rule("C05",(),common+["explicit_prior_round_or_cancellation_missing"]),
        _rule("C06",(),["verified_comparable_final_results_missing","bounded_period_unknown"]),
        _rule("C07",(),["verified_comparable_final_results_missing","bounded_period_unknown"]),
        _rule("C08",(),["exact_case_relation_to_distinct_lots_missing","explicit_return_acts_missing"]),
        _rule("C09",(),["current_and_previous_property_states_missing"]),
        _rule("C10",result if any(x.get("currency")=="AZ" and x.get("complete_fields") for x in packet.get("evidence",[])) else (),["currency_terms_and_round_unverified"]),
        _rule("C11",(),["exact_bid_time_and_procedure_decision_missing"]),
        _rule("C12",(),["explicit_asset_transfer_act_missing"])]
 return _base(card,rules)

def read_official_readiness(app,c,story_id,review_token,now):
 _require_snapshot(c,now)
 card=read_story_card(app,c,story_id,review_token,now)
 if not card or card["kind"]!="official_story":return None
 def refs(*sections):return [f["ref"] for f in card["facts"] if f["section"] in sections]
 teasers=refs("channel_promo_teaser_level")
 dates=refs("announced_start_date","announced_end_date")
 conditions=refs("announced_start_date","announced_end_date","bonus_rule")
 bonus=refs("bonus_rule")
 promos=refs("channel_promo_teaser_level","promo_code_issued")
 conflict=bool(card["conflicts"])
 state="conflict_review" if conflict else None
 return _base(card,[_rule("F01",teasers,["developer_role_unverified","media_observation_unverified"],state),
                    _rule("F02",dates,["roadmap_milestone_identity_unknown","exact_deadline_timezone_unverified"],state),
                    _rule("F03",conditions,["actual_event_execution_unverified","exact_scope_unverified"],state),
                    _rule("F04",bonus,["joint_eligibility_conditions_unverified","exact_scope_unverified"],state),
                    _rule("F05",(),["patchnote_individual_change_records_unavailable"],state),
                    _rule("F06",(),["comparable_mechanic_versions_missing"],state),
                    _rule("F07",(),["exact_cross_project_statement_missing"],state),
                    _rule("F08",promos,["promo_validity_platform_limit_unknown","official_redemption_method_unknown"],state),
                    _rule("F09",(),["explicit_deadline_revision_missing"],state),
                    _rule("F10",(),["independent_matching_observations_missing"],state),
                    _rule("F11",(),["versioned_patch_and_result_missing"],state),
                    _rule("F12",(),["season_points_limits_and_end_missing"],state),
                    _rule("F13",refs("announced_end_date"),["exact_deadline_timezone_unverified","eligibility_and_no_extension_unverified"],state),
                    _rule("F14",(),["full_question_answer_and_authorized_media_pointer_missing"],state)])

def read_complaint_readiness(app,c,event_id,revision,now):
 """Actual current DTO → investigation hints, not an adjudication.

 The exact current forum detail row is used only for the closed/no observed
 response condition. Absence of a post is not provider denial or deletion.
 """
 from cases.brief.observed import read_complaint_dto
 from cases.brief.dependencies import dependency_map
 import re
 _require_snapshot(c,now)
 card=read_complaint_dto(app,c,event_id,revision,now)
 if not card:return None
 deps=dependency_map(card)
 facts=card["facts"]
 original=[f for f in facts if f["section"]=="original"]
 selected=[f for f in facts if f["section"]=="current_reply"]
 def rf(rows,kind,values=None):
  return [f["ref"] for f in rows if f["typed_kind"]==kind and (values is None or f["typed_value"] in values)]
 ban=[f["ref"] for f in original if f["typed_kind"]=="penalty_duration_mentioned" and re.fullmatch(r"ban:[1-9][0-9]{0,5}:(days|hours|minutes)",f["typed_value"])]
 duration=rf(original,"penalty_duration_mentioned");rule=rf(original,"rule_reference_mentioned")
 reply_duration=rf(selected,"penalty_duration_mentioned")
 admin=lambda values:rf(selected,"administrative_statement_mentioned",values)
 outcome=rf(selected,"outcome_phrase_mentioned")
 conflict=card["state"]=="conflict_review"
 conflict_refs=[f["ref"] for f in facts if any(f["source_token"] in x["source_tokens"] for x in card["review_checks"])]
 tid=event_id.split(":")[1]
 # Detail row may be absent or inconsistent. Never infer closed from no reply.
 details=c.execute("""SELECT DISTINCT d.status,d.original_id,d.post_id,d.phase
 FROM forum_details d JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision
 JOIN external_sources s ON s.id=d.source_id AND s.enabled=1
 JOIN editorial_members m ON m.provider=d.provider AND m.remote_id=d.thread_id AND m.event_id=?
 WHERE d.thread_id=? AND EXISTS(SELECT 1 FROM external_refs r WHERE r.source_id=d.source_id AND r.provider=d.provider AND r.remote_id=d.thread_id)""",(event_id,tid)).fetchall()
 thread_state="unknown";post_locator=None;original_locator=None;phase=None
 if len(details)==1:
  status,orig,pid,phase=details[0]
  if status=="Закрыта" or isinstance(status,str) and status.startswith("Закрыта · "):thread_state="closed"
  elif status=="Открыта" or isinstance(status,str) and status.startswith("Открыта · "):thread_state="open"
  if isinstance(orig,str) and re.fullmatch(r"[1-9][0-9]{0,19}",orig):original_locator=f"https://forum.arizona-rp.com/threads/{tid}/post-{orig}"
  if isinstance(pid,str) and re.fullmatch(r"[1-9][0-9]{0,19}",pid) and pid!=orig:post_locator=f"https://forum.arizona-rp.com/threads/{tid}/post-{pid}"
 selected_observed=any(s["role"]=="current_reply" and s["url"]==post_locator and s["representation"]=="both" for s in card["sources"])
 closed_missing=thread_state=="closed" and (not selected_observed or not selected)
 a12=_rule("A12",(),["direct_reply_not_established","availability_of_post_unknown"],"needs_exact_post_check" if closed_missing else "blocked")
 if closed_missing:
  a12.update(target_post=post_locator,original_post=original_locator,next_action="check_exact_post" if post_locator else "resolve_current_post_id")
 # Procedure is deliberately not turned into a decision. A coarse body
 # category alone is insufficient to identify a promise or its deadline.
 case=app.forum_case_timeline(c,event_id,now)
 procedure=[]
 if case:
  current_tokens=set(deps["source_tokens"])
  for p in case.get("posts",[]):
   if p.get("selected_reply") and p["source_token"] in current_tokens and p["shape"]=="both" and p["status_crosscheck"]=="same":
    procedure.extend(f["ref"] for f in p["facts"] if f["kind"]=="administrative_statement_mentioned" and f["value"]=="procedural_review")
 change=card.get("change")
 typed_change=bool(change and change.get("semantic_state")=="typed_statement_changed")
 new_refs=change["current_evidence_refs"] if typed_change else []
 long_gap=bool(typed_change and change["long_observation_gap"])
 followup=card.get("followup")
 followup_refs=followup["current_evidence_refs"] if followup and followup["long_observation_gap"] else []
 k01_refs=sorted(set(new_refs if long_gap else [])|set(followup_refs))
 rules=[
  _rule("A01",ban,["game_character_identity","sanction_execution_unverified"]),
  _rule("A02",duration+rule,["effective_rule_at_event_missing","repeat_or_exception_unknown"]),
  _rule("A03",(),["exact_alleged_and_answer_reason_missing"]),
  _rule("A04",new_refs,["exact_cross_decision_replacement_and_authority_missing"]),
  _rule("A05",admin({"penalty_error"}),["correction_execution_unverified"]),
  _rule("A06",admin({"penalty_removed"}),["sanction_episode_and_execution_unverified"]),
  _rule("A07",duration+reply_duration if duration and reply_duration else (),["same_measure_and_start_time_unverified"]),
  _rule("A08",admin({"partial"}),["per_item_decision_refs_missing"]),
  _rule("A09",conflict_refs,["resolve_current_source_conflict"] if conflict else ["no_current_conflict_observed"],"conflict_review" if conflict else "blocked"),
  _rule("A10",procedure,["future_review_deadline_unverified"]),
  _rule("A11",(),["exact_related_case_and_scope_missing"]),
  a12,_rule("A13",(),["scoped_incident_members_missing"]),
  _rule("A14",rule,["comparable_case_baseline_missing"]),
  _rule("A15",admin({"staff_action"}),["separate_staff_subject_and_measure_unverified"]),
  _rule("A16",(),["compensation_announcement_receipt_binding_missing"]),
  _rule("K01",k01_refs,["quiet_period_not_verified","new_game_fact_not_verified"] if k01_refs else ["no_comparable_long_gap_statement_change"]),
  _rule("K08",new_refs,["explicit_correction_relation_missing","authority_and_execution_unverified"] if typed_change else ["no_comparable_new_typed_statement"]),

 ]
 if conflict:
  for r in rules:
   if r["rule"]!="A09" and r["state"]=="observed_partial":
    r["state"]="conflict_review";r["missing"]=sorted(set(r["missing"]+["resolve_current_source_conflict"]))
 out=dict(schema="observed_complaint_readiness.v1",kind="complaint",case_key=event_id,revision=revision,source_projection_token=deps["projection_token"],
          thread_state=thread_state,phase=phase,rules=rules,fixture_policy_applied=False,authority_verified=False,sanction_verified=False,publication_ready=False)
 out["digest"]=digest(out);return out

def read_official_update_readiness(app,c,event_id,revision,now):
 _require_snapshot(c,now)
 card=read_event_card(app,c,event_id,revision,now)
 if not card or card["kind"]!="official_update":return None
 changes=[f["ref"] for f in card["facts"] if f["section"] in ("changes","patch_selection")]
 date=[f["ref"] for f in card["facts"] if f["section"]=="date"]
 fix=card.get("patch_fix_review")
 fixed=[f["ref"] for f in card["facts"] if f["section"] in ("patch_fix_statement","patch_fix_version")]
 fix_missing=["original_article_not_independently_checked","execution_not_verified","independent_matching_observations_missing"]
 if not fix or not fix["version_claim"]:fix_missing.append("versioned_patch_and_result_missing")
 elif fix["version_claim"]["before"] is None:fix_missing.append("prior_patch_version_missing")
 return _base(card,[_rule("F05",changes+date,["publication_date_unknown","original_article_not_independently_checked","execution_not_verified"]),
                    _rule("F06",(),["comparable_mechanic_versions_missing"]),
                    _rule("F10",(),["independent_matching_observations_missing"]),
                    _rule("F11",fixed,fix_missing)])
