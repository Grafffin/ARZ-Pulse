"""P62 offline release gates; consumes only explicitly obtained aggregates.

No SSH, service commands, database reads, credential fields, network,
configuration changes, deploy or activation. A green report is technical
evidence for the owner, never permission to execute a release.
"""
import argparse,hashlib,io,json,re,zipfile
from pathlib import Path
from ops.build_local_candidate import _read_archive,_check_bytes,MANIFEST
from ops.local_release_manifest import FLAGS
from ops.local_pilot_capacity import LIMITS,capacity_envelope
from storage.policy import Snapshot,Reservation,decide,GIB

SCHEMA="local_release_preflight.v1"
TIME_MAX=4102444800
FRESH_SECONDS=300
BACKUP_MAX_AGE=3600
MEMORY_LIMIT=2*GIB
MEMORY_SOFT=MEMORY_LIMIT*8//10
HASH_FIELDS=("installed_source_manifest_sha256","db_schema_sha256","source_policy_sha256")
SNAP_FIELDS={"schema","mode","observed_at",*HASH_FIELDS,"service_active","panel_unauth_http","health_http","diagnostic_http",
             "legacy_contract_passed","memory_current_bytes","memory_max_bytes","data_bytes","free_bytes","reserved_install_bytes",
             "preview_flags","local_queue_counts","retro_state"}
BACKUP_FIELDS={"schema","mode","created_at",*HASH_FIELDS,"archive_sha256","integrity_ok","restore_copy_verified","source_unchanged","complete"}
CAND_FIELDS={"kind","files","uncompressed_bytes","archive_bytes","archive_sha256","candidate_manifest_sha256","flags_default_off","production_deploy_authorized"}
RETRO={"completed_valid_aggregate","not_run","blocked_before_requests","unknown"}
GATE_IDS=("candidate","snapshot_freshness","baseline_identity","service_health","legacy_contract","flags_off",
          "memory","storage","queue_row_bounds","retro_documented","backup")
def _int(v,a=0,b=2**63-1):return type(v) is int and a<=v<=b
def _hash(v):return isinstance(v,str) and bool(re.fullmatch(r"[a-f0-9]{64}",v))
def _bool(v):return type(v) is bool
def _optional(v,pred):return v is None or pred(v)
def _canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def manifest_digest(manifest):return hashlib.sha256(_canonical(manifest)).hexdigest()

def verified_candidate(path):
    data=_read_archive(path);report=_check_bytes(data)
    with zipfile.ZipFile(io.BytesIO(data)) as z:manifest=json.loads(z.read(MANIFEST))
    return dict(report,candidate_manifest_sha256=manifest_digest(manifest))

def _candidate(c):
    if not isinstance(c,dict) or set(c)!=CAND_FIELDS or c["kind"]!="source_code_only" or c["production_deploy_authorized"] is not False or c["flags_default_off"]!=FLAGS or any(type(v) is not bool for v in c["flags_default_off"].values()) or not _int(c["files"],1,1000) or not _int(c["uncompressed_bytes"],1,32*1024*1024) or not _int(c["archive_bytes"],1,32*1024*1024) or not all(_hash(c[k]) for k in ("archive_sha256","candidate_manifest_sha256")):raise ValueError("invalid_candidate_report")

def _baseline(b):
    if b is None:return
    if not isinstance(b,dict) or set(b)!=set(HASH_FIELDS) or any(not _hash(b[k]) for k in HASH_FIELDS):raise ValueError("invalid_reviewed_baseline")

