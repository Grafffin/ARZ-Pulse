"""P27/P29 durable fixture work queue for actual current case plans.

Local projection verification and local mechanic context are the ONLY
executors. Unknown/external/manual work is blocked without a due date.
No production queue, collection, network, model, identity search, publishing.
A separate DB stores only bounded references/statuses, never raw bodies.
"""
from __future__ import annotations
from contextlib import contextmanager,closing
from pathlib import Path
import sqlite3,secrets,json,re
from cases.brief.dependencies import digest,TOKEN
from .observed_basis import verify_basis,valid_key,valid_revision,read_current_basis
OPERATIONS=frozenset(("review_fix_reported_reproduction","review_reward_report_conflict","review_patch_selected_changes","review_item_description_conflict","review_notice_correction","review_conflict","review_reply_change","obtain_original","obtain_reply","resolve_reply_id","review_current_reply",
    "verify_authority","check_rule_version","review_local_mechanic_context","check_local_mechanic_context",
    "verify_case_local_game_scope","verify_auction_result","verify_transfer","verify_auction_stage",
    "verify_latest_deadline","verify_lot_and_round","verify_patch_implementation","verify_original_article",
    "verify_effective_execution","verify_conditions","review_video_pointer","verify_notice_availability","verify_notice_acquisition",
    "verify_notice_specification","verify_notice_scope","verify_notice_authority","verify_notice_form",
    "verify_item_versions","verify_item_property","verify_item_conditions","verify_item_scenario","verify_item_official_comment",
    "verify_reward_list","verify_reward_observations","verify_reward_scope","verify_reward_sample","verify_patch_fix_result","verify_fix_versions","verify_fix_scenario","verify_fix_result","verify_season_period","verify_season_awards","verify_season_reset","verify_season_availability","verify_speed_protocol","verify_speed_scope","verify_speed_repeats","verify_speed_record","verify_rank_period","verify_rank_coverage","verify_rank_metric","verify_rank_result"))
REVALIDATE="revalidate_case_projection"
EXECUTABLE=frozenset((REVALIDATE,"review_local_mechanic_context"))
STATES=("queued","running","retry","done","blocked","superseded")
MAX_CASES=200
MAX_JOBS=10000
MAX_LOG=50000
MAX_CYCLES=1000
REFERENCE_SCAN_OUTCOMES=frozenset(("observed","coverage_unknown","failed","superseded","idle","capacity_blocked","lease_lost","local_unavailable"))
RETRY=(60,300,1800)
class QueueLimit(ValueError):pass

def _now(now):
    if type(now) is not int or not 1<=now<=4102444800:raise ValueError("queue_time")
def _generation(n):
    if type(n) is not int or not 0<=n<=2**31-1:raise ValueError("queue_generation")
def expected_jobs(basis):
    return _expected_jobs_verified(verify_basis(basis))

def _expected_jobs_verified(b):
    """Internal: caller already reconstructed and verified this basis."""
    tasks=b["plan"]["tasks"]
    if not isinstance(tasks,list) or len(tasks)>10:raise ValueError("task_bounds")
    result=[dict(operation=REVALIDATE,priority=110,state="queued",reason="local_projection_recheck")]
    seen=set()
    for task in tasks:
        op=task.get("operation");priority=task.get("priority")
        if op not in OPERATIONS or op in seen or type(priority) is not int or not 1<=priority<=100 or task.get("external_execution_allowed") is not False:raise ValueError("unknown_or_invalid_operation")
        seen.add(op)
        state="queued" if op=="review_local_mechanic_context" and task["state"]=="local_ready" else "blocked"
        reason=task["reason"] if state=="blocked" else "local_context_recheck"
        result.append(dict(operation=op,priority=priority,state=state,reason=reason))
    return result

