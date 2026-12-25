"""P50/P51 parallel, bounded editorial selection over current typed cards.

The original desk remains untouched. We award only the supported lower-bound
rubric contributions; missing components are unknown, not zero-interest/
falsehood. A citation or a paired representation does not prove execution,
authority, identity, independent corroboration, rarity, or normalized hype.
No data collection, persistence, models, production flags or publication.
"""
from __future__ import annotations
from collections import Counter
from datetime import datetime
import re
from urllib.parse import urlsplit, parse_qs
from cases.brief.dependencies import dependency_map, digest, TOKEN
from cases.brief.observed import read_complaint_dto, read_event_card, read_story_card, _require_snapshot
from cases.brief.observed_drafts import observed_dependency_map, build_observed_draft
from cases.research.observed_plan import safe_url
from .ranking import N_LEVELS, C_WEIGHTS, H_WEIGHTS

VERSION="observed_editorial_selection.v1"
GENRES=("complaint","auction","official_update","official_story")
CASE=re.compile(r"(?:forum:[1-9][0-9]{0,19}|official:[0-9]{6,20})")
STORY=re.compile(r"[a-f0-9]{32}")
UTILITY={"reported_start_price","reported_bid_step","reported_opening_schedule_not_final",
         "reported_patch_statement_not_implementation","announced_conditions_not_entitlement"}
PRIORITIES={"correction_review":0,"deadline_review":1,"conflict_review":2,"followup_review":3,
            "sanction_review":4,"reply_review":5,"auction_result_review":6,"announcement_review":7,"ordinary_review":8}
PER_KIND=24
CORRECTION_POOL=20
EDIT_OBSERVATION_SCAN=2000
STORY_POOL=20
MAX_POOL=150
MAX_SHOWN=10

def _epoch(value,kind,now):
    if kind!="source_post_date" or not isinstance(value,str):return None
    try:
        dt=datetime.fromisoformat(value.replace("Z","+00:00"))
        if dt.tzinfo is None:return None
        ts=int(dt.timestamp())
        return ts if now-7*86400<=ts<=now else None
    except (ValueError,TypeError,OverflowError,OSError):return None

