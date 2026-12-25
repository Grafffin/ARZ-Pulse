"""P61: bounded, archive-only export of synthetic local cycle summaries.

Selection is one read-only SQLite snapshot. The latest recorded cycle is a
scheduling anchor and is never selected; the archive is not a rotation permit,
a current case observation, a completeness certificate, or a scheduler.
"""
import gzip
import hashlib
import json
import os
import re
import sqlite3
import zlib
from contextlib import closing
from pathlib import Path
from storage.writer import ArchiveError,write_fixture_archive,_open_regular,_encode
from .observed_queue import ObservedQueue,validate_cycle_summary,_now,MAX_CYCLES

SCHEMA="historical_local_cycle_archive.v1"
MAX_BATCH=100
MAX_BYTES=2*1024*1024
MAX_SUMMARY_BYTES=4096
MIN_AGE=86400
MAX_SEQ=2**63-1
RECEIPT={"archive","sha256_uncompressed","raw_bytes","rows","durable","reused","database_rows_deleted","authorization"}
FIELDS={"schema","mode","seq","recorded_at","summary","source_summary_sha256","record_sha256","historical_observation_only","publication_ready"}
# State vocabulary is deliberately narrower than the generic queue summary
# validator: no arbitrary lower-case strings can pass through an archive.
SYNC={"queued","duplicate","generation_conflict","stale_input","capacity_blocked"}
ADMISSION=SYNC|{"source_changed_before_admission","local_admission_rejected"}
WORK=SYNC|{"idle","source_unavailable","done","lease_or_generation_lost","retry","blocked"}
REFRESH=SYNC|{"source_unavailable","local_check_unavailable"}

def _int(v,a,b):return type(v) is int and a<=v<=b
def _canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
def _sha(data):return hashlib.sha256(data).hexdigest()
def _source_summary(value):return json.dumps(value,sort_keys=True)
def _root(root):
    root=Path(root);marker=root/".archive-fixture"
    if root.is_symlink() or not root.is_dir() or marker.is_symlink() or not marker.is_file():raise ArchiveError("not_an_isolated_fixture_directory")
    return root

def _validate_summary(summary):
    validate_cycle_summary(summary)
    for k,states,max_total in (("admission_states",ADMISSION,20),("worker_states",WORK,5),("refresh_states",REFRESH,20)):
        d=summary[k]
        if not set(d)<=states or any(v<1 for v in d.values()) or sum(d.values())>max_total:raise ValueError("archive_cycle_states")
    if summary["examined"]!=summary["discovered"] or sum(summary["admission_states"].values())!=summary["examined"] or summary["admission_states"].get("queued",0)!=summary["admitted"] or not 1<=sum(summary["worker_states"].values())<=5:raise ValueError("archive_cycle_count_consistency")
    return summary

def validate_record(r):
    try:
        if not isinstance(r,dict) or set(r)!=FIELDS or r["schema"]!=SCHEMA or r["mode"]!="synthetic_fixture" or r["historical_observation_only"] is not True or r["publication_ready"] is not False:return False
        if not _int(r["seq"],1,MAX_SEQ) or not _int(r["recorded_at"],1,4102444800):return False
        summary=_validate_summary(r["summary"]);source=_source_summary(summary).encode()
        if len(source)>MAX_SUMMARY_BYTES or r["source_summary_sha256"]!=_sha(source):return False
        return r["record_sha256"]==_sha(_canonical({k:v for k,v in r.items() if k!="record_sha256"}).encode())
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):return False

