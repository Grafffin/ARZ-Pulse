"""P56 local observational analytics; not a measured live recall/accuracy.

Three different populations: radar messages, candidate cases, queue cases/jobs.
Never divide one population by another. Main snapshot is query-only; the
separate bounded queue DB is read in its own transaction and each included
case is revalidated against the held main snapshot before counting results.
No writes, sources, models, personal identity, or historical claims.
"""
from collections import Counter
import json,re,sqlite3
from pathlib import Path
from statistics import median
from cases.brief.observed import _require_snapshot
from cases.research.observed_basis import read_current_basis
from cases.research.observed_queue import ObservedQueue,EXECUTABLE,OPERATIONS,STATES,REVALIDATE
from quality.observed_ranking import read_observed_ranking
from editorial_ui.radar_intake import read_radar_intake

SCHEMA="observed_editorial_analytics.v1"
QUEUE_LIMIT=20
def ratio(n,d):
    if type(n) is not int or type(d) is not int or not 0<=n<=d:return None
    return n/d if d else None

def _source_coverage(app,c,now):
    providers={}
    registry=c.execute("SELECT provider,enabled,last_success,failures FROM external_sources ORDER BY id LIMIT 2001").fetchall()
    for provider,enabled,last,failures in registry[:2000]:
        p=provider if isinstance(provider,str) and re.fullmatch(r"[a-z0-9_]{1,48}",provider) else "unknown"
        x=providers.setdefault(p,dict(configured=0,enabled=0,enabled_success_24h=0,enabled_older_success=0,enabled_no_valid_success=0,enabled_failures=0))
        x["configured"]+=1
        if enabled!=1:continue
        x["enabled"]+=1
        if type(last) is int and 0<last<=now:
            x["enabled_success_24h" if now-last<=86400 else "enabled_older_success"]+=1
        else:x["enabled_no_valid_success"]+=1
        if type(failures) is int and failures>0:x["enabled_failures"]+=1
    total={k:sum(r[k] for r in providers.values()) for k in ("configured","enabled","enabled_success_24h","enabled_older_success","enabled_no_valid_success","enabled_failures")}
    forum=app.forum_coverage_matrix(c,now)
    rows=[dict(server=x["server"],configured=x["configured"],enabled=x["enabled"],ever_ok=x["ever_ok"],fresh_ok=x["fresh_ok"]) for x in forum]
    return dict(local_external_registry=total,providers=dict(sorted(providers.items())),success_24h_ratio_among_enabled=ratio(total["enabled_success_24h"],total["enabled"]),registry_sample_limited=len(registry)>2000,forum_server_config=rows,
                forum_total={k:sum(x[k] for x in rows) for k in ("configured","enabled","ever_ok","fresh_ok")},coverage_complete=False)

def _radar(r):
    # Exact refs are counted in the *displayed, at most 100* pointer subset;
    # general admissions are counted across up to 1000 examined messages.
    refs=[x for x in r["rows"] if any(q.get("relationship") in ("same_known_post","exact_official_card_reference") and q.get("case_key") and q.get("case_revision") for q in x.get("citations",[]))]
    distinct={(q["case_key"],q["case_revision"]) for x in refs for q in x.get("citations",[]) if q.get("relationship") in ("same_known_post","exact_official_card_reference") and q.get("case_key") and q.get("case_revision")}
    missing=r.get("missing_exact_refs");topics=r.get("topic_activity")
    # Distinguish no authorized channels from zero matching observed messages.
    return dict(unit="messages",available=r["available"],reason=r["reason"],window_seconds=r.get("window_seconds",900),eligible_public_channels=r["eligible_sources"],
                inspected_messages=r["examined"],admitted_pointers=r["lead_count"],admitted_ratio=ratio(r["lead_count"],r["examined"]) if r["available"] else None,
                short_pointers=r["short_leads"],attention_counts=r["attention_counts"],
                displayed_pointer_count=len(r["rows"]),displayed_exact_reference_messages=len(refs),
                exact_reference_ratio_in_displayed=ratio(len(refs),len(r["rows"])) if r["available"] else None,
                displayed_distinct_current_case_versions=len(distinct),same_text_copy_count=r["copy_count_sample"],
                excluded_message_reasons=r.get("diagnostics",{}),repeated_known_targets=r["reference_activity"]["repeated_target_count"],
                observed_topic_count=topics["topic_count"] if topics else None,topic_comparison=r.get("topic_comparison"),collector_health=r.get("collector_health"),missing_exact_targets=missing["target_count"] if missing and r["available"] else None,missing_exact_skipped=missing["skipped"] if missing and r["available"] else None,
                bounded_scan=r.get("examined_limit_reached",False),citation_scan_truncated=r.get("citation_scan_truncated",False),
                coverage_complete=False,confirmed_events=None,independent_confirmations=None)

