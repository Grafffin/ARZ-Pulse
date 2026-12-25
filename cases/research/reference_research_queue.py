"""Bounded local-fixture historical reference research, separate from fact work.

One lease/attempt at a time per exact active case generation. Every finished
attempt is retained; no provider call or mutation of the collector. A valid
scan is an observation at its time, not a current fact or citation check.
"""
from __future__ import annotations
import json,re,secrets,sqlite3
from collections import Counter
from cases.brief.dependencies import TOKEN
from .observed_basis import valid_key,valid_revision,verify_basis
from .observed_queue import ObservedQueue,_now,_generation
from .reference_scan_result import make_reference_scan_result,same_case_projection

MAX_RUNS=2000
MAX_RESULT_BYTES=16000
RETRY=(60,300,1800)
REFRESH=3600
UNKNOWN_REFRESH=900
FAIR_WAIT=900
REPEAT_SLOT_EVERY=4
STATES=frozenset(("running","observed","coverage_unknown","failed","expired","superseded"))
OUTCOMES=STATES-{"running","expired"}|{"idle","capacity_blocked","lease_lost","local_unavailable"}
SCHEMA="""CREATE TABLE IF NOT EXISTS observed_reference_runs(
 id INTEGER PRIMARY KEY AUTOINCREMENT,case_key TEXT NOT NULL,generation INTEGER NOT NULL,revision TEXT NOT NULL,
 projection TEXT NOT NULL,plan_digest TEXT NOT NULL,fingerprint TEXT NOT NULL,
 started INTEGER NOT NULL,finished INTEGER,due INTEGER,state TEXT NOT NULL,reason TEXT NOT NULL,
 failure_streak INTEGER NOT NULL,lease TEXT,lease_until INTEGER,result TEXT);
 CREATE INDEX IF NOT EXISTS observed_reference_runs_case ON observed_reference_runs(case_key,generation,fingerprint,id);
 CREATE INDEX IF NOT EXISTS observed_reference_runs_state ON observed_reference_runs(state,lease_until);"""
BASIS_KEYS=("case_key","revision","projection","plan_digest","fingerprint")

def _basis_match(job,basis):
    return isinstance(basis,dict) and all(job[k]==basis.get(k) for k in BASIS_KEYS)

def _case_identity(row):
    if not valid_key(row["case_key"]) or not valid_revision(row["case_key"],row["revision"]):raise ValueError("reference_case_identity")
    _generation(row["generation"])
    if row["generation"]<1 or any(not isinstance(row[k],str) or not TOKEN.fullmatch(row[k]) for k in ("projection","plan_digest","fingerprint")):raise ValueError("reference_case_identity")

def _state(state):
    return dict(state=state,external_calls=0,publication_ready=False)