def _record(row):
    seq,ts,raw=row
    try:
        if not _int(seq,1,MAX_SEQ) or not _int(ts,1,4102444800) or not isinstance(raw,str) or len(raw.encode())>MAX_SUMMARY_BYTES:raise ValueError("archive_cycle_row")
        summary=_validate_summary(json.loads(raw))
        # The queue's exact serialization, not merely equivalent JSON. This
        # makes source-row comparison reproducible and rejects duplicate keys.
        if raw!=_source_summary(summary):raise ValueError("archive_cycle_noncanonical_source")
        r=dict(schema=SCHEMA,mode="synthetic_fixture",seq=seq,recorded_at=ts,summary=summary,
            source_summary_sha256=_sha(raw.encode()),historical_observation_only=True,publication_ready=False)
        r["record_sha256"]=_sha(_canonical(r).encode())
        return r
    except (ValueError,TypeError,KeyError,RecursionError,AttributeError,OverflowError) as e:raise ArchiveError("invalid_historical_cycle") from e

def select_historical_cycles(queue,now,*,age=MIN_AGE,limit=MAX_BATCH,after=None):
    """Select aged terminal summaries in bounded seq order; retain last cycle."""
    _now(now)
    if not isinstance(queue,ObservedQueue) or queue.path.is_symlink() or not queue.path.is_file():raise ArchiveError("fixture_queue_required")
    if not _int(age,MIN_AGE,365*86400) or not _int(limit,1,MAX_BATCH):raise ValueError("archive_bounds")
    if after is None:after=0
    if not _int(after,0,MAX_SEQ):raise ValueError("archive_cursor")
    with queue._read() as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='observed_cycles'").fetchone():return dict(records=[],anchor=None,more=False,next_cursor=None,state="not_initialized")
        # Validate all bounded row metadata, not arbitrary-sized summaries.
        meta=c.execute("""SELECT seq,ts,typeof(summary),length(CAST(summary AS BLOB))
            FROM observed_cycles ORDER BY seq LIMIT ?""",(MAX_CYCLES+1,)).fetchall()
        if len(meta)>MAX_CYCLES:raise ArchiveError("cycle_storage_bound")
        if not meta:return dict(records=[],anchor=None,more=False,next_cursor=None,state="empty")
        prev_seq=prev_ts=0
        for seq,ts,kind,n in meta:
            if not _int(seq,prev_seq+1,MAX_SEQ) or not _int(ts,max(1,prev_ts),now) or kind!="text" or not _int(n,1,MAX_SUMMARY_BYTES):raise ArchiveError("invalid_cycle_metadata")
            prev_seq,prev_ts=seq,ts
        anchor_seq=meta[-1][0]
        if after>anchor_seq:raise ValueError("archive_cursor_after_anchor")
        latest=c.execute("SELECT seq,ts,summary FROM observed_cycles WHERE seq=?",(anchor_seq,)).fetchone()
        anchor=_record(latest)
        rows=c.execute("""SELECT seq,ts,summary FROM observed_cycles
            WHERE seq>? AND seq<? AND ts<=? ORDER BY seq LIMIT ?""",(after,anchor_seq,now-age,limit+1)).fetchall()
        records=[_record(row) for row in rows[:limit]]
        more=len(rows)>limit
    return dict(records=records,anchor={k:anchor[k] for k in ("seq","recorded_at","record_sha256")},more=more,
                next_cursor=records[-1]["seq"] if more else None,state="selected" if records else "empty")

def _wrappers(records):
    if not isinstance(records,list) or not 1<=len(records)<=MAX_BATCH:raise ArchiveError("archive_batch_bounds")
    seen=set();rows=[];ordered=[]
    for r in records:
        if not validate_record(r) or r["seq"] in seen:raise ArchiveError("invalid_or_duplicate_cycle")
        seen.add(r["seq"]);ordered.append((r["seq"],r["recorded_at"]))
        rows.append(dict(mode="synthetic_fixture",fixture_id="fixture-cycle-"+str(r["seq"]),revision=1,payload=_canonical(r)))
    if any(b[1]<a[1] for a,b in zip(sorted(ordered),sorted(ordered)[1:])):raise ArchiveError("cycle_time_regression")
    if len(_encode(rows))>MAX_BYTES:raise ArchiveError("archive_byte_limit")
    return rows

