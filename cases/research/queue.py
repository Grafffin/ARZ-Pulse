"""P27 persistent local-only work queue; no network or production activation."""
from __future__ import annotations

import json
import sqlite3
import secrets
from contextlib import contextmanager,closing
from pathlib import Path
from cases.brief import validate_packet,digest
from .plan import research_checks,plan_digest

# Other planner operations are documented, but no production executors are
# registered. Never interpret a model-provided string as a command or URL.
OPERATIONS={
    "search_local_case_index":"local_fixture",
    "verify_anchor":"local_review",
    "review_conflict":"local_review",
    "read_current_reply":"unsupported_external",
    "follow_exact_case_reference":"unsupported_external",
    "compare_rule_at_event":"unsupported_external",
    "verify_game_scope":"unsupported_external",
    "verify_public_case_context":"unsupported_external",
    "verify_asset_reference":"unsupported_external",
    "verify_list_reference":"unsupported_external",
    "verify_video_pointer":"unsupported_external",
}
EXECUTABLE=frozenset({"search_local_case_index"})
RETRY=(60,300,1800)

class LocalQueue:
    def __init__(self,path):
        self.path=Path(path)
        with self._tx() as c:
            c.executescript("""
              CREATE TABLE IF NOT EXISTS local_case_current(case_id TEXT PRIMARY KEY,revision INTEGER NOT NULL,input_digest TEXT NOT NULL,token_digest TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS local_work(id TEXT PRIMARY KEY,case_id TEXT NOT NULL,revision INTEGER NOT NULL,input_digest TEXT NOT NULL,token_digest TEXT NOT NULL,plan_digest TEXT NOT NULL,kind TEXT NOT NULL,priority INTEGER NOT NULL,state TEXT NOT NULL,reason TEXT NOT NULL,due INTEGER,attempts INTEGER NOT NULL DEFAULT 0,lease TEXT,lease_until INTEGER,result TEXT);
              CREATE INDEX IF NOT EXISTS local_work_ready ON local_work(state,due,priority,id);
              CREATE TABLE IF NOT EXISTS local_work_changes(seq INTEGER PRIMARY KEY AUTOINCREMENT,job_id TEXT NOT NULL,state TEXT NOT NULL,ts INTEGER NOT NULL);
            """)

    @contextmanager
    def _tx(self):
        with closing(sqlite3.connect(self.path,timeout=10,isolation_level=None)) as c:
            c.row_factory=sqlite3.Row
            c.execute("BEGIN IMMEDIATE")
            try:yield c;c.commit()
            except BaseException:c.rollback();raise

    def _change(self,c,id,state,now):
        c.execute("INSERT INTO local_work_changes(job_id,state,ts) VALUES(?,?,?)",(id,state,now))

    def submit(self,packet,current_tokens,now):
        if not isinstance(packet,dict) or packet.get("mode")!="synthetic":raise ValueError("synthetic_packet_only")
        validate_packet(packet,current_tokens)
        if packet["input_digest"]!=digest({k:v for k,v in packet.items() if k not in ("as_of","revision","input_digest")}):
            raise ValueError("input_digest_mismatch")
        checks=research_checks(packet,capabilities=("local_index",));pd=plan_digest(packet,checks)
        case,rev,source=packet["case_id"],packet["revision"],packet["input_digest"];td=digest(current_tokens)
        with self._tx() as c:
            old=c.execute("SELECT revision,input_digest,token_digest FROM local_case_current WHERE case_id=?",(case,)).fetchone()
            if old and (rev<old[0] or rev==old[0] and (source,td)!=(old[1],old[2])):raise ValueError("stale_or_conflicting_case_revision")
            if not old or rev>old[0]:
                ids=c.execute("SELECT id FROM local_work WHERE case_id=? AND state IN ('queued','running','blocked','retry','done')",(case,)).fetchall()
                c.execute("UPDATE local_work SET state='superseded',reason='case_revision_changed',lease=NULL,lease_until=NULL,due=NULL,result=NULL WHERE case_id=? AND state IN ('queued','running','blocked','retry','done')",(case,))
                for row in ids:self._change(c,row[0],"superseded",now)
                c.execute("INSERT OR REPLACE INTO local_case_current VALUES(?,?,?,?)",(case,rev,source,td))
            for check in checks:
                kind=check["kind"]
                if kind not in OPERATIONS:raise ValueError("unknown_operation")
                state="queued" if kind in EXECUTABLE and check["state"]=="due" else "blocked"
                reason="local_fixture_only" if state=="queued" else OPERATIONS[kind]
                job=digest([case,rev,source,td,kind])
                n=c.execute("INSERT OR IGNORE INTO local_work(id,case_id,revision,input_digest,token_digest,plan_digest,kind,priority,state,reason,due) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(job,case,rev,source,td,pd,kind,check["priority"],state,reason,now if state=="queued" else None)).rowcount
                if n:self._change(c,job,state,now)
        return self.rows(case)

    def lease(self,now,seconds=30):
        if type(now) is not int or type(seconds) is not int or not 1<=seconds<=120:raise ValueError("lease_bounds")
        with self._tx() as c:
            # Only safe local reads are eligible for restart; expired result
            # writers are fenced by the unique lease token.
            expired=c.execute("SELECT id,kind FROM local_work WHERE state='running' AND lease_until<=?",(now,)).fetchall()
            for r in expired:
                state="queued" if r["kind"] in EXECUTABLE else "blocked"
                c.execute("UPDATE local_work SET state=?,reason='lease_expired',due=?,lease=NULL,lease_until=NULL WHERE id=?",(state,now if state=="queued" else None,r["id"]))
                self._change(c,r["id"],state,now)
            row=c.execute("""SELECT w.* FROM local_work w JOIN local_case_current k ON k.case_id=w.case_id
                AND k.revision=w.revision AND k.input_digest=w.input_digest AND k.token_digest=w.token_digest
                WHERE w.state IN ('queued','retry') AND w.due<=? AND w.kind='search_local_case_index'
                ORDER BY w.priority DESC,w.due,w.id LIMIT 1""",(now,)).fetchone()
            if row is None:return None
            lease=secrets.token_hex(16)
            c.execute("UPDATE local_work SET state='running',lease=?,lease_until=?,attempts=attempts+1 WHERE id=?",(lease,now+seconds,row["id"]))
            self._change(c,row["id"],"running",now)
            return dict(c.execute("SELECT * FROM local_work WHERE id=?",(row["id"],)).fetchone())

    def finish(self,job_id,lease,now,*,result=None,temporary_error=False):
        if type(temporary_error) is not bool or temporary_error==(result is not None):raise ValueError("exactly_one_outcome_required")
        payload=None
        if result is not None:
            # Store only the bounded projection reference; candidate data can
            # be rebuilt from the local fixture. No raw text or external URL.
            if not isinstance(result,dict) or set(result)!={"projection_digest","status","counts"} or result["status"] not in ("candidates_found","unknown","identity_unresolved"):
                raise ValueError("result_shape")
            import re
            if not isinstance(result["projection_digest"],str) or not re.fullmatch(r"[0-9a-f]{64}",result["projection_digest"]) or not isinstance(result["counts"],dict) or set(result["counts"])!={"role","achievement","asset_relation","list_entry"} or any(type(v) is not int or not 0<=v<=5 for v in result["counts"].values()):
                raise ValueError("result_bounds")
            payload=json.dumps(result,sort_keys=True)
        with self._tx() as c:
            row=c.execute("""SELECT w.* FROM local_work w JOIN local_case_current k ON k.case_id=w.case_id
              AND k.revision=w.revision AND k.input_digest=w.input_digest AND k.token_digest=w.token_digest
              WHERE w.id=? AND w.state='running' AND w.lease=? AND w.lease_until>?""",(job_id,lease,now)).fetchone()
            if not row:return False
            if row["kind"] not in EXECUTABLE:return False
            if temporary_error:
                attempts=row["attempts"]
                state="retry" if attempts<=len(RETRY) else "blocked"
                due=now+RETRY[attempts-1] if state=="retry" else None;reason="local_temporary_error"
            else:state="done";due=None;reason="local_result"
            c.execute("UPDATE local_work SET state=?,due=?,reason=?,result=?,lease=NULL,lease_until=NULL WHERE id=?",(state,due,reason,payload,job_id))
            self._change(c,job_id,state,now)
            return True

    def rows(self,case_id):
        with closing(sqlite3.connect(self.path)) as c:
            c.row_factory=sqlite3.Row
            return [dict(r) for r in c.execute("SELECT * FROM local_work WHERE case_id=? ORDER BY revision,kind,id",(case_id,))]
