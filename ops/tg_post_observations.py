"""SQLite storage for aggregate post metrics and selective public comment leads.
Caller verifies current public channel identity and exact linked public thread
through the authorized API. No new session, joins, author records or uploads.
"""
from ops import tg_adaptive_policy as policy
import sqlite3
DAY=86400
SCHEMA="""
CREATE TABLE IF NOT EXISTS tg_post_metric(
 peer INTEGER NOT NULL, mid INTEGER NOT NULL, published_ts INTEGER NOT NULL,
 observed_ts INTEGER NOT NULL, views INTEGER, forwards INTEGER, replies INTEGER, reactions INTEGER,
 PRIMARY KEY(peer,mid,observed_ts)
);
CREATE TABLE IF NOT EXISTS tg_comment_cursor(
 peer INTEGER NOT NULL, post_mid INTEGER NOT NULL, discussion_peer INTEGER NOT NULL,
 thread_mid INTEGER NOT NULL, last_mid INTEGER NOT NULL DEFAULT 0,
 comments_observed INTEGER NOT NULL DEFAULT 0, checked INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(peer,post_mid)
);
CREATE TABLE IF NOT EXISTS tg_comment_watch(
 peer INTEGER NOT NULL, post_mid INTEGER NOT NULL, first_known_count INTEGER,
 last_completed_count INTEGER, scan_target_count INTEGER, scan_started INTEGER,
 PRIMARY KEY(peer,post_mid)
);
CREATE TABLE IF NOT EXISTS tg_comment_lead(
 peer INTEGER NOT NULL, post_mid INTEGER NOT NULL, discussion_peer INTEGER NOT NULL,
 comment_mid INTEGER NOT NULL, published_ts INTEGER NOT NULL, observed_ts INTEGER NOT NULL,
 post_url TEXT NOT NULL, comment_url TEXT NOT NULL, excerpt TEXT NOT NULL,
 PRIMARY KEY(peer,post_mid,discussion_peer,comment_mid)
);
"""
def init(db):
    db.executescript(SCHEMA)
def positive(v):return type(v) is int and v>0
def public_peer(v):return type(v) is int and v<-1000000000000
def safe_count(v):return v if type(v) is int and v>=0 else None

def save_metric(db,*,peer,mid,published_at,measurement,verified_public_channel):
    if not verified_public_channel or not public_peer(peer) or not positive(mid) or not positive(published_at):return False
    at=measurement.get("observed_at")
    if not positive(at) or not published_at<=at<=published_at+8*DAY:return False
    v=[safe_count(measurement.get(k)) for k in policy.FIELDS]
    with db:
        db.execute("INSERT OR IGNORE INTO tg_post_metric VALUES(?,?,?,?,?,?,?,?)",(peer,mid,published_at,at,*v))
    return True

def snapshots(db,peer,mid):
    return [dict(zip(("observed_at",*policy.FIELDS),r)) for r in db.execute(
        "SELECT observed_ts,views,forwards,replies,reactions FROM tg_post_metric WHERE peer=? AND mid=? ORDER BY observed_ts DESC LIMIT 2",(peer,mid)).fetchall()[::-1]]

def note_comment_count(db,peer,post_mid,count,verified_public_channel,verified_public_discussion):
    if not (verified_public_channel and verified_public_discussion and public_peer(peer) and positive(post_mid)):return False
    n=safe_count(count)
    with db:
        db.execute("""INSERT INTO tg_comment_watch(peer,post_mid,first_known_count) VALUES(?,?,?)
                      ON CONFLICT(peer,post_mid) DO UPDATE SET first_known_count=COALESCE(first_known_count,excluded.first_known_count)""",(peer,post_mid,n))
    return True

def comment_watch(db,peer,post_mid):
    r=db.execute("SELECT first_known_count,last_completed_count,scan_target_count,scan_started FROM tg_comment_watch WHERE peer=? AND post_mid=?",(peer,post_mid)).fetchone()
    return {"first_known_reply_count":r[0] if r else None,"last_completed_reply_count":r[1] if r else None,
            "scan_target_count":r[2] if r else None,"scan_in_progress":bool(r and r[3] is not None)}