def score_observed(card,now):
    """Only accepted typed statements contribute; the outcome remains unknown."""
    if type(now) is not int or card.get("as_of")!=now:raise ValueError("ranking_snapshot_mismatch")
    complaint=card.get("schema")=="complaint_research_dto.v1"
    deps=dependency_map(card) if complaint else observed_dependency_map(card)
    draft=build_observed_draft(card,deps)
    kind="complaint" if complaint else card["kind"]
    if kind not in GENRES:raise ValueError("unsupported_rank_genre")
    key=card["event_id"] if complaint else "story:"+card["key"] if kind=="official_story" else card["key"]
    if not (CASE.fullmatch(key) or key.startswith("story:") and STORY.fullmatch(key[6:])):raise ValueError("invalid_rank_key")
    by_ref={f["ref"]:f for f in card["facts"]}
    conflict=card["state"]=="conflict_review" or bool(card.get("review_checks") if complaint else card.get("conflicts"))
    statements=draft["sentences"] if not conflict else []
    # Only the strict draft's exact accepted claims enter the score.
    refs=sorted({ref for statement in statements for ref in statement["refs"]})
    if not set(refs)<=set(by_ref):raise ValueError("rank_unbound_fact")
    def refs_of(modalities,*groups):
        return sorted({ref for sentence in statements
                       if sentence["modality"] in modalities and (not groups or sentence["group"] in groups)
                       for ref in sentence["refs"]})
    n={k:dict(points=None,reason=reason,evidence_refs=[],source_urls=[]) for k,reason in (
        ("impact","actual_consequences_not_verified"),("novelty","no_compared_prior_version"),
        ("utility","no_observed_explanatory_conditions"),("rarity","no_comparable_population"),
        ("context","additional_case_context_not_assessed"))}
    def set_n(name,points,reason,proof=(),urls=()):
        proof=sorted(set(proof))
        if points not in N_LEVELS[name] or not set(proof)<=set(by_ref) or points and not (proof or urls):raise ValueError("rank_feature")
        n[name]=dict(points=points,reason=reason,evidence_refs=proof,
                     source_urls=sorted({by_ref[r]["source_url"] for r in proof}|{u for u in urls if safe_url(u)}))
    change=card.get("change") if complaint else None
    changed=None
    if change and not conflict and change.get("semantic_state")=="typed_statement_changed":
        from cases.brief.reply_change import valid_reply_change,PRIORITY_WINDOW
        if valid_reply_change(change,card) and now-PRIORITY_WINDOW<change["current_observed_at"]<=now:
            accepted=sorted(set(change["current_evidence_refs"])&set(refs))
            if accepted:
                changed=dict(kind=change["kind"],source_url=change["source_url"],current_token=change["current_token"],previous_token=change["previous_token"],
                             semantic_state=change["semantic_state"],observed_gap_seconds=change["observation_gap_seconds"])
                # New typed words in the same source, not a proven reversal.
                set_n("novelty",10,"current_source_version_changed",accepted,[change["source_url"]])
    followup=None
    observed_followup=card.get("followup") if complaint else None
    if not changed and not conflict and observed_followup and observed_followup.get("long_observation_gap") is True:
        from cases.brief.selected_reply_followup import valid_followup,PRIORITY_WINDOW
        if valid_followup(observed_followup,card) and now-PRIORITY_WINDOW<observed_followup["current_observed_at"]<=now:
            accepted=sorted(set(observed_followup["current_evidence_refs"])&set(refs))
            if accepted:
                followup=dict(current_token=observed_followup["current_token"],source_url=observed_followup["current_url"],
                             observed_gap_seconds=observed_followup["observation_gap_seconds"],quiet_period_verified=False)
                set_n("novelty",10,"current_linked_reply_observed_after_gap",accepted,[followup["source_url"]])
    utility=refs_of(UTILITY)
    if utility:set_n("utility",10,"stated_conditions_or_mechanic_not_execution",utility)
    n_lower=sum(x["points"] or 0 for x in n.values())
    # Evidence coverage of the available attributed statements only.
    # We cannot assign missing factual authority/scope/time/rule/independence.
    c_claims=[]
    for ref in refs:
        f=by_ref[ref]
        c_claims.append(dict(ref=ref,source_url=f["source_url"],source_token=f["source_token"],
                             points_lower_bound=C_WEIGHTS["exact_current_fragment"],
                             features={k:C_WEIGHTS[k] if k=="exact_current_fragment" else None for k in C_WEIGHTS},
                             incomplete=True,claim_scope="source_statement_only"))
    c_lower=min((x["points_lower_bound"] for x in c_claims),default=None)
    # A precise first-post closing time can justify a check, never a claim
    # that the auction is still open or that this schedule is final.
    deadlines=[]
    if kind=="auction" and not conflict and card.get("auction_thread_state_observed")=="open":
        for sentence in statements:
            if sentence["modality"]!="reported_opening_schedule_not_final":continue
            m=re.fullmatch(r"В первом посте окончание: (20[0-9]{2}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}[+-][0-9]{2}:[0-9]{2}) \(время указано источником\)",sentence["text"])
            if m:
                ts=int(datetime.fromisoformat(m[1]).timestamp())
                if now<ts<=now+48*3600:deadlines.append((ts,sentence["refs"][0]))
    deadline=None
    if len({x[0] for x in deadlines})==1:
        ts=deadlines[0][0];deadline=dict(stamp=ts,refs=sorted({x[1] for x in deadlines}),verified_current_deadline=False)
    sanctions=refs_of({"reported_duration_not_execution"},"original","current_reply")
    replies=refs_of({"current_reply_statement_not_verified_decision"})
    # A complete *reported* result is a reason to investigate even when
    # currency/ownership/payment are still unknown. Both typed parts must
    # refer to the same current exact source fact. Do not rank by amount.
    reported_result=sorted(set(refs_of({"reported_winner_not_transfer"},"result"))&
                           set(refs_of({"reported_result_amount_not_payment"},"result"))) if kind=="auction" else []
    # Exact official announcement of a date, not execution or entitlement.
    announced_date=refs_of({"announced_calendar_date_not_execution"},"announced_start_date","announced_end_date") if kind=="official_story" else []
    if changed:priority="correction_review";priority_refs=n["novelty"]["evidence_refs"]
    elif deadline:priority="deadline_review";priority_refs=deadline["refs"]
    elif conflict:priority="conflict_review";priority_refs=[]
    elif followup:priority="followup_review";priority_refs=n["novelty"]["evidence_refs"]
    elif sanctions:priority="sanction_review";priority_refs=sanctions
    elif replies:priority="reply_review";priority_refs=replies
    elif reported_result:priority="auction_result_review";priority_refs=reported_result
    elif announced_date:priority="announcement_review";priority_refs=announced_date
    else:priority="ordinary_review";priority_refs=utility
    # No empty/title-only cards outside a specific correction/conflict.
    if not refs and not changed and not conflict:return None
    source_rows=card["sources"] if complaint else card["timeline"]
    stamps=[_epoch(x["source_date"],"source_post_date" if complaint else x["date_kind"],now) for x in source_rows]
    evidence_time=max((ts for ts in stamps if ts is not None),default=None)
    urls=sorted({by_ref[r]["source_url"] for r in refs}|({changed["source_url"]} if changed else set()))
    if conflict:
        if complaint:urls=sorted(set(urls)|{u for q in card["review_checks"] for u in q["source_urls"] if safe_url(u)})
        else:urls=sorted(set(urls)|{by_ref[r]["source_url"] for q in card["conflicts"] for r in q.get("refs",[]) if r in by_ref})
    result=dict(schema=VERSION,event_id=key,revision=str(card["revision"]),kind=kind,
                projection_token=deps["projection_token"],priority=priority,priority_evidence_refs=priority_refs,
                lane="research" if priority!="ordinary_review" or n_lower>=40 else "watch",
                N_lower_bound=n_lower,N_features=n,N_incomplete=any(x["points"] is None for x in n.values()),
                C_lower_bound=c_lower,C_claims=c_claims,C_incomplete=True,
                H=None,H_features={k:None for k in H_WEIGHTS},H_coverage=0,reference_attention=None,
                evidence_time=evidence_time,source_urls=urls[:6],source_count_in_projection=len(set(deps["source_tokens"])),
                typed_statement_count=len(refs),missing=sorted(set(draft["missing"])),
                current_source_change=changed,current_source_followup=followup,reported_deadline=deadline,conflict=conflict,
                publication_ready=False,confirmed_event=False,model_used=False,independent_confirmation=False)
    result["digest"]=digest(result)
    return result