def _snapshot(s):
    if s is None:return
    if not isinstance(s,dict) or set(s)!=SNAP_FIELDS or s["schema"]!="release_aggregate_snapshot.v1" or s["mode"] not in ("synthetic_fixture","declared_authorized_read_only") or not _int(s["observed_at"],1,TIME_MAX):raise ValueError("invalid_release_snapshot")
    if any(not _optional(s[k],_hash) for k in HASH_FIELDS):raise ValueError("invalid_installed_hash")
    if any(not _optional(s[k],_bool) for k in ("service_active","legacy_contract_passed")):raise ValueError("invalid_health_bool")
    if any(not _optional(s[k],lambda x:_int(x,100,599)) for k in ("panel_unauth_http","health_http","diagnostic_http")):raise ValueError("invalid_http_status")
    if any(not _optional(s[k],_int) for k in ("memory_current_bytes","memory_max_bytes","data_bytes","free_bytes","reserved_install_bytes")):raise ValueError("invalid_resource_counter")
    flags=s["preview_flags"];counts=s["local_queue_counts"]
    if not isinstance(flags,dict) or set(flags)!=set(FLAGS) or any(not _optional(v,_bool) for v in flags.values()):raise ValueError("invalid_preview_flags")
    if not isinstance(counts,dict) or set(counts)!=set(LIMITS) or any(not _optional(v,_int) for v in counts.values()):raise ValueError("invalid_queue_counts")
    if s["retro_state"] not in RETRO:raise ValueError("invalid_retro_state")

def _backup(b):
    if b is None:return
    if not isinstance(b,dict) or set(b)!=BACKUP_FIELDS or b["schema"]!="release_backup_aggregate.v1" or b["mode"] not in ("synthetic_fixture","declared_authorized_read_only") or not _int(b["created_at"],1,TIME_MAX):raise ValueError("invalid_backup")
    if any(not _optional(b[k],_hash) for k in (*HASH_FIELDS,"archive_sha256")) or any(not _optional(b[k],_bool) for k in ("integrity_ok","restore_copy_verified","source_unchanged","complete")):raise ValueError("invalid_backup_evidence")

