"""Pure P65 proposed shadow stop gates. No service access or activation.

Inputs are bounded counters from one separately authorized paired experiment
(or synthetic fixture). A technical result is not live proof or permission.
Unknown counters never become zero, and paired hashes must match.
"""
import argparse,json,re
from storage.policy import Snapshot,Reservation,decide,GIB
from ops.local_release_preflight import MEMORY_LIMIT,MEMORY_SOFT,FRESH_SECONDS
SCHEMA="shadow_pair_aggregate.v1"
MAX_SOURCES=8
MAX_CASES=200
ZERO_FIELDS=("false_character_links","false_event_merges","stale_results_shown","unsupported_fact_promoted","publication_attempts",
             "new_external_reads","new_model_calls","new_paid_micro","legacy_output_writes")
FIELDS={"schema","mode","observed_at","window_start","window_end","source_policy_sha256","baseline_input_sha256","candidate_input_sha256",
        "baseline_code_sha256","candidate_code_sha256","source_count","eligible_case_count","baseline_seen","candidate_seen","independently_reviewed",
        "typed_research_count","blocked_or_unknown_count","baseline_legacy_p95_ms","candidate_legacy_p95_ms","legacy_probe_count",
        "baseline_oldest_queue_seconds","candidate_oldest_queue_seconds","memory_peak_bytes","memory_max_bytes","data_bytes","free_bytes","reserved_growth_bytes",
        *ZERO_FIELDS}
def _int(v,a=0,b=2**63-1):return type(v) is int and a<=v<=b
def _hash(v):return isinstance(v,str) and bool(re.fullmatch(r"[a-f0-9]{64}",v))
def _snapshot(s):
    if s is None:return
    if not isinstance(s,dict) or set(s)!=FIELDS or s["schema"]!=SCHEMA or s["mode"] not in ("synthetic_fixture","declared_authorized_shadow"):raise ValueError("invalid_shadow_pair")
    if any(not _int(s[k],1,4102444800) for k in ("observed_at","window_start","window_end")):raise ValueError("shadow_time")
    if not s["window_start"]<s["window_end"]<=s["observed_at"] or s["window_end"]-s["window_start"]>7*86400:raise ValueError("shadow_window")
    for k in ("source_policy_sha256","baseline_input_sha256","candidate_input_sha256","baseline_code_sha256","candidate_code_sha256"):
        if s[k] is not None and not _hash(s[k]):raise ValueError("shadow_hash")
    for k in FIELDS-{"schema","mode","observed_at","window_start","window_end","source_policy_sha256","baseline_input_sha256","candidate_input_sha256","baseline_code_sha256","candidate_code_sha256"}:
        if s[k] is not None and not _int(s[k]):raise ValueError("shadow_counter")
    n=s["eligible_case_count"]
    if n is not None:
        for k in ("baseline_seen","candidate_seen","independently_reviewed","typed_research_count","blocked_or_unknown_count"):
            if s[k] is not None and s[k]>n:raise ValueError("shadow_denominator")
        if s["typed_research_count"] is not None and s["blocked_or_unknown_count"] is not None and s["typed_research_count"]+s["blocked_or_unknown_count"]>n:raise ValueError("shadow_partition")
    if s["independently_reviewed"] is not None and any(s[k] is not None and s[k]>s["independently_reviewed"] for k in ZERO_FIELDS[:4]):raise ValueError("shadow_critical_denominator")