def archive_historical_cycles(queue,root,now,*,mode,age=MIN_AGE,limit=MAX_BATCH,after=None):
    if mode!="synthetic_fixture":raise ArchiveError("fixture_mode_required")
    root=_root(root);selected=select_historical_cycles(queue,now,age=age,limit=limit,after=after)
    result=dict(state=selected["state"],rows=len(selected["records"]),anchor=selected["anchor"],more=selected["more"],next_cursor=selected["next_cursor"],
                database_rows_deleted=0,publication_ready=False,receipt=None)
    if not selected["records"]:return result
    receipt=write_fixture_archive(root,_wrappers(selected["records"]),mode=mode,db_growth_bytes=0)
    verified=verify_cycle_archive(root,receipt)
    if verified["rows"]!=result["rows"]:raise ArchiveError("archive_replay_mismatch")
    return dict(result,state="verified_archive_candidate",receipt=receipt)

def verify_cycle_archive(root,receipt):
    """Bounded exact canonical replay in memory only, never restore live work."""
    root=_root(root)
    if not isinstance(receipt,dict) or set(receipt)!=RECEIPT or receipt["authorization"]!="fixture_only" or receipt["durable"] is not True or type(receipt["reused"]) is not bool or type(receipt["database_rows_deleted"]) is not int or receipt["database_rows_deleted"]!=0 or not _int(receipt["rows"],1,MAX_BATCH) or not _int(receipt["raw_bytes"],1,MAX_BYTES):raise ArchiveError("invalid_archive_receipt")
    sha=receipt["sha256_uncompressed"]
    if not isinstance(sha,str) or not re.fullmatch(r"[a-f0-9]{64}",sha) or receipt["archive"]!="archive-fixture-"+sha+".jsonl.gz":raise ArchiveError("invalid_archive_name")
    try:
        with _open_regular(root/receipt["archive"]) as raw:
            if os.fstat(raw.fileno()).st_size>MAX_BYTES+MAX_BYTES//16+65536:raise ArchiveError("archive_compressed_limit")
            with gzip.GzipFile(fileobj=raw) as stream:body=stream.read(receipt["raw_bytes"]+1)
        if len(body)!=receipt["raw_bytes"] or _sha(body)!=sha:raise ArchiveError("archive_digest_mismatch")
        lines=body.splitlines()
        if len(lines)!=receipt["rows"]:raise ArchiveError("archive_row_count")
        rows=[json.loads(line) for line in lines]
        if any(not isinstance(x,dict) or set(x)!={"mode","fixture_id","revision","payload"} or not isinstance(x["payload"],str) for x in rows):raise ArchiveError("archive_wrapper_shape")
        records=[json.loads(x["payload"]) for x in rows]
        if _encode(_wrappers(records))!=body:raise ArchiveError("noncanonical_archive")
        expected=sorted((r["seq"],r["recorded_at"],_source_summary(r["summary"]),r["source_summary_sha256"]) for r in records)
        with closing(sqlite3.connect(":memory:")) as c:
            c.execute("CREATE TABLE historical_cycles(seq INTEGER PRIMARY KEY,ts INTEGER NOT NULL,summary TEXT NOT NULL,source_hash TEXT NOT NULL)")
            c.executemany("INSERT INTO historical_cycles VALUES(?,?,?,?)",expected)
            if c.execute("SELECT seq,ts,summary,source_hash FROM historical_cycles ORDER BY seq").fetchall()!=expected:raise ArchiveError("archive_replay_mismatch")
        return dict(state="verified_historical_replay",rows=len(records),sha256_uncompressed=sha,latest_current_cycle_verified=False,
                    database_rows_deleted=0,publication_ready=False)
    except (OSError,ValueError,TypeError,KeyError,EOFError,sqlite3.Error,RecursionError,zlib.error) as e:raise ArchiveError("archive_validation_failed") from e
