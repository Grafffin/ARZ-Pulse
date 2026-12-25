"""P61: bounded archive of superseded *synthetic fixture* reference scans.

Archive-only preview, never a retention/deletion job. The read transaction
takes a consistent batch from the separately named local fixture queue. A
record remains historical and is never imported as evidence or live work.
"""
import gzip
import hashlib
import json
import re
import sqlite3
import zlib
from contextlib import closing
from pathlib import Path
from storage.writer import ArchiveError,write_fixture_archive,_open_regular,_encode
from .observed_queue import ObservedQueue,_now
from cases.brief.dependencies import digest
from .reference_research_queue import ReferenceResearchQueue,_case_identity,MAX_RESULT_BYTES,RETRY,REFRESH,UNKNOWN_REFRESH
from .reference_scan_result import historical_summary_matches_record

SCHEMA="historical_reference_archive.v1"
MAX_BATCH=100
MAX_BYTES=2*1024*1024
MIN_AGE=86400
REASONS={"observed":"historical_local_scan","coverage_unknown":"historical_coverage_unknown",
         "failed":"local_reference_read_failed","expired":"lease_expired","superseded":"case_generation_changed"}
FIELDS={"id","case_key","generation","revision","projection","plan_digest","fingerprint",
        "started","finished","due","state","reason","failure_streak","result"}
EXTRA={"schema","mode","historical_observation_only","current_reference_state_verified",
       "target_membership_reverified","publication_ready"}
RECEIPT={"archive","sha256_uncompressed","raw_bytes","rows","durable","reused","database_rows_deleted","authorization"}

def _int(v,a,b):return type(v) is int and a<=v<=b
def _canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
def _root(root):
    root=Path(root);marker=root/".archive-fixture"
    if root.is_symlink() or not root.is_dir() or marker.is_symlink() or not marker.is_file():raise ArchiveError("not_an_isolated_fixture_directory")
    return root

def validate_record(r):
    try:
        if not isinstance(r,dict) or set(r)!=FIELDS|EXTRA or r["schema"]!=SCHEMA or r["mode"]!="synthetic_fixture" or r["historical_observation_only"] is not True or any(r[k] is not False for k in ("current_reference_state_verified","target_membership_reverified","publication_ready")):return False
        _case_identity(r)
        if r["fingerprint"]!=digest([r["case_key"],r["revision"],r["projection"],r["plan_digest"]]):return False
        if not _int(r["id"],1,2**63-1) or not _int(r["started"],1,4102444800) or not _int(r["finished"],r["started"],4102444800) or not _int(r["due"],r["finished"],4102444800) or not _int(r["failure_streak"],0,3):return False
        state=r["state"];streak=r["failure_streak"];result=r["result"]
        if state not in REASONS or r["reason"]!=REASONS[state]:return False
        if state in ("observed","coverage_unknown"):
            if streak or not isinstance(result,dict) or len(_canonical(result).encode())>MAX_RESULT_BYTES or not historical_summary_matches_record(result,r) or result["observed_at"]!=r["started"] or (result["state"]=="available")!=(state=="observed"):return False
            delay=REFRESH if state=="observed" else UNKNOWN_REFRESH
        else:
            if result is not None or state in ("failed","expired") and not streak:return False
            delay=300 if state=="superseded" else RETRY[streak-1]
        return r["due"]==min(r["finished"]+delay,4102444800)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):return False

def _record(row):
    r=dict(row)
    if r.pop("lease") is not None or r.pop("lease_until") is not None or r.pop("result_oversized"):raise ArchiveError("invalid_terminal_reference_run")
    if r["result"] is not None:
        if not isinstance(r["result"],str):raise ArchiveError("invalid_reference_result")
        try:r["result"]=json.loads(r["result"])
        except (ValueError,TypeError,RecursionError) as e:raise ArchiveError("invalid_reference_result") from e
    r.update(schema=SCHEMA,mode="synthetic_fixture",historical_observation_only=True,
             current_reference_state_verified=False,target_membership_reverified=False,publication_ready=False)
    if not validate_record(r):raise ArchiveError("invalid_historical_reference_record")
    return r