def local_result(basis,operation):
    """Canonical result shape shared by executor and every read-side view."""
    if operation not in EXECUTABLE:return None
    if operation=="review_local_mechanic_context" and (not basis["context"] or basis["context"]["state"]!="context_found"):return None
    result=dict(status="local_snapshot_rechecked" if operation==REVALIDATE else "local_context_rechecked",
                projection=basis["projection"],plan_digest=basis["plan_digest"],context_digest=basis["context"]["digest"] if basis["context"] else None,
                typed_fact_count=len(basis["card"]["facts"]),context_count=len(basis["context"]["mechanic_context"]) if basis["context"] else 0,
                publication_ready=False,confirmed_event=False)
    if not 0<=result["typed_fact_count"]<=100 or not 0<=result["context_count"]<=3:raise ValueError("local_result_bounds")
    return result

def valid_recorded_result(job,basis):
    if not isinstance(job.get("result"),str) or len(job["result"])>4096:return False
    try:
        expected=local_result(basis,job["operation"])
        actual=json.loads(job["result"])
        return expected is not None and isinstance(actual,dict) and type(actual.get("typed_fact_count")) is int and type(actual.get("context_count")) is int and actual.get("publication_ready") is False and actual.get("confirmed_event") is False and actual==expected
    except (ValueError,TypeError,KeyError,AttributeError):return False

def validate_trigger(basis,trigger):
    x=trigger if trigger is not None else {"kind":"manual_case"}
    if not isinstance(x,dict):raise ValueError("trigger_shape")
    if x.get("kind") in ("manual_case","ranked_case","local_refresh") and set(x)=={"kind"}:return x
    if x.get("kind")=="official_notice":
        source=basis["card"].get("notice_source")
        if (set(x)!={"kind","source_url","source_revision"} or basis["card"].get("kind")!="official_notice" or not source
                or x["source_url"]!=source["url"] or type(x["source_revision"]) is not int or x["source_revision"]!=source["revision"]):
            raise ValueError("notice_trigger_scope")
        return x
    if x.get("kind")=="official_notice_correction":
        card=basis["card"]
        if (set(x)!={"kind","source_url","source_revision","target_url","target_revision"} or card.get("kind")!="official_notice"
            or type(x["source_revision"]) is not int or str(x["target_revision"])!=basis["revision"]
            or x["target_url"]!=card["notice_source"]["url"]
            or not any(r["current_url"]==x["source_url"] and r["current_revision"]==x["source_revision"]
                       and r["old_url"]==x["target_url"] and str(r["old_revision"])==str(x["target_revision"])
                       for r in card["notice_correction_review"]["rows"])):
            raise ValueError("notice_correction_trigger_scope")
        return x
    if x.get("kind")=="official_notice_reward_report":
        card=basis["card"]
        if (set(x)!={"kind","source_url","source_revision","target_url","target_revision"} or card.get("notice_rule")!="G04"
            or type(x["source_revision"]) is not int or str(x["target_revision"])!=basis["revision"] or x["target_url"]!=card["notice_source"]["url"]
            or not any(r["url"]==x["source_url"] and r["revision"]==x["source_revision"] and str(r["target_revision"])==str(x["target_revision"]) for r in card["notice_reward_review"]["rows"])):
            raise ValueError("reward_report_trigger_scope")
        return x
    if x.get("kind")=="official_notice_linked_followup":
        card=basis["card"]
        if (set(x)!={"kind","source_url","source_revision","target_url","target_revision"} or card.get("kind")!="official_notice"
            or type(x["source_revision"]) is not int or str(x["target_revision"])!=basis["revision"]
            or x["target_url"]!=card["notice_source"]["url"]
            or not any(r["current_url"]==x["source_url"] and r["current_revision"]==x["source_revision"]
                       and r.get("via") and r["reason"] in ("linked_followup_review","linked_followup_prior_version_unknown")
                       for r in card["notice_correction_review"]["unresolved"])):
            raise ValueError("notice_followup_trigger_scope")
        return x
    if set(x)!={"kind","source_url","source_revision","target_url","target_revision"} or x["kind"]!="exact_reference":raise ValueError("trigger_kind")
    source=x["source_url"];target=x["target_url"]
    if not isinstance(source,str) or not re.fullmatch(r"https://t\.me/[A-Za-z][A-Za-z0-9_]{3,31}/[1-9][0-9]{0,9}",source) or type(x["source_revision"]) is not int or not 1<=x["source_revision"]<=2**31-1 or str(x["target_revision"])!=basis["revision"]:raise ValueError("trigger_source")
    card=basis["card"]
    urls={z["url"] for z in card["sources"]} if card.get("schema")=="complaint_research_dto.v1" else {z["source_url"] for z in card["timeline"]}
    if target not in urls or target==source:raise ValueError("trigger_target_not_current")
    return x

