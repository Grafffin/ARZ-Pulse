"""P48 local editorial action journal. Notes preserved under stale tokens;
directed candidate links aren't event mergers. No publication or live write."""
from contextlib import closing
import sqlite3,json,re
from cases.brief.dependencies import digest
from .review_targets import valid_key

class ReviewJournal:
    def __init__(self,path,*,initialize=True):
        from pathlib import Path
        self.path=Path(path)
        if not initialize:return
        with closing(sqlite3.connect(path,timeout=10)) as c,c:
            c.execute("CREATE TABLE IF NOT EXISTS review_actions(seq INTEGER PRIMARY KEY AUTOINCREMENT,case_id TEXT NOT NULL,projection TEXT NOT NULL,action TEXT NOT NULL,payload TEXT NOT NULL,request_id TEXT NOT NULL UNIQUE,created INTEGER NOT NULL)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_review_actions_case_seq ON review_actions(case_id,seq)")
    def actions(self,case_id,limit=200):
        if not valid_key(case_id) or type(limit) is not int or not 1<=limit<=500:raise ValueError("review_history_bounds")
        with closing(sqlite3.connect(str(self.path.resolve().as_uri())+"?mode=ro",uri=True)) as c:
            rows=c.execute("SELECT seq,projection,action,payload,created FROM review_actions WHERE case_id=? ORDER BY seq DESC LIMIT ?",(case_id,limit)).fetchall()
            return [dict(seq=r[0],projection=r[1],action=r[2],payload=json.loads(r[3]),created=r[4]) for r in reversed(rows)]
    def apply(self,*,case_id,current_projection,expected_projection,expected_seq,action,payload,now):
        if not valid_key(case_id) or any(not isinstance(t,str) or not re.fullmatch(r"[0-9a-f]{64}",t) for t in (current_projection,expected_projection)) or type(expected_seq) is not int or expected_seq<0 or type(now) is not int:raise ValueError("review_scope")
        if action not in ("note","defer","link","split","undo") or not isinstance(payload,dict):raise ValueError("review_operation")
        if action in ("note","defer"):
            if set(payload)!={"text"} or not isinstance(payload["text"],str) or not 1<=len(payload["text"].strip())<=2000:raise ValueError("review_text")
        elif action=="link":
            if set(payload)!={"target_id","target_projection","reason"} or not valid_key(payload["target_id"]) or payload["target_id"]==case_id or not isinstance(payload["target_projection"],str) or not re.fullmatch(r"[0-9a-f]{64}",payload["target_projection"]) or not isinstance(payload["reason"],str) or not 1<=len(payload["reason"])<=300:raise ValueError("candidate_link")
        else:
            if set(payload)!={"action_seq","reason"} or type(payload["action_seq"]) is not int or payload["action_seq"]<1 or not isinstance(payload["reason"],str) or not 1<=len(payload["reason"])<=300:raise ValueError("review_reversal")
        req=digest([case_id,expected_projection,expected_seq,action,payload])
        with closing(sqlite3.connect(self.path,timeout=10,isolation_level=None)) as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                old=c.execute("SELECT seq,action FROM review_actions WHERE request_id=?",(req,)).fetchone()
                if old:c.rollback();return dict(state="duplicate",seq=old[0])
                seq=c.execute("SELECT coalesce(max(seq),0) FROM review_actions WHERE case_id=?",(case_id,)).fetchone()[0]
                stale=expected_projection!=current_projection or expected_seq!=seq
                if stale:
                    if action=="note":
                        # Preserve draft separately; never overwrite a current note.
                        n=c.execute("INSERT INTO review_actions(case_id,projection,action,payload,request_id,created) VALUES(?,?,?,?,?,?)",(case_id,expected_projection,"stale_draft",json.dumps(payload,ensure_ascii=False),req,now)).lastrowid
                        c.commit();return dict(state="conflict_draft_saved",seq=n)
                    c.rollback();return dict(state="conflict",seq=seq)
                if action in ("undo","split"):
                    target=c.execute("SELECT action,projection FROM review_actions WHERE seq=? AND case_id=?",(payload["action_seq"],case_id)).fetchone()
                    if not target or target[0] not in ("note","defer","link") or action=="split" and target[0]!="link":raise ValueError("review_reversal_target")
                    prior=c.execute("SELECT payload FROM review_actions WHERE case_id=? AND action IN ('undo','split')",(case_id,)).fetchall()
                    if any(json.loads(r[0]).get("action_seq")==payload["action_seq"] for r in prior):c.rollback();return dict(state="conflict",seq=seq)
                n=c.execute("INSERT INTO review_actions(case_id,projection,action,payload,request_id,created) VALUES(?,?,?,?,?,?)",(case_id,current_projection,action,json.dumps(payload,ensure_ascii=False),req,now)).lastrowid
                c.commit();return dict(state="saved",seq=n)
            except BaseException:c.rollback();raise