def _select(queue,now,age,limit,scope,after):
    _now(now)
    if not isinstance(queue,ObservedQueue) or queue.path.is_symlink() or not queue.path.is_file():raise ArchiveError("fixture_queue_required")
    if not _int(age,MIN_AGE,365*86400) or not _int(limit,1,MAX_BATCH):raise ValueError("archive_bounds")
    if after is None:after=(0,0)
    if not isinstance(after,(tuple,list)) or len(after)!=2 or not _int(after[0],0,now) or not _int(after[1],0,2**63-1) or bool(after[0])!=bool(after[1]):raise ValueError("archive_cursor")
    # Keep both the latest attempt and the latest valid-looking observation of
    # every active generation. They are the scheduling/backoff and view anchors.
    # A missing/current-but-mismatching case is never a retention candidate.
    same_scope="""k.state='active' AND k.generation=r.generation AND k.fingerprint=r.fingerprint
        AND k.revision=r.revision AND k.projection=r.projection AND k.plan_digest=r.plan_digest"""
    latest="""n.case_key=r.case_key AND n.generation=r.generation AND n.fingerprint=r.fingerprint
        AND n.revision=r.revision AND n.projection=r.projection AND n.plan_digest=r.plan_digest"""
    if scope=="superseded":condition="k.generation>r.generation"
    elif scope=="historical":
        condition=f"""(k.generation>r.generation OR ({same_scope}
          AND EXISTS(SELECT 1 FROM observed_reference_runs n WHERE {latest} AND n.id>r.id)
          AND (r.state NOT IN ('observed','coverage_unknown') OR EXISTS(
             SELECT 1 FROM observed_reference_runs n WHERE {latest} AND n.id>r.id AND n.state IN ('observed','coverage_unknown')))))"""
    else:raise ValueError("archive_scope")
    with queue._read() as c:
        if not ReferenceResearchQueue._exists(c):return dict(records=[],more=False,next_cursor=None,state="not_initialized")
        rows=c.execute(f"""SELECT r.id,r.case_key,r.generation,r.revision,r.projection,r.plan_digest,r.fingerprint,
            r.started,r.finished,r.due,r.state,r.reason,r.failure_streak,r.lease,r.lease_until,
            CASE WHEN length(CAST(r.result AS BLOB))<=? THEN r.result ELSE NULL END AS result,
            coalesce(length(CAST(r.result AS BLOB))>?,0) AS result_oversized
            FROM observed_reference_runs r INNER JOIN observed_cases k ON k.case_key=r.case_key
            WHERE ({condition}) AND k.observed_at<=? AND r.finished<=?
            AND (r.finished>? OR (r.finished=? AND r.id>?))
            AND r.state IN ('observed','coverage_unknown','failed','expired','superseded')
            ORDER BY r.finished,r.id LIMIT ?""",(MAX_RESULT_BYTES,MAX_RESULT_BYTES,now,now-age,after[0],after[0],after[1],limit+1)).fetchall()
        records=[_record(row) for row in rows[:limit]]
        if scope=="historical":
            checked=set()
            for r in records:
                k=c.execute("SELECT generation FROM observed_cases WHERE case_key=?",(r["case_key"],)).fetchone()
                if k["generation"]>r["generation"] or r["state"] not in ("observed","coverage_unknown"):continue
                key=(r["case_key"],r["generation"],r["fingerprint"],r["revision"],r["projection"],r["plan_digest"])
                if key in checked:continue
                anchor=c.execute("""SELECT id,case_key,generation,revision,projection,plan_digest,fingerprint,started,finished,due,
                    state,reason,failure_streak,lease,lease_until,
                    CASE WHEN length(CAST(result AS BLOB))<=? THEN result ELSE NULL END AS result,
                    coalesce(length(CAST(result AS BLOB))>?,0) AS result_oversized
                    FROM observed_reference_runs WHERE case_key=? AND generation=? AND fingerprint=? AND revision=?
                    AND projection=? AND plan_digest=? AND state IN ('observed','coverage_unknown')
                    ORDER BY id DESC LIMIT 1""",(MAX_RESULT_BYTES,MAX_RESULT_BYTES,*key)).fetchone()
                # Never report an older successful observation as eligible when
                # its supposed replacement is corrupt or from the future.
                if anchor is None or anchor["finished"] is None or not _int(anchor["finished"],1,now) or anchor["id"]<=r["id"]:
                    raise ArchiveError("missing_retention_anchor")
                _record(anchor);checked.add(key)
    more=len(rows)>limit
    return dict(records=records,more=more,next_cursor=[records[-1]["finished"],records[-1]["id"]] if more else None,state="selected" if records else "empty")

def select_superseded(queue,now,*,age=MIN_AGE,limit=MAX_BATCH,after=None):
    """Only strictly older generations with a retained newer case; no deletion."""
    return _select(queue,now,age,limit,"superseded",after)

def select_historical(queue,now,*,age=MIN_AGE,limit=MAX_BATCH,after=None):
    """Also select old non-anchor attempts of stable active generations."""
    return _select(queue,now,age,limit,"historical",after)