def _selection(s):
    pool=s["internal_qualified_pool"]
    with_evidence=sum(r["typed_statement_count"]>0 for r in pool)
    return dict(unit="case_versions",candidate_pool=s["candidate_pool"],qualified=s["qualified"],
                qualified_ratio=ratio(s["qualified"],s["candidate_pool"]),qualified_with_typed_statements=with_evidence,
                typed_support_ratio_among_qualified=ratio(with_evidence,s["qualified"]),
                top_count=len(s["top"]),top_ratio_among_qualified=ratio(len(s["top"]),s["qualified"]),
                drop_reasons=s["drops"],qualification_by_genre=s["qualification_counts"],pool_limited=s["pool_limited"],
                priority_counts=dict(sorted(Counter(r["priority"] for r in pool).items())),
                conflict_count=sum(bool(r["conflict"]) for r in pool),
                known_h_count=sum(r["H"] is not None for r in pool),
                complete_c_count=sum(not r["C_incomplete"] for r in pool),
                corrections_in_pool=s["correction_count"],corrections_in_top=s["selected_corrections"],
                old_desk_visible=s["legacy_visible_all"],common_current_versions=s["legacy_common_count"],new_only_top=len(s["new_only_top"]),
                reference_attention=s.get("reference_attention"),true_precision=None,true_recall=None,publication_ready_count=None,coverage_complete=False)

def _valid_result(job,basis):
    # A recorded 'done' state alone is not sufficient. Current exact input,
    # typed result shape and scope are checked before counting completion.
    if job["operation"] not in EXECUTABLE or not isinstance(job.get("result"),str) or len(job["result"])>4096:return False
    try:r=json.loads(job["result"])
    except (ValueError,TypeError):return False
    status="local_snapshot_rechecked" if job["operation"]==REVALIDATE else "local_context_rechecked"
    expected=dict(status=status,projection=basis["projection"],plan_digest=basis["plan_digest"],
                  context_digest=basis["context"]["digest"] if basis["context"] else None,
                  typed_fact_count=len(basis["card"]["facts"]),context_count=len(basis["context"]["mechanic_context"]) if basis["context"] else 0,
                  publication_ready=False,confirmed_event=False)
    return r==expected

def _last_cycle(row):
    if not isinstance(row,dict) or type(row.get("ts")) is not int:return None
    s=row.get("summary")
    if not isinstance(s,dict) or s.get("schema")!="local_investigation_cycle.v1" or s.get("publication_ready") is not False or s.get("external_calls")!=0:return None
    keys=("discovered","examined","admitted")
    if any(type(s.get(k)) is not int or not 0<=s[k]<=20 for k in keys) or not s["admitted"]<=s["examined"]<=s["discovered"]:return None
    worker=s.get("worker_states")
    if not isinstance(worker,dict) or any(type(v) is not int or not 0<=v<=50 for v in worker.values()):return None
    return dict(timestamp=row["ts"],candidate_count=s["discovered"],examined_count=s["examined"],admissions=s["admitted"],
                done_local_steps=worker.get("done",0),external_calls=0,historical_fixture_cycle=True)