def _attention(row,group,limited):
    if not group or group["case_key"]!=row["event_id"] or str(group["case_revision"])!=row["revision"]:return row
    exact=sorted(set(group["target_urls"])&set(row["source_urls"]))
    eligible=bool(exact and not limited and not row["conflict"] and not group["case_conflict"] and row["priority"] not in ("correction_review","deadline_review","conflict_review","followup_review"))
    hint=dict(case_key=row["event_id"],case_revision=row["revision"],message_count=group["message_count"],channel_count=group["channel_count"],
              distinct_exact_text_count=group["distinct_exact_text_count"],supported_target_urls=exact,source_sample_limited=limited,case_conflict=bool(group["case_conflict"]),
              eligible_for_tie_break=eligible,independent_confirmation=False,hype_score=None)
    score=dict(row,reference_attention=hint);score["digest"]=digest({k:v for k,v in score.items() if k!="digest"});return score

def _tie_break(row):
    x=row.get("reference_attention")
    if x is None:return 0
    if not isinstance(x,dict) or x.get("case_key")!=row["event_id"] or x.get("case_revision")!=row["revision"] or x.get("independent_confirmation") is not False or x.get("hype_score") is not None or type(x.get("source_sample_limited")) is not bool or type(x.get("case_conflict")) is not bool or type(x.get("eligible_for_tie_break")) is not bool:
        raise ValueError("rank_attention_invalid")
    if not isinstance(x.get("supported_target_urls"),list) or not set(x["supported_target_urls"])<=set(row["source_urls"]):raise ValueError("rank_attention_targets")
    n=x.get("message_count");c=x.get("channel_count");d=x.get("distinct_exact_text_count")
    if any(type(y) is not int for y in (n,c,d)) or not 1<=c<=n<=1000 or not 1<=d<=n:raise ValueError("rank_attention_counts")
    if x["eligible_for_tie_break"] and not (x["supported_target_urls"] and not x["source_sample_limited"] and not x["case_conflict"] and not row["conflict"] and row["priority"] not in ("correction_review","deadline_review","conflict_review","followup_review")):raise ValueError("rank_attention_gate")
    return -int(x["eligible_for_tie_break"])