def validate_cycle_summary(summary):
    fields={"schema","discovered","examined","admitted","admission_states","worker_states","refresh_states","external_calls","publication_ready"}
    if not isinstance(summary,dict) or set(summary) not in (fields,fields|{"reference_scan_state"}) or summary["schema"]!="local_investigation_cycle.v1" or type(summary["external_calls"]) is not int or summary["external_calls"]!=0 or summary["publication_ready"] is not False:raise ValueError("cycle_shape")
    if "reference_scan_state" in summary and summary["reference_scan_state"] not in REFERENCE_SCAN_OUTCOMES:raise ValueError("reference_cycle_state")
    for field in ("discovered","examined","admitted"):
        if type(summary[field]) is not int or not 0<=summary[field]<=20:raise ValueError("cycle_bounds")
    if not summary["admitted"]<=summary["examined"]<=summary["discovered"]:raise ValueError("cycle_order")
    for field in ("admission_states","worker_states","refresh_states"):
        if not isinstance(summary[field],dict) or len(summary[field])>16 or any(not isinstance(k,str) or not re.fullmatch(r"[a-z_]{1,60}",k) or type(v) is not int or not 0<=v<=50 for k,v in summary[field].items()):raise ValueError("cycle_counts")
    return summary

class ObservedQueue:
    def __init__(self,path,*,initialize=True):
        self.path=Path(path)
        # Explicit fixture DB path; no accidental replacement of collector DB.
        if self.path.name!="workspace-observed-queue-fixture.db" or self.path.is_symlink():raise ValueError("fixture_queue_required")
        if initialize:
            with closing(sqlite3.connect(self.path,timeout=10)) as c,c:
                c.executescript("""
                  CREATE TABLE IF NOT EXISTS observed_cases(case_key TEXT PRIMARY KEY,revision TEXT NOT NULL,projection TEXT NOT NULL,plan_digest TEXT NOT NULL,fingerprint TEXT NOT NULL,generation INTEGER NOT NULL,observed_at INTEGER NOT NULL,state TEXT NOT NULL,check_seq INTEGER NOT NULL);
                  CREATE TABLE IF NOT EXISTS observed_jobs(id TEXT PRIMARY KEY,case_key TEXT NOT NULL,generation INTEGER NOT NULL,revision TEXT NOT NULL,fingerprint TEXT NOT NULL,operation TEXT NOT NULL,priority INTEGER NOT NULL,state TEXT NOT NULL,reason TEXT NOT NULL,due INTEGER,attempts INTEGER NOT NULL DEFAULT 0,lease TEXT,lease_until INTEGER,result TEXT,updated INTEGER NOT NULL);
                  CREATE INDEX IF NOT EXISTS observed_jobs_ready ON observed_jobs(state,due,priority,id);
                  CREATE INDEX IF NOT EXISTS observed_jobs_case ON observed_jobs(case_key,generation);
                  CREATE TABLE IF NOT EXISTS observed_queue_log(seq INTEGER PRIMARY KEY AUTOINCREMENT,job_id TEXT NOT NULL,state TEXT NOT NULL,reason TEXT NOT NULL,ts INTEGER NOT NULL);
                  CREATE TABLE IF NOT EXISTS observed_admissions(case_key TEXT NOT NULL,generation INTEGER NOT NULL,kind TEXT NOT NULL,source_url TEXT,source_revision INTEGER,target_url TEXT,observed_at INTEGER NOT NULL,PRIMARY KEY(case_key,generation));
                  CREATE TABLE IF NOT EXISTS observed_cycles(seq INTEGER PRIMARY KEY AUTOINCREMENT,ts INTEGER NOT NULL,summary TEXT NOT NULL);
                """)
    @contextmanager
    def _tx(self):
        with closing(sqlite3.connect(self.path,timeout=10,isolation_level=None)) as c:
            c.row_factory=sqlite3.Row;c.execute("BEGIN IMMEDIATE")
            try:yield c;c.commit()
            except BaseException:c.rollback();raise
    @contextmanager
    def _read(self):
        with closing(sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro",uri=True)) as c:
            c.row_factory=sqlite3.Row;c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
            yield c
    def _log(self,c,id,state,reason,now):
        if c.execute("SELECT count(*) FROM observed_queue_log").fetchone()[0]>=MAX_LOG:raise QueueLimit("fixture_log_limit")
        c.execute("INSERT INTO observed_queue_log(job_id,state,reason,ts) VALUES(?,?,?,?)",(id,state,reason,now))
    def current(self,key):
        if not valid_key(key):raise ValueError("case_key")
        with self._read() as c:
            row=c.execute("SELECT * FROM observed_cases WHERE case_key=?",(key,)).fetchone()
            return dict(row) if row else None
    def case_snapshot(self,key):
        """One queue DB read snapshot for the exact case generation."""
        if not valid_key(key):raise ValueError("case_key")
        with self._read() as c:
            old=c.execute("SELECT * FROM observed_cases WHERE case_key=?",(key,)).fetchone()
            if old is None:return dict(case=None,jobs=[])
            rows=[dict(r) for r in c.execute("SELECT * FROM observed_jobs WHERE case_key=? AND generation=? ORDER BY priority DESC,id LIMIT 12",(key,old["generation"]))]
            if len(rows)>11:raise QueueLimit("generation_bound")
            return dict(case=dict(old),jobs=rows)
    def _next_check(self,c):
        return c.execute("SELECT coalesce(max(check_seq),0)+1 FROM observed_cases").fetchone()[0]
    def _supersede(self,c,key,now,reason):
        rows=c.execute("SELECT id FROM observed_jobs WHERE case_key=? AND state<>'superseded'",(key,)).fetchall()
        c.execute("UPDATE observed_jobs SET state='superseded',reason=?,due=NULL,lease=NULL,lease_until=NULL,result=NULL,updated=? WHERE case_key=? AND state<>'superseded'",(reason,now,key))
        for row in rows:self._log(c,row[0],"superseded",reason,now)
    def sync(self,basis,now,expected_generation,trigger=None):
        _now(now);_generation(expected_generation);b=verify_basis(basis);jobs=_expected_jobs_verified(b);key=b["case_key"]
        trigger=validate_trigger(b,trigger)
        with self._tx() as c:
            old=c.execute("SELECT * FROM observed_cases WHERE case_key=?",(key,)).fetchone()
            gen=old["generation"] if old else 0
            if gen!=expected_generation:return dict(state="generation_conflict",generation=gen)
            if old and (now<old["observed_at"] or not key.startswith("story:") and int(b["revision"])<int(old["revision"])):
                return dict(state="stale_input",generation=gen)
            if old and old["state"]=="active" and old["fingerprint"]==b["fingerprint"]:
                c.execute("UPDATE observed_cases SET observed_at=?,check_seq=? WHERE case_key=?",(now,self._next_check(c),key))
                return dict(state="duplicate",generation=gen)
            if not old and c.execute("SELECT count(*) FROM observed_cases").fetchone()[0]>=MAX_CASES:raise QueueLimit("fixture_case_limit")
            if c.execute("SELECT count(*) FROM observed_jobs").fetchone()[0]+len(jobs)>MAX_JOBS:raise QueueLimit("fixture_job_limit")
            if old:self._supersede(c,key,now,"current_case_basis_changed")
            gen+=1
            c.execute("INSERT OR REPLACE INTO observed_cases VALUES(?,?,?,?,?,?,?,?,?)",(key,b["revision"],b["projection"],b["plan_digest"],b["fingerprint"],gen,now,"active",self._next_check(c)))
            c.execute("INSERT INTO observed_admissions VALUES(?,?,?,?,?,?,?)",(key,gen,trigger["kind"],trigger.get("source_url"),trigger.get("source_revision"),trigger.get("target_url"),now))
            for job in jobs:
                jid=digest([key,gen,b["fingerprint"],job["operation"]])
                c.execute("INSERT INTO observed_jobs(id,case_key,generation,revision,fingerprint,operation,priority,state,reason,due,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                          (jid,key,gen,b["revision"],b["fingerprint"],job["operation"],job["priority"],job["state"],job["reason"],now if job["state"]=="queued" else None,now))
                self._log(c,jid,job["state"],job["reason"],now)
            return dict(state="queued",generation=gen)
    def unavailable(self,key,now,expected_generation):
        _now(now);_generation(expected_generation)
        if not valid_key(key):raise ValueError("case_key")
        with self._tx() as c:
            old=c.execute("SELECT * FROM observed_cases WHERE case_key=?",(key,)).fetchone()
            if not old or old["generation"]!=expected_generation or now<old["observed_at"]:return False
            if old["state"]=="unavailable":
                c.execute("UPDATE observed_cases SET observed_at=?,check_seq=? WHERE case_key=?",(now,self._next_check(c),key))
                return True
            self._supersede(c,key,now,"current_basis_unavailable")
            c.execute("UPDATE observed_cases SET state='unavailable',generation=generation+1,observed_at=?,check_seq=? WHERE case_key=?",(now,self._next_check(c),key))
            return True
    def lease(self,now,seconds=30):
        _now(now)
        if type(seconds) is not int or not 1<=seconds<=120:raise ValueError("lease_bounds")
        with self._tx() as c:
            expired=c.execute("SELECT id,operation,attempts FROM observed_jobs WHERE state='running' AND lease_until<=? LIMIT 100",(now,)).fetchall()
            for row in expired:
                state="queued" if row["operation"] in EXECUTABLE and row["attempts"]<=len(RETRY) else "blocked"
                c.execute("UPDATE observed_jobs SET state=?,reason='lease_expired',due=?,lease=NULL,lease_until=NULL,updated=? WHERE id=?",(state,now if state=="queued" else None,now,row["id"]))
                self._log(c,row["id"],state,"lease_expired",now)
            row=c.execute("""SELECT j.* FROM observed_jobs j JOIN observed_cases k ON j.case_key=k.case_key
                 AND j.generation=k.generation AND j.fingerprint=k.fingerprint AND k.state='active'
                 WHERE j.state IN ('queued','retry') AND j.due<=? AND j.operation IN (?,?)
                 ORDER BY j.priority DESC,j.due,j.id LIMIT 1""",(now,*sorted(EXECUTABLE))).fetchone()
            if row is None:return None
            token=secrets.token_hex(16)
            c.execute("UPDATE observed_jobs SET state='running',reason='local_read_leased',lease=?,lease_until=?,attempts=attempts+1,updated=? WHERE id=?",(token,now+seconds,now,row["id"]))
            self._log(c,row["id"],"running","local_read_leased",now)
            return dict(c.execute("SELECT * FROM observed_jobs WHERE id=?",(row["id"],)).fetchone())
    def finish(self,job,basis,now):
        _now(now);b=verify_basis(basis)
        if job["case_key"]!=b["case_key"] or job["fingerprint"]!=b["fingerprint"] or job["revision"]!=b["revision"]:return False
        operation=job["operation"]
        result=local_result(b,operation)
        if result is None:return False
        with self._tx() as c:
            row=c.execute("""SELECT j.* FROM observed_jobs j JOIN observed_cases k ON j.case_key=k.case_key
               AND j.generation=k.generation AND j.fingerprint=k.fingerprint AND k.state='active'
               WHERE j.id=? AND j.state='running' AND j.lease=? AND j.lease_until>?""",(job["id"],job["lease"],now)).fetchone()
            if not row or row["operation"]!=operation or row["fingerprint"]!=b["fingerprint"]:return False
            c.execute("UPDATE observed_jobs SET state='done',reason=?,result=?,due=NULL,lease=NULL,lease_until=NULL,updated=? WHERE id=?",(result["status"],json.dumps(result,sort_keys=True),now,row["id"]))
            self._log(c,row["id"],"done",result["status"],now);return True
    def retry(self,job,now):
        _now(now)
        with self._tx() as c:
            row=c.execute("""SELECT j.* FROM observed_jobs j JOIN observed_cases k ON j.case_key=k.case_key
               AND j.generation=k.generation AND j.fingerprint=k.fingerprint AND k.state='active'
               WHERE j.id=? AND j.state='running' AND j.lease=? AND j.lease_until>?""",(job["id"],job["lease"],now)).fetchone()
            if not row or row["operation"] not in EXECUTABLE:return False
            due=now+RETRY[row["attempts"]-1] if 1<=row["attempts"]<=len(RETRY) else None
            state="retry" if due is not None else "blocked"
            c.execute("UPDATE observed_jobs SET state=?,reason='local_snapshot_error',due=?,lease=NULL,lease_until=NULL,updated=? WHERE id=?",(state,due,now,row["id"]))
            self._log(c,row["id"],state,"local_snapshot_error",now);return state
    def defer_failed_check(self,key,generation,now):
        _now(now);_generation(generation)
        if not valid_key(key):raise ValueError("case_key")
        with self._tx() as c:
            return c.execute("UPDATE observed_cases SET check_seq=? WHERE case_key=? AND generation=?",(self._next_check(c),key,generation)).rowcount==1
    def cases_for_refresh(self,limit=20):
        if type(limit) is not int or not 1<=limit<=50:raise ValueError("case_limit")
        with self._read() as c:
            return [dict(x) for x in c.execute("SELECT * FROM observed_cases ORDER BY check_seq,case_key LIMIT ?",(limit,))]
    def cases(self,limit=20):
        if type(limit) is not int or not 1<=limit<=50:raise ValueError("case_limit")
        with self._read() as c:
            return [dict(x) for x in c.execute("SELECT * FROM observed_cases ORDER BY observed_at DESC,case_key LIMIT ?",(limit,))]
    def rows(self,key,limit=100):
        if not valid_key(key) or type(limit) is not int or not 1<=limit<=200:raise ValueError("job_limit")
        with self._read() as c:
            return [dict(r) for r in c.execute("SELECT * FROM observed_jobs WHERE case_key=? ORDER BY generation DESC,priority DESC,id LIMIT ?",(key,limit))]
    def generation_rows(self,key,generation):
        if not valid_key(key):raise ValueError("case_key")
        _generation(generation)
        with self._read() as c:
            return [dict(r) for r in c.execute("SELECT * FROM observed_jobs WHERE case_key=? AND generation=? ORDER BY priority DESC,id LIMIT 11",(key,generation))]
    def admitted(self,key,generation):
        if not valid_key(key):raise ValueError("case_key")
        _generation(generation)
        with self._read() as c:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='observed_admissions'").fetchone():return None
            row=c.execute("SELECT kind,source_url,source_revision,target_url,observed_at FROM observed_admissions WHERE case_key=? AND generation=?",(key,generation)).fetchone()
            return dict(row) if row else None
    def exclusions(self):
        with self._read() as c:
            return {(r["case_key"],r["projection"]) for r in c.execute("SELECT case_key,projection FROM observed_cases WHERE state='active' LIMIT ?",(MAX_CASES,))}
    def capacity(self):
        """Bounded fixture storage status. Exhaustion is not source failure."""
        with self._read() as c:
            limits={"cases":("observed_cases",MAX_CASES),"jobs":("observed_jobs",MAX_JOBS),
                    "log":("observed_queue_log",MAX_LOG),"cycles":("observed_cycles",MAX_CYCLES)}
            out={}
            for key,(table,cap) in limits.items():
                exists=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone()
                count=c.execute("SELECT count(*) FROM (SELECT 1 FROM "+table+" LIMIT ?)",(cap+1,)).fetchone()[0] if exists else None
                out[key]=dict(count=count,limit=cap,full=count>=cap if count is not None else None)
            return out
    def record_cycle(self,summary,now):
        _now(now);validate_cycle_summary(summary)
        with self._tx() as c:
            if c.execute("SELECT count(*) FROM observed_cycles").fetchone()[0]>=MAX_CYCLES:raise QueueLimit("fixture_cycle_limit")
            c.execute("INSERT INTO observed_cycles(ts,summary) VALUES(?,?)",(now,json.dumps(summary,sort_keys=True)))
    def last_cycle(self):
        with self._read() as c:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='observed_cycles'").fetchone():return None
            row=c.execute("SELECT ts,summary FROM observed_cycles ORDER BY seq DESC LIMIT 1").fetchone()
            if not row:return None
            try:
                _now(row["ts"]);return dict(ts=row["ts"],summary=validate_cycle_summary(json.loads(row["summary"])))
            except (ValueError,TypeError,KeyError):return None
    def analytics_snapshot(self,selected_keys,limit=20):
        """One queue DB read snapshot; current evidence validated separately.
        Returns internal bounded rows for aggregation; never expose raw JSON
        result/keys/lease tokens as the analytics response.
        """
        if not isinstance(selected_keys,list) or len(selected_keys)>10 or len(set(selected_keys))!=len(selected_keys) or not all(valid_key(k) for k in selected_keys) or type(limit) is not int or not 1<=limit<=50:raise ValueError("analytics_queue_bounds")
        with self._read() as c:
            case_count=c.execute("SELECT count(*) FROM (SELECT 1 FROM observed_cases LIMIT ?)",(MAX_CASES+1,)).fetchone()[0]
            job_count=c.execute("SELECT count(*) FROM (SELECT 1 FROM observed_jobs LIMIT ?)",(MAX_JOBS+1,)).fetchone()[0]
            log_count=c.execute("SELECT count(*) FROM (SELECT 1 FROM observed_queue_log LIMIT ?)",(MAX_LOG+1,)).fetchone()[0]
            if case_count>MAX_CASES or job_count>MAX_JOBS or log_count>MAX_LOG:raise QueueLimit("analytics_queue_storage_bound")
            sample=[dict(r) for r in c.execute("SELECT * FROM observed_cases ORDER BY check_seq DESC,case_key LIMIT ?",(limit,))]
            combined={r["case_key"]:r for r in sample}
            if selected_keys:
                for r in c.execute("SELECT * FROM observed_cases WHERE case_key IN ("+",".join("?" for _ in selected_keys)+")",selected_keys):
                    combined.setdefault(r["case_key"],dict(r))
            jobs={};ids=[]
            for key,row in combined.items():
                records=[dict(r) for r in c.execute("SELECT id,case_key,generation,revision,fingerprint,operation,priority,state,reason,due,attempts,lease,lease_until,result,updated FROM observed_jobs WHERE case_key=? AND generation=? ORDER BY priority DESC,id LIMIT 12",(key,row["generation"]))]
                if len(records)>11:raise QueueLimit("analytics_generation_bound")
                jobs[key]=records;ids.extend(r["id"] for r in records)
            timing={}
            if ids:
                for r in c.execute("""SELECT job_id,min(CASE WHEN state='queued' THEN ts END),max(CASE WHEN state='done' THEN ts END)
                      FROM observed_queue_log WHERE job_id IN ("""+",".join("?" for _ in ids)+") GROUP BY job_id",ids):
                    timing[r[0]]=(r[1],r[2])
            recorded={}
            for state,count in c.execute("SELECT state,count(*) FROM observed_jobs GROUP BY state"):
                k=state if state in STATES else "unknown";recorded[k]=recorded.get(k,0)+count
            latest=None;cycles=None
            if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='observed_cycles'").fetchone():
                cycles=c.execute("SELECT count(*) FROM (SELECT 1 FROM observed_cycles LIMIT ?)",(MAX_CYCLES+1,)).fetchone()[0]
                if cycles>MAX_CYCLES:raise QueueLimit("analytics_cycle_bound")
                row=c.execute("SELECT ts,summary FROM observed_cycles ORDER BY seq DESC LIMIT 1").fetchone()
                if row:
                    try:
                        _now(row["ts"]);summary=validate_cycle_summary(json.loads(row["summary"]))
                        latest=dict(ts=row["ts"],summary=summary)
                    except (ValueError,TypeError,KeyError):pass
            capacity={k:dict(count=n,limit=limit,full=n>=limit if n is not None else None) for k,n,limit in (("cases",case_count,MAX_CASES),("jobs",job_count,MAX_JOBS),("log",log_count,MAX_LOG),("cycles",cycles,MAX_CYCLES))}
            return dict(case_count=case_count,job_count=job_count,log_count=log_count,recorded=recorded,capacity=capacity,
                        sample_keys=[r["case_key"] for r in sample],combined=combined,jobs=jobs,timing=timing,
                        last_cycle=latest,cycle_count=cycles)
    def log(self,limit=50):
        if type(limit) is not int or not 1<=limit<=200:raise ValueError("log_limit")
        with self._read() as c:
            return [dict(r) for r in c.execute("SELECT * FROM observed_queue_log ORDER BY seq DESC LIMIT ?",(limit,))]

def work_one(queue,read_current,clock,lease_seconds=30):
    """Run one safe local operation. Recheck before and after the read.
    The queue DB and source DB are separate; late results are never used as
    current without a fresh read-side fingerprint validation.
    """
    now=clock()
    try:job=queue.lease(now,lease_seconds)
    except QueueLimit:return dict(state="capacity_blocked",external_calls=0)
    if job is None:return dict(state="idle",external_calls=0)
    key=job["case_key"];gen=job["generation"]
    def reconcile(b):
        if b is None:
            ok=queue.unavailable(key,clock(),gen)
            return dict(state="source_unavailable" if ok else "generation_conflict",external_calls=0)
        if b["fingerprint"]!=job["fingerprint"]:
            r=queue.sync(b,clock(),gen,{"kind":"local_refresh"})
            return dict(state=r["state"],basis_changed=True,external_calls=0)
        return None
    try:
        before=read_current(key,clock())
        if before is not None:verify_basis(before)
        changed=reconcile(before)
        if changed:return changed
        # Both registered operations perform only a local typed projection read.
        after=read_current(key,clock())
        if after is not None:verify_basis(after)
        changed=reconcile(after)
        if changed:return changed
        return dict(state="done" if queue.finish(job,after,clock()) else "lease_or_generation_lost",operation=job["operation"],external_calls=0)
    except QueueLimit:return dict(state="capacity_blocked",external_calls=0)
    except (sqlite3.Error,ValueError,TypeError,KeyError,AttributeError,OverflowError):
        try:state=queue.retry(job,clock()) or "lease_or_generation_lost"
        except QueueLimit:state="capacity_blocked"
        return dict(state=state,external_calls=0)

def refresh_cases(queue,read_current,clock,limit=20):
    """Bounded fair refresh even when every executable job was completed.
    Source unavailability supersedes all previous work; no renewal of an
    unchanged plan, no source fetch. Failures are not claims of deletion.
    """
    from collections import Counter
    counts=Counter()
    for current in queue.cases_for_refresh(limit):
        key=current["case_key"];gen=current["generation"];now=clock()
        try:
            basis=read_current(key,now)
            if basis is None:
                state="source_unavailable" if queue.unavailable(key,now,gen) else "generation_conflict"
            else:state=queue.sync(basis,now,gen,{"kind":"local_refresh"})["state"]
        except QueueLimit:
            queue.defer_failed_check(key,gen,now);state="capacity_blocked"
        except (sqlite3.Error,ValueError,TypeError,KeyError,AttributeError,OverflowError):
            queue.defer_failed_check(key,gen,now);state="local_check_unavailable"
        counts[state]+=1
    return dict(counts=dict(sorted(counts.items())),external_calls=0,publication_ready=False)