def evaluate(candidate,now,*,snapshot=None,reviewed_baseline=None,backup=None,shadow_interval=900,shadow_days=7,
             max_new_cases=None,max_new_generations=None,max_log_rows=None):
    """Technical gates only, never authorization. Unknown is not success."""
    _candidate(candidate);_snapshot(snapshot);_baseline(reviewed_baseline);_backup(backup)
    if not _int(now,1,TIME_MAX):raise ValueError("invalid_review_time")
    gates={}
    def gate(name,state,reason):gates[name]={"state":state,"reason":reason}
    gate("candidate","pass","source_only_candidate_report_shape_and_flags_off")
    # 'declared' is deliberate: this pure function cannot verify collection
    # authority, source host, or freshness beyond supplied timestamps.
    if snapshot is None:
        for name in GATE_IDS[1:]:gate(name,"unknown","live_evidence_missing")
        row_counts=dict.fromkeys(LIMITS)
    else:
        s=snapshot;row_counts=s["local_queue_counts"]
        age=now-s["observed_at"]
        gate("snapshot_freshness","pass" if 0<=age<=FRESH_SECONDS else "blocked","fresh_aggregate" if 0<=age<=FRESH_SECONDS else "stale_or_future_aggregate")
        if reviewed_baseline is None or any(s[k] is None for k in HASH_FIELDS):gate("baseline_identity","unknown","exact_reviewed_installed_identity_missing")
        else:
            match=all(s[k]==reviewed_baseline[k] for k in HASH_FIELDS)
            gate("baseline_identity","pass" if match else "blocked","baseline_matches" if match else "installed_code_schema_or_policy_drift")
        fields=(s["service_active"],s["panel_unauth_http"],s["health_http"],s["diagnostic_http"])
        if any(value is not None and value!=expected for value,expected in zip(fields,(True,401,200,200))):gate("service_health","blocked","service_or_route_unhealthy")
        elif any(v is None for v in fields):gate("service_health","unknown","service_or_route_evidence_missing")
        else:gate("service_health","pass","service_active_auth_and_health_expected")
        legacy=s["legacy_contract_passed"]
        gate("legacy_contract","pass" if legacy is True else "blocked" if legacy is False else "unknown","legacy_contract_verified" if legacy is True else "legacy_contract_failed_or_missing")
        flags=s["preview_flags"]
        gate("flags_off","blocked" if any(v is True for v in flags.values()) else "unknown" if any(v is None for v in flags.values()) else "pass",
             "all_preview_flags_off" if all(v is False for v in flags.values()) else "flag_enabled_or_unverified")
        current,limit=s["memory_current_bytes"],s["memory_max_bytes"]
        if limit is not None and limit!=MEMORY_LIMIT:gate("memory","blocked","memory_limit_not_expected_2gib")
        elif current is not None and current>=MEMORY_SOFT:gate("memory","blocked","proposed_memory_headroom_exhausted")
        elif current is None or limit is None:gate("memory","unknown","memory_measurement_missing")
        else:gate("memory","pass","2gib_limit_and_proposed_headroom")
        disk=(s["data_bytes"],s["free_bytes"],s["reserved_install_bytes"])
        if any(v is None for v in disk):gate("storage","unknown","inventory_or_install_reservation_missing")
        else:
            data,free,reserve=disk
            if reserve<candidate["uncompressed_bytes"]+candidate["archive_bytes"]:gate("storage","blocked","reservation_below_candidate_files_only")
            else:
                verdict=decide(Snapshot(data,free),Reservation(reserve,0,0))
                gate("storage","pass" if verdict["archive_allowed"] and verdict["ingest_allowed"] else "blocked","storage_reservation_and_watermarks_fit" if verdict["archive_allowed"] and verdict["ingest_allowed"] else "storage_or_watermark_blocked")
        if any(v is not None and v>=LIMITS[k]*9//10 for k,v in row_counts.items()):gate("queue_row_bounds","blocked","existing_queue_headroom_exhausted")
        elif any(v is None for v in row_counts.values()):gate("queue_row_bounds","unknown","queue_aggregate_missing")
        else:gate("queue_row_bounds","pass","existing_queue_within_proposed_headroom")
        gate("retro_documented","unknown" if s["retro_state"]=="unknown" else "pass","retro_status_known_not_accuracy_proof" if s["retro_state"]!="unknown" else "retro_outcome_unknown")
        if backup is None:gate("backup","unknown","verified_backup_and_restore_missing")
        else:
            all_hashes=(*HASH_FIELDS,"archive_sha256");all_checks=("complete","integrity_ok","restore_copy_verified","source_unchanged")
            identity_mismatch=any(s[k] is not None and backup[k] is not None and s[k]!=backup[k] for k in HASH_FIELDS)
            if backup["mode"]!=s["mode"] or identity_mismatch or not 0<=now-backup["created_at"]<=BACKUP_MAX_AGE or any(backup[k] is False for k in all_checks):
                gate("backup","blocked","backup_stale_incomplete_or_identity_mismatch")
            elif any(backup[k] is None for k in (*all_hashes,*all_checks)) or any(s[k] is None for k in HASH_FIELDS):
                gate("backup","unknown","backup_evidence_missing")
            else:gate("backup","pass","matching_backup_and_copy_restore_report")
    states={g["state"] for g in gates.values()}
    tech="blocked" if "blocked" in states else "incomplete" if "unknown" in states else "technical_gates_satisfied"
    envelope=capacity_envelope(shadow_interval,shadow_days,row_counts,max_new_cases=max_new_cases,max_new_generations=max_new_generations,max_log_rows=max_log_rows)
    return dict(schema=SCHEMA,reviewed_at=now,candidate_archive_sha256=candidate["archive_sha256"],candidate_manifest_sha256=candidate["candidate_manifest_sha256"],
        input_mode=snapshot["mode"] if snapshot is not None else "no_live_input",technical_state=tech,gates=gates,shadow_capacity=envelope,
        proposed_thresholds_not_approved=True,live_verification_performed_by_this_tool=False,external_calls=0,
        owner_go_ahead_required=True,production_deploy_authorized=False,shadow_activation_authorized=False,publication_ready=False)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("candidate");p.add_argument("--now",type=int,required=True)
    args=p.parse_args()
    # CLI intentionally only generates no-live-input report; real aggregate
    # handling requires an explicitly authorized diagnosis, not arbitrary files.
    print(json.dumps(evaluate(verified_candidate(args.candidate),args.now),ensure_ascii=False,indent=2))