def rank_observed(rows,limit=MAX_SHOWN):
    """Exact key only. Ambiguous duplicate revisions are quarantined.
    Corrections and time-sensitive checks are not suppressed by genre quota.
    """
    if not isinstance(rows,list) or len(rows)>MAX_POOL or type(limit) is not int or not 1<=limit<=MAX_SHOWN:raise ValueError("rank_bounds")
    grouped={}
    for row in rows:
        if not isinstance(row,dict) or row.get("schema")!=VERSION or row.get("publication_ready") is not False or row.get("digest")!=digest({k:v for k,v in row.items() if k!="digest"}):raise ValueError("rank_row_invalid")
        grouped.setdefault(row["event_id"],[]).append(row)
    unique=[v[0] for v in grouped.values() if all(x==v[0] for x in v)]
    ordered=sorted(unique,key=lambda x:(PRIORITIES[x["priority"]],-x["N_lower_bound"],_tie_break(x),-(x["evidence_time"] or 0),x["event_id"],x["revision"]))
    chosen=[];deferred=[];counts=Counter()
    for row in ordered:
        if row["priority"] in ("correction_review","deadline_review","followup_review") or counts[row["kind"]]<3:
            chosen.append(row);counts[row["kind"]]+=1
        else:deferred.append(row)
    return (chosen+deferred)[:limit]

def _legacy_keys(desk):
    rows=[];seen=set()
    for lane in ("primary","research"):
        for i,row in enumerate(desk.get(lane,[])[:10],1):
            u=urlsplit(row.get("href",""));q=parse_qs(u.query);key=q.get("id",[""])[0];rev=q.get("revision",[None])[0]
            if u.path=="/editorial-story" and STORY.fullmatch(key):key="story:"+key
            elif u.path!="/editorial-brief" or not CASE.fullmatch(key) or not re.fullmatch(r"[1-9][0-9]{0,9}",rev or ""):continue
            if key not in seen:
                seen.add(key);rows.append(dict(event_id=key,revision=rev,kind=row.get("kind"),lane=lane,position=i))
    return rows