class ReferenceResearchQueue:
    def __init__(self,queue,*,initialize=True):
        if not isinstance(queue,ObservedQueue) or not queue.path.is_file() or queue.path.is_symlink():raise ValueError("reference_fixture_queue_required")
        self.queue=queue
        if initialize:
            with queue._tx() as c:
                # executescript may implicitly commit BEGIN; execute individually.
                for statement in SCHEMA.split(";"):
                    if statement.strip():c.execute(statement)

    @staticmethod
    def _exists(c):
        return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='observed_reference_runs'").fetchone() is not None

    @staticmethod
    def _active(c,row,now):
        k=c.execute("SELECT * FROM observed_cases WHERE case_key=?",(row["case_key"],)).fetchone()
        return bool(k and k["state"]=="active" and k["generation"]==row["generation"] and type(k["observed_at"]) is int and 1<=k["observed_at"]<=now and all(k[name]==row[name] for name in BASIS_KEYS))

    def lease_next(self,now,seconds=60):
        _now(now)
        if type(seconds) is not int or not 1<=seconds<=120 or now+seconds>4102444800:raise ValueError("reference_lease_bounds")
        with self.queue._tx() as c:
            n=c.execute("SELECT count(*) FROM (SELECT 1 FROM observed_reference_runs LIMIT ?)",(MAX_RUNS+1,)).fetchone()[0]
            if n>MAX_RUNS:return _state("capacity_blocked")
            # Expired/stale leases are terminated, not overwritten with a new result.
            for row in c.execute("SELECT id,case_key,generation,revision,projection,plan_digest,fingerprint,started,lease_until,failure_streak FROM observed_reference_runs WHERE state='running' ORDER BY id LIMIT ?",(MAX_RUNS,)).fetchall():
                if row["started"]>now:continue
                if not self._active(c,row,now):
                    c.execute("UPDATE observed_reference_runs SET state='superseded',reason='case_generation_changed',finished=?,due=?,lease=NULL,lease_until=NULL WHERE id=? AND state='running'",(now,min(now+300,4102444800),row["id"]))
                elif row["lease_until"] is None or row["lease_until"]<=now:
                    streak=min(3,max(0,row["failure_streak"])+1)
                    c.execute("UPDATE observed_reference_runs SET state='expired',reason='lease_expired',finished=?,due=?,failure_streak=?,lease=NULL,lease_until=NULL WHERE id=? AND state='running'",(now,min(now+RETRY[streak-1],4102444800),streak,row["id"]))
            if n>=MAX_RUNS:return _state("capacity_blocked")
            # Fresh case urgency is a scheduling hint only, not a fact score.
            # An older never-scanned case outranks fresh urgency after 15 min;
            # every fourth attempt reserves one slot for an overdue repeat.
            # The previous lease checks and active generation binding remain.
            last_id=c.execute("SELECT coalesce(max(id),0) FROM observed_reference_runs").fetchone()[0]
            reserved_repeat=(last_id+1)%REPEAT_SLOT_EVERY==0
            row=c.execute("""SELECT k.*,r.id AS previous_id,r.state AS previous_state,r.failure_streak AS previous_streak,
                CASE WHEN typeof(a.observed_at)='integer' AND a.observed_at BETWEEN 1 AND ? THEN a.observed_at ELSE k.observed_at END AS admitted_at,
                EXISTS(SELECT 1 FROM observed_jobs j WHERE j.case_key=k.case_key AND j.generation=k.generation
                  AND j.revision=k.revision AND j.fingerprint=k.fingerprint AND j.state<>'superseded'
                  AND j.operation IN ('review_notice_correction','review_conflict','review_reply_change','verify_latest_deadline','verify_auction_result')) AS urgent_plan
                FROM observed_cases k LEFT JOIN observed_reference_runs r ON r.id=(SELECT id FROM observed_reference_runs
                  WHERE case_key=k.case_key AND generation=k.generation AND fingerprint=k.fingerprint
                  AND revision=k.revision AND projection=k.projection AND plan_digest=k.plan_digest ORDER BY id DESC LIMIT 1)
                LEFT JOIN observed_admissions a ON a.case_key=k.case_key AND a.generation=k.generation
                WHERE k.state='active' AND k.observed_at<=? AND
                  (r.id IS NULL OR (r.state!='running' AND r.due<=? AND r.finished<=?))
                ORDER BY CASE WHEN ? AND r.id IS NOT NULL AND r.due<=? THEN 0 WHEN r.id IS NULL THEN 1 ELSE 2 END,
                  CASE WHEN r.id IS NULL AND admitted_at<=? THEN 0 ELSE 1 END,
                  CASE WHEN r.id IS NULL AND admitted_at<=? THEN admitted_at END,
                  CASE WHEN r.id IS NULL AND admitted_at>? THEN urgent_plan ELSE 0 END DESC,
                  CASE WHEN r.id IS NULL AND admitted_at>? AND a.kind='exact_reference' THEN 1 ELSE 0 END DESC,
                  CASE WHEN r.id IS NULL THEN admitted_at ELSE r.due END,k.case_key LIMIT 1""",
                (now,now,now,now,int(reserved_repeat),now-FAIR_WAIT,now-FAIR_WAIT,now-FAIR_WAIT,now-FAIR_WAIT,now-FAIR_WAIT)).fetchone()
            if row is None:return _state("idle")
            _case_identity(row)
            streak=row["previous_streak"] if row["previous_state"] in ("failed","expired","superseded") else 0
            if type(streak) is not int or not 0<=streak<=3:raise ValueError("reference_streak")
            token=secrets.token_hex(16)
            rid=c.execute("""INSERT INTO observed_reference_runs(case_key,generation,revision,projection,plan_digest,fingerprint,started,finished,due,state,reason,failure_streak,lease,lease_until,result)
                VALUES(?,?,?,?,?,?,?,NULL,NULL,'running','local_reference_read',?,?,?,NULL)""",(row["case_key"],row["generation"],row["revision"],row["projection"],row["plan_digest"],row["fingerprint"],now,streak,token,now+seconds)).lastrowid
            run=dict(c.execute("SELECT * FROM observed_reference_runs WHERE id=?",(rid,)).fetchone())
            return dict(state="leased",run=run)

    def _live_lease(self,c,job,now):
        if not isinstance(job,dict) or type(job.get("id")) is not int or not isinstance(job.get("lease"),str) or not re.fullmatch(r"[a-f0-9]{32}",job["lease"]):return None
        row=c.execute("SELECT * FROM observed_reference_runs WHERE id=? AND state='running' AND lease=? AND lease_until>? AND started<=?",(job["id"],job["lease"],now,now)).fetchone()
        if not row or any(row[k]!=job.get(k) for k in (*BASIS_KEYS,"generation","started")):return None
        return row

    def _terminate(self,c,row,now,state,reason):
        streak=min(3,row["failure_streak"]+1) if state=="failed" else row["failure_streak"]
        delay=RETRY[streak-1] if state=="failed" else 300
        c.execute("UPDATE observed_reference_runs SET state=?,reason=?,finished=?,due=?,failure_streak=?,lease=NULL,lease_until=NULL,result=NULL WHERE id=?",
                  (state,reason,now,min(now+delay,4102444800),streak,row["id"]))
        return _state(state)

    def fail(self,job,now,*,changed=False):
        _now(now)
        if type(changed) is not bool:raise ValueError("reference_change_flag")
        with self.queue._tx() as c:
            row=self._live_lease(c,job,now)
            if row is None:return _state("lease_lost")
            changed=changed or not self._active(c,row,now)
            return self._terminate(c,row,now,"superseded" if changed else "failed","case_generation_changed" if changed else "local_reference_read_failed")

    def finish(self,job,basis,summary,now):
        _now(now);b=verify_basis(basis)
        if not _basis_match(job,b) or not same_case_projection(summary,b) or summary["observed_at"]!=job.get("started"):
            return self.fail(job,now,changed=not _basis_match(job,b))
        raw=json.dumps(summary,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
        if len(raw.encode())>MAX_RESULT_BYTES:return self.fail(job,now)
        with self.queue._tx() as c:
            row=self._live_lease(c,job,now)
            if row is None:return _state("lease_lost")
            if not self._active(c,row,now):return self._terminate(c,row,now,"superseded","case_generation_changed")
            state="observed" if summary["state"]=="available" else "coverage_unknown"
            delay=REFRESH if state=="observed" else UNKNOWN_REFRESH
            c.execute("UPDATE observed_reference_runs SET state=?,reason=?,finished=?,due=?,failure_streak=0,lease=NULL,lease_until=NULL,result=? WHERE id=?",
                (state,"historical_local_scan" if state=="observed" else "historical_coverage_unknown",now,min(now+delay,4102444800),raw,row["id"]))
            return _state(state)

    def case_history(self,basis,now):
        """Counts from a matching historical observation only; no stored URLs in UI."""
        _now(now);b=verify_basis(basis);key=b["case_key"]
        empty=dict(schema="local_reference_case_history.v1",state="not_initialized",recorded_runs=0,matching_generation_runs=0,
                   latest_attempt=None,latest_observation=None,publication_ready=False,current_reference_state_verified=False)
        with self.queue._read() as c:
            if not self._exists(c):return empty
            k=c.execute("SELECT * FROM observed_cases WHERE case_key=?",(key,)).fetchone()
            count=c.execute("SELECT count(*) FROM (SELECT 1 FROM observed_reference_runs WHERE case_key=? LIMIT ?)",(key,MAX_RUNS+1)).fetchone()[0]
            if count>MAX_RUNS:return dict(empty,state="capacity_blocked",recorded_runs=count)
            if not k or k["state"]!="active" or not _basis_match(k,b) or type(k["observed_at"]) is not int or not 1<=k["observed_at"]<=now:
                return dict(empty,state="case_generation_changed",recorded_runs=count)
            gen=k["generation"];args=(key,gen,b["fingerprint"])
            n=c.execute("SELECT count(*) FROM observed_reference_runs WHERE case_key=? AND generation=? AND fingerprint=?",args).fetchone()[0]
            row=c.execute("SELECT id,state,started,finished,due,lease_until,case_key,generation,revision,projection,plan_digest,fingerprint FROM observed_reference_runs WHERE case_key=? AND generation=? AND fingerprint=? ORDER BY id DESC LIMIT 1",args).fetchone()
            if row is None:return dict(empty,state="not_scanned",recorded_runs=count)
            attempt=None;raw=c.execute("""SELECT state,started,finished,case_key,generation,revision,projection,plan_digest,fingerprint,
                CASE WHEN length(CAST(result AS BLOB))<=? THEN result ELSE NULL END AS result FROM observed_reference_runs WHERE case_key=? AND generation=? AND fingerprint=?
                AND state IN ('observed','coverage_unknown') ORDER BY id DESC LIMIT 1""",(MAX_RESULT_BYTES,*args)).fetchone()
            if _basis_match(row,b) and row["state"] in STATES and type(row["started"]) is int and 1<=row["started"]<=now:
                if row["state"]=="running":attempt=dict(state="running" if row["lease_until"] and row["lease_until"]>now else "expired",started=row["started"],finished=None,next_due=None)
                elif type(row["finished"]) is int and row["started"]<=row["finished"]<=now:attempt=dict(state=row["state"],started=row["started"],finished=row["finished"],next_due=row["due"] if type(row["due"]) is int and row["finished"]<=row["due"]<=4102444800 else None)
            observation=None
            if raw and _basis_match(raw,b) and type(raw["started"]) is int and type(raw["finished"]) is int and 1<=raw["started"]<=raw["finished"]<=now and isinstance(raw["result"],str) and len(raw["result"].encode())<=MAX_RESULT_BYTES:
                try:
                    value=json.loads(raw["result"])
                    if value.get("observed_at")==raw["started"] and same_case_projection(value,b) and (value["state"]=="available")== (raw["state"]=="observed"):
                        observation={name:value[name] for name in ("state","observed_at","window_seconds","eligible_channels","inspected_rows","within_window_rows","matching_messages","exact_source_messages","thread_only_messages","channels_with_pointers","per_peer_cap_reached","source_selection_limited","parse_limited","display_limited","pointers_limited")}
                        observation.update(saved_pointer_count=len(value["pointers"]),historical_observation=True,current_reference_state_verified=False)
                except (ValueError,TypeError,KeyError,AttributeError):pass
            return dict(empty,state="historical_observation" if observation is not None else "recorded_no_valid_observation",recorded_runs=count,matching_generation_runs=n,
                        latest_attempt=attempt,latest_observation=observation)

    def diagnostics(self,now):
        _now(now)
        pressure=dict(remaining_runs=None,attempts_last_24h=None,first_attempt_at=None,last_attempt_at=None,
                      invalid_attempt_timestamps=None,estimated_hours_until_full=None,estimate_method="no_rotation_constant_recent_24h_rate",
                      archive_candidate_state="not_initialized",archive_candidate_lower_bound=None,archive_candidate_more=False,
                      archive_automatic=False,database_rows_deleted=0)
        empty=dict(schema="local_reference_research_diagnostics.v1",state="not_initialized",recorded_runs=0,configured_run_limit=MAX_RUNS,
                   recorded_states={},active_queue_generations=None,active_generation_with_recorded_scan=None,coverage_complete=False,publication_ready=False,
                   retention=pressure)
        with self.queue._read() as c:
            if not self._exists(c):return empty
            n=c.execute("SELECT count(*) FROM (SELECT 1 FROM observed_reference_runs LIMIT ?)",(MAX_RUNS+1,)).fetchone()[0]
            pressure["remaining_runs"]=max(0,MAX_RUNS-n)
            if n>MAX_RUNS:
                pressure["archive_candidate_state"]="capacity_over_bound"
                return dict(empty,state="capacity_blocked",recorded_runs=n)
            recorded=Counter()
            for state,count in c.execute("SELECT state,count(*) FROM observed_reference_runs GROUP BY state"):
                recorded[state if state in STATES else "unknown"]+=count
            active=c.execute("SELECT count(*) FROM observed_cases WHERE state='active' AND observed_at<=?",(now,)).fetchone()[0]
            matched=c.execute("""SELECT count(*) FROM observed_cases k WHERE k.state='active' AND k.observed_at<=? AND EXISTS(
              SELECT 1 FROM observed_reference_runs r WHERE r.case_key=k.case_key AND r.generation=k.generation AND r.fingerprint=k.fingerprint
              AND r.revision=k.revision AND r.projection=k.projection AND r.plan_digest=k.plan_digest AND r.state IN ('observed','coverage_unknown') AND r.finished<=?)""",(now,now)).fetchone()[0]
            valid,first,last,recent=c.execute("""SELECT count(*),min(started),max(started),sum(CASE WHEN started>? THEN 1 ELSE 0 END)
                FROM observed_reference_runs WHERE typeof(started)='integer' AND started BETWEEN 1 AND ?""",(now-86400,now)).fetchone()
            pressure.update(invalid_attempt_timestamps=n-valid,first_attempt_at=first,last_attempt_at=last,attempts_last_24h=(recent or 0) if n==valid else None)
            # Do not project from a partial day, stale/inactive records or invalid timestamps.
            if n==valid and first is not None and first<=now-86400 and last is not None and last>=now-3600 and recent:
                pressure["estimated_hours_until_full"]=round((MAX_RUNS-n)*24/recent,1)
        # Separate read-only bounded sample; no archive files or deletes from UI.
        # A concurrent queue change can affect the sample, so it is not an exact
        # count describing the previous transaction.
        from storage.writer import ArchiveError
        try:
            from .reference_archive import select_historical
            sample=select_historical(self.queue,now)
            pressure.update(archive_candidate_state="candidate_sample",archive_candidate_lower_bound=len(sample["records"]),archive_candidate_more=sample["more"])
        except (sqlite3.Error,OSError,ValueError,TypeError,KeyError,ArchiveError):
            pressure["archive_candidate_state"]="unavailable_or_invalid"
        return dict(empty,state="capacity_blocked" if n>=MAX_RUNS else "available",recorded_runs=n,recorded_states=dict(sorted(recorded.items())),
                    active_queue_generations=active,active_generation_with_recorded_scan=matched)


def work_reference_once(queue,read_observation,read_current,clock,lease_seconds=60):
    """One bounded local read. Recheck case immediately before storing history."""
    now=clock()
    try:claim=queue.lease_next(now,lease_seconds)
    except (sqlite3.Error,OSError,ValueError,TypeError,KeyError,OverflowError):return _state("local_unavailable")
    if claim["state"]!="leased":return claim
    job=claim["run"]
    try:
        basis,observation=read_observation(job["case_key"],now)
        if not _basis_match(job,basis):return queue.fail(job,clock(),changed=True)
        summary=make_reference_scan_result(observation,basis,now)
        after=read_current(job["case_key"],clock())
        if not _basis_match(job,after):return queue.fail(job,clock(),changed=True)
        return queue.finish(job,after,summary,clock())
    except (sqlite3.Error,OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):
        try:return queue.fail(job,clock())
        except (sqlite3.Error,OSError,ValueError,TypeError,KeyError,OverflowError):return _state("local_unavailable")
