"""Deterministic P27 read-only research plan for current observed cards.
Tasks are suggestions with explicit blockers, never grants or executions.
"""
import re
from cases.brief.dependencies import digest,dependency_map
from cases.brief.observed_drafts import observed_dependency_map
URL=re.compile(r"https://(?:forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/(?:post-[1-9][0-9]{0,19})?|chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+|t\.me/arizona_rpcom/[1-9][0-9]{0,9}|www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11})")
def safe_url(v):return isinstance(v,str) and URL.fullmatch(v) is not None
REPORT_URL=re.compile(r"https://t\.me/[a-z][a-z0-9_]{3,31}/[1-9][0-9]{0,9}")
def public_report_url(v):return isinstance(v,str) and REPORT_URL.fullmatch(v) is not None
def build_plan(card,deps,readiness=None,context=None):
    if not isinstance(card,dict) or not isinstance(deps,dict):raise ValueError("current_card_required")
    complaint=card.get("schema")=="complaint_research_dto.v1"
    expected=dependency_map(card) if complaint else observed_dependency_map(card)
    if deps!=expected:raise ValueError("stale_plan_projection")
    key=card["event_id"] if complaint else card["key"];kind="complaint" if complaint else card["kind"];rev=card["revision"]
    factmap={x["ref"]:x for x in card["facts"]};readiness_basis=None;context_digest=None
    rules={}
    if readiness:
        if readiness.get("digest")!=digest({k:v for k,v in readiness.items() if k!="digest"}) or readiness.get("publication_ready") is not False or readiness.get("authority_verified") is not False or readiness.get("case_key")!=key or readiness.get("revision")!=rev:raise ValueError("unbound_readiness")
        if complaint:
            if readiness.get("source_projection_token")!=deps["projection_token"]:raise ValueError("stale_readiness")
        elif readiness.get("source_digest")!=card["digest"]:raise ValueError("stale_readiness")
        rules={r["rule"]:r for r in readiness["rules"]}
        if len(rules)!=len(readiness["rules"]) or any(not isinstance(r.get("evidence_refs",[]),list) or not all(isinstance(q,str) for q in r.get("evidence_refs",[])) for r in rules.values()):raise ValueError("invalid_rule_ref")
        readiness_basis=digest({k:v for k,v in readiness.items() if k not in ("digest","source_digest")})
    if context:
        if not complaint or context.get("digest")!=digest({k:v for k,v in context.items() if k!="digest"}) or context.get("projection_token")!=deps["projection_token"] or context.get("case_key")!=key or context.get("revision")!=rev or context.get("publication_ready") is not False or context.get("causal_relation_verified") is not False:raise ValueError("unbound_context")
        context_digest=context["digest"]
    tasks={}
    def ref(*sections):return [r for r,f in factmap.items() if f["section"] in sections]
    def rule_refs(*codes):return sorted({q for code in codes for q in rules.get(code,{}).get("evidence_refs",[]) if q in factmap})
    def add(operation,priority,state,reason,refs=(),target=None,support_urls=()):
        if operation in tasks:raise ValueError("duplicate_plan_operation")
        refs=sorted(set(refs))
        if not set(refs)<=set(factmap):raise ValueError("unknown_plan_ref")
        urls={factmap[q]["source_url"] for q in refs}
        public_urls={factmap[q]["source_url"] for q in refs if kind=="official_notice" and factmap[q]["section"] in ("notice_reward_observation","notice_reward_observation_pointer","notice_fix_test","notice_fix_test_pointer","notice_speed_report","notice_speed_report_pointer") and public_report_url(factmap[q]["source_url"])}
        urls.update(v for v in support_urls if safe_url(v))
        if target is not None and not safe_url(target):raise ValueError("invalid_plan_target")
        if target is not None:urls.add(target)
        evidence_tokens=sorted({factmap[q]["source_token"] for q in refs})
        task=dict(operation=operation,priority=priority,state=state,reason=reason,evidence_refs=refs,source_tokens=evidence_tokens,source_urls=sorted(v for v in urls if safe_url(v) or v in public_urls)[:8],target=target,external_execution_allowed=False)
        task["task_id"]=digest([key,rev,deps["projection_token"],readiness_basis,context_digest,task])[:24];tasks[operation]=task
    conflict=card["state"]=="conflict_review" or bool(card.get("review_checks") if complaint else card.get("conflicts"))
    if conflict:
        if complaint:
            tokens={t for x in card["review_checks"] for t in x["source_tokens"]}
            urls=[u for x in card["review_checks"] for u in x["source_urls"]]
            refs=[q for q,x in factmap.items() if x["source_token"] in tokens]
        else:
            refs=sorted({q for x in card.get("conflicts",[]) for q in x.get("refs",[]) if q in factmap});urls=[]
        if kind=="official_notice":
            correction_refs=sorted({q for x in card["conflicts"] if x["kind"].startswith("notice_") for q in x["refs"]})
            pair_refs=sorted({q for x in card["conflicts"] if x["kind"]=="item_description_comparison_disagrees" for q in x["refs"]})
            if correction_refs:add("review_notice_correction",100,"manual_review","notice_correction_requires_verification",correction_refs)
            if pair_refs:add("review_item_description_conflict",99,"manual_review","item_description_disagreement_unresolved",pair_refs)
            reward_refs=sorted({q for x in card["conflicts"] if x["kind"]=="reward_report_disagreement" for q in x["refs"]})
            if reward_refs:add("review_reward_report_conflict",98,"manual_review","reward_report_disagreement_unresolved",reward_refs)
            fix_refs=sorted({q for x in card["conflicts"] if x["kind"]=="fix_reported_reproduction_unresolved" for q in x["refs"]})
            if fix_refs:add("review_fix_reported_reproduction",97,"manual_review","fix_reported_reproduction_unresolved",fix_refs)
            if not correction_refs and not pair_refs and not reward_refs and not fix_refs:add("review_conflict",100,"manual_review","current_sources_disagree",refs,support_urls=urls)
        else:add("review_conflict",100,"manual_review","current_sources_disagree",refs,support_urls=urls)
    elif kind=="official_notice" and card["notice_correction_review"]["scan_limited"]:
        add("review_notice_correction",100,"manual_review","notice_correction_coverage_limited",ref("notice_announcement"))
    elif complaint:
        change=card.get("change")
        if change and change.get("semantic_state")=="typed_statement_changed":
            add("review_reply_change",97,"manual_review","new_typed_statement_not_verified_correction",change["current_evidence_refs"],target=change["source_url"])
        elif card.get("followup") and card["followup"]["long_observation_gap"]:
            f=card["followup"];add("review_reply_change",96,"manual_review","historical_linked_reply_not_verified_followup",f["current_evidence_refs"],target=f["current_url"])
        check=card["next_check"]
        if check=="obtain_original":
            target=rules.get("A12",{}).get("original_post") or card["source_url"]
            add("obtain_original",100,"blocked_external","current_original_missing",target=target)
        if check=="obtain_reply" or "current_reply_observation" in card["missing"]:
            target=rules.get("A12",{}).get("target_post")
            add("obtain_reply" if target else "resolve_reply_id",95,"blocked_external","current_reply_missing",target=target or card["source_url"])
        if check=="extract_current_reply":
            add("review_current_reply",94,"manual_review","reply_outcome_not_recognized",ref("current_reply"),support_urls=[s["url"] for s in card["sources"] if s["role"]=="current_reply"])
        if check=="verify_authority" or ref("current_reply"):
            add("verify_authority",90,"needs_proof","dated_authority_not_established",ref("current_reply"))
        if any(f.get("typed_kind")=="rule_reference_mentioned" for f in factmap.values()):
            add("check_rule_version",85,"needs_proof","effective_rule_at_event_unknown",[q for q,f in factmap.items() if f.get("typed_kind")=="rule_reference_mentioned"])
        if context and context["state"]=="context_found":
            urls=[e["url"] for x in context["mechanic_context"] for e in (x["forum_evidence"],x["official_evidence"])]
            add("review_local_mechanic_context",75,"local_ready","historical_mechanic_context_not_causation",support_urls=urls)
        elif context and context.get("reason")=="no_current_comparable_official_card":
            add("check_local_mechanic_context",70,"needs_proof","no_matching_observed_card")
        # No identity join is attempted: a current case-scoped stable proof
        # would be required before any asset/list/role context could be read.
        add("verify_case_local_game_scope",65,"needs_proof","exact_case_game_identifier_missing")
    elif kind=="auction":
        if rule_refs("C04"):
            add("verify_auction_result",95,"needs_proof","result_authority_currency_and_round_unverified",rule_refs("C04"))
            add("verify_transfer",80,"needs_proof","result_not_transfer",rule_refs("C04"))
        else:add("verify_auction_stage",92,"needs_proof","current_stage_or_result_unknown",rule_refs("C01"))
        if rule_refs("C02"):
            add("verify_latest_deadline",90,"needs_proof","first_post_schedule_not_final",rule_refs("C02"))
        add("verify_lot_and_round",85,"needs_proof","exact_object_round_unverified",rule_refs("C01","C04"))
    elif kind.startswith("official"):
        if kind=="official_notice":
            refs=rule_refs(card["notice_rule"])
            if card["notice_rule"]=="G01":
                for op,priority in (("verify_notice_availability",95),("verify_notice_acquisition",90),("verify_notice_specification",85),("verify_notice_scope",80)):
                    add(op,priority,"needs_proof","announcement_detail_not_independently_verified",refs)
            elif card["notice_rule"]=="F06":
                add("verify_item_versions",95,"needs_proof","item_same_version_independent_observations_missing",refs)
                add("verify_item_property",90,"needs_proof","item_same_version_text_difference_not_game_observation",refs)
                add("verify_item_official_comment",85,"needs_proof","item_unannounced_status_unknown",refs)
                add("verify_item_scenario",80,"needs_proof","item_practical_result_unverified",refs)
            elif card["notice_rule"]=="G05":
                add("verify_rank_period",95,"needs_proof","rank_period_and_final_status_unverified",refs)
                add("verify_rank_coverage",90,"needs_proof","rank_table_coverage_unverified",refs)
                add("verify_rank_metric",85,"needs_proof","rank_metric_and_game_scope_unverified",refs)
                add("verify_rank_result",80,"needs_proof","rank_game_placement_not_independently_verified",refs)
            elif card["notice_rule"]=="G02":
                add("verify_speed_protocol",95,"needs_proof","speed_protocol_not_independently_verified",refs)
                add("verify_speed_scope",90,"needs_proof","speed_track_configuration_version_unverified",refs)
                add("verify_speed_repeats",85,"needs_proof","speed_higher_report_requires_review" if card["notice_speed_review"]["state"]=="reported_higher_maximum" else "speed_independent_repeats_missing",refs)
                add("verify_speed_record",80,"needs_proof","speed_record_comparable_baseline_missing",refs)
            elif card["notice_rule"]=="F12":
                add("verify_season_period",95,"needs_proof","season_period_not_independently_verified",refs)
                add("verify_season_awards",90,"needs_proof","season_awards_and_cap_unverified",refs)
                add("verify_season_reset",85,"needs_proof","season_reset_and_level_cost_unverified",refs)
                add("verify_season_availability",80,"needs_proof","season_tasks_and_actual_progress_unverified",refs)
            elif card["notice_rule"]=="F11":
                add("verify_fix_versions",95,"needs_proof","fix_independent_test_missing",refs)
                add("verify_fix_scenario",90,"needs_proof","fix_conditions_not_independently_verified",refs)
                add("verify_fix_result",85,"needs_proof","fix_implementation_unverified",refs)
            elif card["notice_rule"]=="G04":
                add("verify_reward_list",95,"needs_proof","reward_list_implementation_unverified",refs)
                add("verify_reward_observations",90,"needs_proof","reward_observation_independent_verification_missing" if card["notice_reward_review"]["rows"] else "reward_observation_missing",refs)
                add("verify_reward_scope",85,"needs_proof","reward_exact_container_and_version_unverified",refs)
                add("verify_reward_sample",80,"needs_proof","reward_denominator_unverified",refs)
            elif card["notice_rule"]=="G03":
                add("verify_item_versions",95,"needs_proof","item_versioned_descriptions_same_source_not_independent" if card["notice_item_description_review"]["state"]=="paired_statements_agree" else "item_comparable_versioned_observations_missing",refs)
                add("verify_item_property",90,"needs_proof","item_property_statement_not_independent_observation",refs)
                add("verify_item_conditions",85,"needs_proof","item_activation_and_scope_unverified",refs)
                add("verify_item_scenario",80,"needs_proof","item_practical_result_unverified",refs)
            else:
                add("verify_notice_authority",95,"needs_proof","announcement_detail_not_independently_verified",refs)
                add("verify_latest_deadline",90,"needs_proof","announcement_detail_not_independently_verified",refs)
                add("verify_conditions",85,"needs_proof","announcement_detail_not_independently_verified",refs)
                add("verify_notice_form",80,"needs_proof","announcement_form_not_verified",refs,target=card.get("notice_form",{}).get("url"))
        elif kind=="official_update":
            add("verify_patch_implementation",95,"needs_proof","patchnote_not_execution",rule_refs("F05") or ref("changes"))
            selected=card.get("patch_change_review",{}).get("selected",[])
            if selected:
                add("review_patch_selected_changes",90,"manual_review","patch_shortlist_requires_editorial_verification",[x["evidence_ref"] for x in selected])
            if card.get("patch_fix_review"):
                add("verify_patch_fix_result",89,"needs_proof","patch_fix_not_independent_result",rule_refs("F11") or ref("patch_fix_statement","patch_fix_version"))
            add("verify_original_article",85,"needs_proof","listing_card_not_independent_article",ref("date","changes","patch_selection"))
        elif rule_refs("F02","F03","F13"):
            add("verify_effective_execution",95,"needs_proof","announcement_or_effective_date_not_execution",rule_refs("F02","F03","F13"))
        if rule_refs("F04","F08"):
            add("verify_conditions",90,"needs_proof","eligibility_or_promo_validity_unknown",rule_refs("F04","F08"))
        if rule_refs("F13"):
            add("verify_latest_deadline",83,"needs_proof","exact_deadline_and_extension_unknown",rule_refs("F13"))
    if not conflict and card.get("video_pointers"):
        urls=[p["url"] for p in card["video_pointers"] if isinstance(p,dict) and safe_url(p.get("url"))]
        if urls:add("review_video_pointer",60,"blocked_external","video_content_not_verified",support_urls=urls)
    ordered=sorted(tasks.values(),key=lambda x:(-x["priority"],x["operation"]))[:10]
    result=dict(schema="observed_research_plan.v1",kind=kind,key=key,revision=rev,projection_token=deps["projection_token"],readiness_basis=readiness_basis,context_digest=context_digest,
                tasks=ordered,publication_ready=False,automatic_execution=False,model_used=False,main_stream_writes=0)
    result["digest"]=digest(result);return result
def still_valid(previous,*args,**kwargs):
    try:return previous==build_plan(*args,**kwargs)
    except (ValueError,TypeError,KeyError,AttributeError):return False