def _wrappers(records):
    if not isinstance(records,list) or not 1<=len(records)<=MAX_BATCH:raise ArchiveError("archive_batch_bounds")
    ids=set();rows=[]
    for r in records:
        if not validate_record(r) or r["id"] in ids:raise ArchiveError("invalid_or_duplicate_reference_run")
        ids.add(r["id"]);rows.append(dict(mode="synthetic_fixture",fixture_id="fixture-reference-run-"+str(r["id"]),revision=r["generation"],payload=_canonical(r)))
    if len(_encode(rows))>MAX_BYTES:raise ArchiveError("archive_byte_limit")
    return rows

def _archive(queue,root,now,*,mode,age,limit,scope,after):
    if mode!="synthetic_fixture":raise ArchiveError("fixture_mode_required")
    root=_root(root);selected=_select(queue,now,age,limit,scope,after)
    if not selected["records"]:return dict(state=selected["state"],rows=0,more=False,next_cursor=None,database_rows_deleted=0,publication_ready=False,receipt=None)
    rows=_wrappers(selected["records"])
    receipt=write_fixture_archive(root,rows,mode=mode,db_growth_bytes=0)
    verified=verify_reference_archive(root,receipt)
    if verified["rows"]!=len(rows):raise ArchiveError("archive_replay_mismatch")
    return dict(state="verified_archive_candidate",rows=len(rows),more=selected["more"],next_cursor=selected["next_cursor"],database_rows_deleted=0,publication_ready=False,receipt=receipt)

def archive_superseded(queue,root,now,*,mode,age=MIN_AGE,limit=MAX_BATCH,after=None):
    return _archive(queue,root,now,mode=mode,age=age,limit=limit,scope="superseded",after=after)

def archive_historical(queue,root,now,*,mode,age=MIN_AGE,limit=MAX_BATCH,after=None):
    return _archive(queue,root,now,mode=mode,age=age,limit=limit,scope="historical",after=after)

def verify_reference_archive(root,receipt):
    """Bounded gzip validation plus exact isolated memory-only replay."""
    root=_root(root)
    if not isinstance(receipt,dict) or set(receipt)!=RECEIPT or receipt["authorization"]!="fixture_only" or receipt["durable"] is not True or type(receipt["reused"]) is not bool or type(receipt["database_rows_deleted"]) is not int or receipt["database_rows_deleted"]!=0 or not _int(receipt["rows"],1,MAX_BATCH) or not _int(receipt["raw_bytes"],1,MAX_BYTES):raise ArchiveError("invalid_archive_receipt")
    sha=receipt["sha256_uncompressed"]
    if not isinstance(sha,str) or not re.fullmatch(r"[a-f0-9]{64}",sha) or receipt["archive"]!="archive-fixture-"+sha+".jsonl.gz":raise ArchiveError("invalid_archive_name")
    try:
        with _open_regular(root/receipt["archive"]) as raw:
            # Compression size is bounded too; never consume an arbitrary file.
            import os
            if os.fstat(raw.fileno()).st_size>MAX_BYTES+MAX_BYTES//16+65536:raise ArchiveError("archive_compressed_limit")
            with gzip.GzipFile(fileobj=raw) as stream:
                body=stream.read(receipt["raw_bytes"]+1)
        if len(body)!=receipt["raw_bytes"] or hashlib.sha256(body).hexdigest()!=sha:raise ArchiveError("archive_digest_mismatch")
        lines=body.splitlines()
        if len(lines)!=receipt["rows"]:raise ArchiveError("archive_row_count")
        rows=[json.loads(line) for line in lines]
        if any(not isinstance(x,dict) or set(x)!={"mode","fixture_id","revision","payload"} or not isinstance(x["payload"],str) for x in rows):raise ArchiveError("archive_wrapper_shape")
        records=[json.loads(x["payload"]) for x in rows]
        expected=_wrappers(records)
        if _encode(expected)!=body:raise ArchiveError("noncanonical_archive")
        with closing(sqlite3.connect(":memory:")) as c:
            c.execute("CREATE TABLE historical_reference_runs(id INTEGER PRIMARY KEY,payload TEXT NOT NULL)")
            c.executemany("INSERT INTO historical_reference_runs VALUES(?,?)",[(r["id"],_canonical(r)) for r in records])
            if c.execute("SELECT id,payload FROM historical_reference_runs ORDER BY id").fetchall()!=sorted((r["id"],_canonical(r)) for r in records):raise ArchiveError("archive_replay_mismatch")
        return dict(state="verified_historical_replay",rows=len(records),sha256_uncompressed=sha,
                    target_membership_reverified=False,current_reference_state_verified=False,database_rows_deleted=0,publication_ready=False)
    except (OSError,ValueError,TypeError,KeyError,EOFError,sqlite3.Error,RecursionError,zlib.error) as e:raise ArchiveError("archive_validation_failed") from e