def begin_comment_scan(db,peer,post_mid,count,now,verified_public_channel,verified_public_discussion):
    if not positive(now) or not note_comment_count(db,peer,post_mid,count,verified_public_channel,verified_public_discussion):return False
    with db:
        db.execute("""UPDATE tg_comment_watch SET scan_target_count=?,scan_started=? WHERE peer=? AND post_mid=? AND scan_started IS NULL""",(safe_count(count),now,peer,post_mid))
    return True

def ingest_comments(db,*,peer,post_mid,channel_handle,discussion_peer,thread_mid,discussion_handle,rows,observed_at,
                    verified_public_channel,verified_public_discussion,verified_thread_link,page_size=100):
    """Accept one ascending, complete provider page after stored cursor.
    Every row must be proven to belong to the exact thread before advancing.
    Keep only gameplay-related leads with source pointers, not author records.
    """
    if not (verified_public_channel and verified_public_discussion and verified_thread_link):return {"state":"not_public_or_unverified","saved":0}
    if not all(public_peer(x) for x in (peer,discussion_peer)) or not all(positive(x) for x in (post_mid,thread_mid,observed_at)):raise ValueError("identity")
    if not (policy.HANDLE.fullmatch(channel_handle) and policy.HANDLE.fullmatch(discussion_handle)):raise ValueError("handle")
    if not 1<=page_size<=100 or len(rows)>page_size:raise ValueError("page bound")
    db.execute("BEGIN IMMEDIATE")
    try:
        current=db.execute("SELECT discussion_peer,thread_mid,last_mid,comments_observed FROM tg_comment_cursor WHERE peer=? AND post_mid=?",(peer,post_mid)).fetchone()
        if current and current[:2]!=(discussion_peer,thread_mid):
            db.rollback();return {"state":"thread_changed","saved":0}
        cursor=current[2] if current else 0
        mids=[r.get("id") for r in rows]
        if any(not positive(i) or i<=cursor for i in mids) or mids!=sorted(set(mids)):raise ValueError("invalid ascending page")
        leads=[]
        for r in rows:
            if r.get("discussion_peer")!=discussion_peer or r.get("thread_mid")!=thread_mid:raise ValueError("foreign comment")
            at=r.get("published_at")
            if not positive(at) or at>observed_at:raise ValueError("comment date")
            lead=policy.comment_lead(channel_handle=channel_handle,post_id=post_mid,discussion_handle=discussion_handle,comment_id=r["id"],text=r.get("text"),published_at=at,verified_public_channel=True,verified_public_discussion=True)
            if lead and at>=observed_at-7*DAY:
                leads.append((peer,post_mid,discussion_peer,r["id"],at,observed_at,lead["post_url"],lead["comment_url"],lead["excerpt"]))
        db.executemany("INSERT OR IGNORE INTO tg_comment_lead VALUES(?,?,?,?,?,?,?,?,?)",leads)
        last=mids[-1] if mids else cursor
        total=(current[3] if current else 0)+len(rows)
        db.execute("""INSERT INTO tg_comment_cursor VALUES(?,?,?,?,?,?,?) ON CONFLICT(peer,post_mid)
                      DO UPDATE SET last_mid=excluded.last_mid,comments_observed=excluded.comments_observed,checked=excluded.checked""",
                   (peer,post_mid,discussion_peer,thread_mid,last,total,observed_at))
        if len(rows)<page_size:
            # Complete only the scan target captured before the first page.
            # Do not replace it with a later snapshot when the scan spans pages.
            db.execute("""UPDATE tg_comment_watch SET last_completed_count=scan_target_count,
                          scan_target_count=NULL,scan_started=NULL WHERE peer=? AND post_mid=? AND scan_started IS NOT NULL""",(peer,post_mid))
        db.commit()
        return {"state":"continuation" if len(rows)==page_size else "complete","saved":len(leads),"observed":len(rows),"last_mid":last}
    except BaseException:
        db.rollback();raise

def lead_inventory(db):
    return dict(comments_observed=db.execute("SELECT coalesce(sum(comments_observed),0) FROM tg_comment_cursor").fetchone()[0],
                comment_leads=db.execute("SELECT count(*) FROM tg_comment_lead").fetchone()[0],
                metric_snapshots=db.execute("SELECT count(*) FROM tg_post_metric").fetchone()[0],
                publication_ready=False)