def _queue(app,c,now,path,enabled,selection):
    empty=dict(unit="case_versions_and_jobs",state="disabled" if not enabled else "not_initialized",current_case_sample=None,
               recorded_case_count=None,recorded_job_count=None,recorded_job_states=None,current_job_states=None,current_local_completion_ratio=None,
               selected_case_queue_match=None,current_local_elapsed_seconds=None,recorded_cycle_count=None,last_recorded_cycle=None,storage_capacity=None,coverage_complete=False)
    if not enabled or not path.is_file():return empty
    selected={r["event_id"]:r for r in selection["top"]}
    try:stored=ObservedQueue(path,initialize=False).analytics_snapshot(list(selected),QUEUE_LIMIT)
    except (sqlite3.Error,OSError,ValueError,TypeError):return dict(empty,state="unavailable")
    sample=set(stored["sample_keys"]);checks={};fetched={}
    for key,old in stored["combined"].items():
        # Separate queue and evidence snapshots are not one transaction.
        # Results recorded after the held source clock are not counted.
        if type(old.get("observed_at")) is not int or not 1<=old["observed_at"]<=now:
            checks[key]="check_unknown";continue
        try:
            basis=read_current_basis(app,c,key,now)
            if basis is None:state="source_unavailable"
            elif old["state"]!="active" or basis["fingerprint"]!=old["fingerprint"] or basis["projection"]!=old["projection"] or basis["revision"]!=old["revision"] or basis["plan_digest"]!=old["plan_digest"]:state="basis_changed"
            else:state="current";fetched[key]=basis
        except (sqlite3.Error,ValueError,TypeError,KeyError,AttributeError,OverflowError):state="check_unknown"
        checks[key]=state
    sampled_states=Counter(checks[k] for k in sample)
    job_states=Counter();blocked=Counter();elapsed=[];elapsed_missing=0;executable=0;done=0;invalid=0;noncurrent_jobs=0
    for key in sample:
        jobs=stored["jobs"][key]
        if checks[key]!="current":noncurrent_jobs+=len(jobs);continue
        basis=fetched[key];old=stored["combined"][key]
        planned={x["operation"]:x for x in basis["plan"]["tasks"]}
        seen=set()
        for job in jobs:
            op=job["operation"];state=job["state"]
            if (job["case_key"]!=key or job["generation"]!=old["generation"] or job["revision"]!=basis["revision"] or
                job["fingerprint"]!=basis["fingerprint"] or type(job["updated"]) is not int or not 1<=job["updated"]<=now or op in seen or op not in OPERATIONS|{REVALIDATE} or
                op!=REVALIDATE and op not in planned or state not in STATES):
                job_states["invalid_record"]+=1;invalid+=1;continue
            seen.add(op)
            eligible=op==REVALIDATE or (op=="review_local_mechanic_context" and planned[op]["state"]=="local_ready")
            if eligible:executable+=1
            if not eligible and state not in ("blocked","superseded","done"):
                job_states["invalid_record"]+=1;invalid+=1;continue
            if state=="done":
                if not eligible or not _valid_result(job,basis):
                    job_states["invalid_result"]+=1;invalid+=1;continue
                done+=1
                qts,dts=stored["timing"].get(job["id"],(None,None))
                if type(qts) is int and type(dts) is int and 0<qts<=dts<=now:elapsed.append(dts-qts)
                else:elapsed_missing+=1
            elif state=="running" and (type(job["lease_until"]) is not int or job["lease_until"]<=now):state="expired_lease"
            elif state=="blocked":
                reason=planned.get(op,{}).get("reason") if not eligible else "local_retry_or_resource_block"
                blocked[reason if isinstance(reason,str) else "unknown"]+=1
            job_states[state]+=1
    matched=Counter()
    for key,ranked in selected.items():
        if key not in stored["combined"]:matched["not_in_queue"]+=1;continue
        state=checks[key]
        if state=="current" and fetched[key]["projection"]==ranked["projection_token"] and fetched[key]["revision"]==ranked["revision"]:matched["current_exact_match"]+=1
        elif state=="check_unknown":matched["unknown"]+=1
        else:matched["stale_or_different"]+=1
    # Zero measured seconds is valid for a completed same-second job; an
    # empty denominator is null. Queue delay is not CPU time or provider SLA.
    timing=dict(completed_with_timestamps=len(elapsed),completed_without_valid_timestamps=elapsed_missing,median=median(elapsed) if elapsed else None,
                maximum=max(elapsed) if elapsed else None,unit="whole_seconds_queued_to_done",provider_latency=False)
    last=_last_cycle(stored["last_cycle"])
    if last and not 1<=last["timestamp"]<=now:last=None
    return dict(empty,state="available",recorded_case_count=stored["case_count"],recorded_job_count=stored["job_count"],recorded_job_states=dict(sorted(stored["recorded"].items())),
                current_case_sample=dict(sampled=len(sample),states=dict(sorted(sampled_states.items())),limited=stored["case_count"]>len(sample),noncurrent_generation_jobs_not_counted=noncurrent_jobs),
                current_job_states=dict(sorted(job_states.items())),current_executable_jobs=executable,current_completed_local_jobs=done,invalid_current_job_records=invalid,
                current_local_completion_ratio=ratio(done,executable),current_blocked_reasons=dict(sorted(blocked.items())),
                selected_case_queue_match=dict(total=len(selected),states=dict(sorted(matched.items())),current_match_ratio=ratio(matched["current_exact_match"],len(selected))),
                current_local_elapsed_seconds=timing,recorded_cycle_count=stored["cycle_count"],last_recorded_cycle=last,storage_capacity=stored["capacity"])

def read_observed_analytics(app,c,now,queue_path,queue_enabled):
    _require_snapshot(c,now)
    if type(queue_enabled) is not bool:raise ValueError("queue_enabled")
    radar=read_radar_intake(app,c,now,compare=True)
    selection=read_observed_ranking(app,c,now,include_pool=True,intake=radar)
    return dict(schema=SCHEMA,mode="local_fixture_snapshot",as_of=now,production_data=False,main_snapshot_query_only=True,separate_queue_snapshot=True,
                source_coverage=_source_coverage(app,c,now),radar=_radar(radar),ranking=_selection(selection),
                investigations=_queue(app,c,now,Path(queue_path),queue_enabled,selection),
                cost=dict(model_calls_in_this_analytics_read=0,network_calls_in_this_analytics_read=0,usd_in_this_analytics_read=0,live_24h_usd=None,live_budget_usage=None),
                historical_cohort_attested=False,live_accuracy_known=False,publication_ready=False,main_stream_writes=0)