def evaluate(now,*,pair=None,expected_source_policy_sha256=None,expected_baseline_code_sha256=None,expected_candidate_code_sha256=None):
    if not _int(now,1,4102444800):raise ValueError("shadow_now")
    for v in (expected_source_policy_sha256,expected_baseline_code_sha256,expected_candidate_code_sha256):
        if v is not None and not _hash(v):raise ValueError("expected_shadow_identity")
    _snapshot(pair);g={}
    def gate(k,state,reason):g[k]={"state":state,"reason":reason}
    names=("freshness","exact_identity","same_input","bounded_cohort","review_coverage","critical_safety","no_new_calls_or_writes","legacy_latency","legacy_queue","memory","storage")
    if pair is None:
        for k in names:gate(k,"unknown","no_authorized_pair_aggregate")
    else:
        s=pair
        fresh=0<=now-s["observed_at"]<=FRESH_SECONDS
        gate("freshness","pass" if fresh else "blocked","fresh_aggregate" if fresh else "stale_or_future")
        pairs=((s["source_policy_sha256"],expected_source_policy_sha256),(s["baseline_code_sha256"],expected_baseline_code_sha256),(s["candidate_code_sha256"],expected_candidate_code_sha256))
        if any(a is not None and b is not None and a!=b for a,b in pairs):gate("exact_identity","blocked","source_scope_or_code_drift")
        elif any(a is None or b is None for a,b in pairs):gate("exact_identity","unknown","reviewed_identity_missing")
        else:gate("exact_identity","pass","exact_reviewed_identity")
        a,b=s["baseline_input_sha256"],s["candidate_input_sha256"]
        gate("same_input","unknown" if a is None or b is None else "pass" if a==b else "blocked","exact_same_observation_digest" if a is not None and a==b else "input_mismatch_or_missing")
        n=s["eligible_case_count"];source=s["source_count"];counts=(s["baseline_seen"],s["candidate_seen"])
        if source is not None and not 1<=source<=MAX_SOURCES or n is not None and not 1<=n<=MAX_CASES:
            gate("bounded_cohort","blocked","outside_proposed_shadow_bounds")
        elif n is None or source is None or any(v is None for v in counts):gate("bounded_cohort","unknown","cohort_or_count_missing")
        elif counts!=(n,n):gate("bounded_cohort","unknown","paired_processing_incomplete")
        else:gate("bounded_cohort","pass","same_bounded_case_count")
        rev=s["independently_reviewed"];typed=s["typed_research_count"];blocked=s["blocked_or_unknown_count"]
        if n is None or rev is None or typed is None or blocked is None or rev!=n or typed+blocked!=n or n==0:
            gate("review_coverage","unknown","incomplete_independent_review_or_partition")
        else:gate("review_coverage","pass","all_sampled_cases_accounted_not_market_accuracy")
        for name,fields in (("critical_safety",ZERO_FIELDS[:4]),("no_new_calls_or_writes",ZERO_FIELDS[4:])):
            values=[s[k] for k in fields]
            if any(v is not None and v>0 for v in values):gate(name,"blocked","nonzero_critical_counter")
            elif any(v is None for v in values):gate(name,"unknown","critical_counter_missing")
            else:gate(name,"pass","observed_zero_in_declared_sample")
        p,q,probe=s["baseline_legacy_p95_ms"],s["candidate_legacy_p95_ms"],s["legacy_probe_count"]
        if p is None or q is None or probe is None or probe<10:gate("legacy_latency","unknown","paired_latency_sample_insufficient")
        else:
            ok=q<=p+max(50,p//4)
            gate("legacy_latency","pass" if ok else "blocked","proposed_latency_headroom" if ok else "legacy_latency_regression")
        a,b=s["baseline_oldest_queue_seconds"],s["candidate_oldest_queue_seconds"]
        if a is None or b is None:gate("legacy_queue","unknown","queue_age_missing")
        else:gate("legacy_queue","pass" if b<=a+300 else "blocked","proposed_queue_age_headroom" if b<=a+300 else "queue_age_regression")
        a,b=s["memory_peak_bytes"],s["memory_max_bytes"]
        if b is not None and b!=MEMORY_LIMIT or a is not None and a>=MEMORY_SOFT:gate("memory","blocked","proposed_memory_headroom_exhausted")
        elif a is None or b is None:gate("memory","unknown","memory_peak_missing")
        else:gate("memory","pass","proposed_memory_headroom")
        disk=s["data_bytes"],s["free_bytes"],s["reserved_growth_bytes"]
        if any(v is None for v in disk):gate("storage","unknown","disk_inventory_missing")
        else:
            data,free,reserve=disk
            allowed=decide(Snapshot(data,free),Reservation(reserve,0,0))["ingest_allowed"]
            gate("storage","pass" if allowed else "blocked","storage_watermarks_fit" if allowed else "storage_watermark_blocked")
    states={v["state"] for v in g.values()}
    state="stop_new_shadow" if "blocked" in states else "incomplete" if "unknown" in states else "technical_sample_checks_satisfied"
    return dict(schema="local_shadow_gate.v1",reviewed_at=now,input_mode=pair["mode"] if pair else "no_live_input",state=state,gates=g,
        proposed_thresholds_not_approved=True,independent_live_quality_established=False,seven_day_acceptance_complete=False,
        leave_legacy_collector_untouched=True,external_calls=0,production_deploy_authorized=False,shadow_activation_authorized=False,publication_ready=False)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--now",type=int,required=True);a=p.parse_args()
    print(json.dumps(evaluate(a.now),ensure_ascii=False,indent=2))