def read_observed_ranking(app,c,now,*,include_pool=False,intake=None):
    _require_snapshot(c,now)
    if type(include_pool) is not bool:raise ValueError('pool_option')
    if intake is None:
        from editorial_ui.radar_intake import read_radar_intake
        intake=read_radar_intake(app,c,now)
    if not isinstance(intake,dict) or intake.get("schema")!="observed_radar_intake.v1" or intake.get("as_of")!=now:raise ValueError("rank_intake_snapshot")
    activity=intake.get("case_reference_activity") or {}
    groups=activity.get("rows",[]) if activity.get("available") else []
    ref_limited=bool(activity.get("source_sample_limited") or activity.get("group_limit_reached"))
    by_reference={(g["case_key"],str(g["case_revision"])):g for g in groups}
    # The comparator is the unchanged old desk on exactly this database snapshot.
    old_desk=app.editorial_newsdesk_read(c,now)
    legacy=_legacy_keys(old_desk)
    old_visible_total=sum(len(old_desk.get(lane,[])[:10]) for lane in ("primary","research"))
    cache_attached="yt" in {r[1] for r in c.execute("PRAGMA database_list")}
    packets={}
    def story_packet(key):
        if key not in packets:packets[key]=app.editorial_story_packet(c,key[6:],now)
        return packets[key]
    # The legacy story href has no token; obtain its exact current token on
    # the same snapshot. Historical-only/unavailable rows remain incomparable.
    for row in legacy:
        if row["event_id"].startswith("story:"):
            p=story_packet(row["event_id"])
            row["revision"]=p["review_token"] if p else None
    pool={};limits={}
    for kind in GENRES[:3]:
        rows=c.execute("""SELECT e.event_id,e.revision,e.kind FROM editorial_events e
          WHERE e.kind=? AND e.updated BETWEEN ? AND ? AND e.verification<>'unavailable'
            AND NOT EXISTS(SELECT 1 FROM editorial_dirty d WHERE d.event_id=e.event_id)
            AND NOT EXISTS(SELECT 1 FROM editorial_review r WHERE r.event_id=e.event_id AND r.state='dismissed')
          ORDER BY e.updated DESC,e.event_id LIMIT ?""",(kind,now-7*86400,now,PER_KIND+1)).fetchall()
        limits[kind]=len(rows)>PER_KIND
        for key,rev,k in rows[:PER_KIND]:pool[key]=(rev,k)
    # Reserve a separate bounded set of possible edits on exact selected post.
    # Actual source change is still validated from the current card.
    from cases.brief.reply_change import PRIORITY_WINDOW
    # Freshness belongs to the actual retained selected-post observation,
    # not a listing refresh. Exact content checks occur on the current card.
    # Bounded by append order, so a large historic table never becomes a
    # full aggregate scan on every panel request. A cap is explicit unknown
    # coverage; actual current source membership remains validated below.
    limits["edit_observation_scan"]=c.execute("SELECT count(*) FROM (SELECT id FROM knowledge_forum_observations ORDER BY id DESC LIMIT ?)",(EDIT_OBSERVATION_SCAN+1,)).fetchone()[0]>EDIT_OBSERVATION_SCAN
    edit_rows=c.execute("""WITH recent_rows AS (
        SELECT id,thread_id,provider,source_revision,post_id,role,observed
        FROM knowledge_forum_observations ORDER BY id DESC LIMIT ?
      )
      SELECT e.event_id,e.revision,e.kind FROM recent_rows o
        JOIN forum_details f ON f.thread_id=o.thread_id AND f.provider=o.provider AND f.revision=o.source_revision
          AND f.post_id=o.post_id AND f.phase='done'
        JOIN editorial_events e ON e.event_id='forum:'||o.thread_id AND e.kind='complaint'
        WHERE o.role='reply_statement' AND o.observed>? AND o.observed<=?
          AND e.verification<>'unavailable'
          AND NOT EXISTS(SELECT 1 FROM editorial_dirty d WHERE d.event_id=e.event_id)
          AND NOT EXISTS(SELECT 1 FROM editorial_review r WHERE r.event_id=e.event_id AND r.state='dismissed')
          AND (EXISTS(SELECT 1 FROM knowledge_forum_observations p WHERE p.thread_id=o.thread_id AND p.provider=o.provider
              AND p.source_revision=o.source_revision AND p.post_id=o.post_id AND p.role=o.role AND p.id<o.id)
            OR EXISTS(SELECT 1 FROM forum_detail_history h WHERE h.thread_id=o.thread_id AND h.provider=o.provider
              AND h.source_token=o.source_revision-1 AND h.phase='done' AND h.post_id<>o.post_id AND h.original_id=f.original_id))
          AND NOT EXISTS(SELECT 1 FROM knowledge_forum_observations n WHERE n.thread_id=o.thread_id AND n.provider=o.provider
              AND n.source_revision=o.source_revision AND n.post_id=o.post_id AND n.role=o.role AND n.id>o.id)
        ORDER BY o.observed DESC,e.event_id LIMIT ?""",(EDIT_OBSERVATION_SCAN,now-PRIORITY_WINDOW,now,CORRECTION_POOL+1)).fetchall()
    limits["possible_source_edits"]=len(edit_rows)>CORRECTION_POOL
    edit_only={key for key,_,_ in edit_rows[:CORRECTION_POOL] if key not in pool}
    for key,rev,k in edit_rows[:CORRECTION_POOL]:pool[key]=(rev,k)
    stories=c.execute("""SELECT story_id FROM knowledge_story_candidates
        WHERE state='proposed' AND last_publication BETWEEN ? AND ? ORDER BY last_publication DESC,story_id LIMIT ?""",
        (now-7*86400,now,STORY_POOL+1)).fetchall()
    limits["official_story"]=len(stories)>STORY_POOL
    for key, in stories[:STORY_POOL]:
        if STORY.fullmatch(key):pool["story:"+key]=(None,"official_story")
    # Include previously visible exact rows for an explicit common-pool comparison.
    for row in legacy:
        key=row["event_id"]
        if key in pool:
            if str(pool[key][0])==str(row["revision"]):edit_only.discard(key)
            continue
        if key.startswith("story:"):
            pool[key]=(None,"official_story")
        elif row["kind"] in GENRES[:3]:
            pool[key]=(int(row["revision"]),row["kind"])
    # Admit a bounded set of exact-current cited cases outside ordinary
    # per-genre windows. They still must pass the same typed card score.
    extra=[g for g in groups if g["case_key"] not in pool] if not intake.get("source_selection_cap") else []
    limits["exact_reference_leads"]=len(extra)>12
    for g in extra[:12]:
        key,rev=g["case_key"],g["case_revision"]
        row=c.execute("SELECT kind,revision FROM editorial_events WHERE event_id=?",(key,)).fetchone()
        if row and row[1]==rev and row[0] in GENRES[:3]:pool[key]=(rev,row[0])
    if len(pool)>MAX_POOL:raise ValueError("candidate_pool_bounds")
    scored=[];drops=Counter()
    for key,(rev,kind) in sorted(pool.items()):
        try:
            if kind=="complaint":card=read_complaint_dto(app,c,key,rev,now)
            elif kind=="official_story":
                packet=story_packet(key)
                card=read_story_card(app,c,key[6:],packet["review_token"],now) if packet else None
            else:card=read_event_card(app,c,key,rev,now)
            if not card:drops["not_current_or_supported"]+=1;continue
            score=score_observed(card,now)
            if score is None:drops["no_supported_statement"]+=1;continue
            if key in edit_only and not score["current_source_change"] and not score["current_source_followup"] and not score["conflict"] and (intake.get("source_selection_cap") or (key,score["revision"]) not in by_reference):
                drops["untyped_or_cosmetic_edit_only"]+=1;continue
            scored.append(_attention(score,by_reference.get((key,score["revision"])),ref_limited))
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError):drops["projection_invalid"]+=1
    chosen=rank_observed(scored)
    legacy_by={(r["event_id"],r["revision"]):r for r in legacy}
    common=[r for r in scored if (r["event_id"],r["revision"]) in legacy_by]
    common_order=rank_observed(common)
    # Comparison does not call an absent candidate 'wrong' or accuracy.
    result=dict(schema="observed_selection_snapshot.v1",as_of=now,candidate_pool=len(pool),qualified=len(scored),
                drops=dict(sorted(drops.items())),pool_limited=limits,video_cache_available=cache_attached,
                legacy_visible=legacy,legacy_visible_all=old_visible_total,legacy_unsupported_or_duplicate=old_visible_total-len(legacy),legacy_common_count=len(common),
                common_new_order=[r["event_id"] for r in common_order],new_only_top=[r["event_id"] for r in chosen if (r["event_id"],r["revision"]) not in legacy_by],
                top=chosen,correction_count=sum(r["priority"]=="correction_review" for r in scored),
                selected_corrections=sum(r["priority"]=="correction_review" for r in chosen),
                followup_count=sum(r["priority"]=="followup_review" for r in scored),selected_followups=sum(r["priority"]=="followup_review" for r in chosen),
                qualification_counts=dict(sorted(Counter(r["kind"] for r in scored).items())),
                reference_attention=dict(available=bool(activity.get("available")),sample_limited=ref_limited,case_count=activity.get("case_count"),
                                         qualified_with_pointer=sum(r["reference_attention"] is not None for r in scored),tie_break_eligible=sum(bool(r["reference_attention"] and r["reference_attention"]["eligible_for_tie_break"]) for r in scored),hype_known=False),
                sample_complete=False,production_selection_changed=False,publication_ready=False,main_stream_writes=0,model_used=False)
    if include_pool:result["internal_qualified_pool"]=scored
    return result
