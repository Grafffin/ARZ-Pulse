"""Conservative Telegram scheduling and public discussion lead policy.
Pure/local components; no network and no AI calls. Integration must use incumbent
authorized client and a single shared account gate for every real RPC.
"""
from dataclasses import dataclass
import hashlib
import re
import sqlite3

MINUTE=60
HOUR=3600
DAY=86400
# Starting policy, not promised Telegram quotas. Tune from observed errors.
INTERVAL={"high":15*MINUTE,"medium":45*MINUTE,"low":2*HOUR,"dormant":4*HOUR}
FIELDS=("views","forwards","replies","reactions")
PRIORITY={"live_high":0,"live_medium":1,"live_low":2,"comment":3,"stats":4,"history":5,"identity":6}
HANDLE=re.compile(r"[a-z][a-z0-9_]{3,31}")
LEAD=re.compile(r"(?i)\b(?:фикс(?:ы|а|ов|нули|анули)?|исправ(?:или|лен[оаы]?|ление)|починили|откат(?:или)?|патч|обновление|компенсаци[яию]|разбан|блокировк[аи]|отменили|временно отключили)\b")
RISK=re.compile(r"(?i)(?:\b(?:паспорт|снилс|доксинг|деанон|домашний адрес|номер телефона|пароль|токен доступа|api[_ -]?key)\b|sk-or-v1-|[\w.%+-]+@[\w.-]+\.[a-z]{2,}|(?:\+?\d[\s()-]*){11,})")

@dataclass(frozen=True)
class SourceQuality:
    verified_public:bool
    official:bool=False
    editorial_value:int|None=None # 1-10 rubric, not popularity
    confirmed_original_leads_7d:int=0
    posts_7d:int|None=None
    last_signal_at:int|None=None
    subscribed:bool|None=None # true only from current verified membership; unknown polls normally

def tier(q,now):
    if not q.verified_public:return "excluded"
    if q.official:return "high"
    if q.editorial_value is not None and not 1<=q.editorial_value<=10:raise ValueError("value")
    fresh_signal=q.last_signal_at is not None and 0<=now-q.last_signal_at<=24*HOUR
    if q.confirmed_original_leads_7d>=2 or (q.editorial_value is not None and q.editorial_value>=8) or fresh_signal:return "high"
    if q.posts_7d==0 and q.confirmed_original_leads_7d==0:return "dormant"
    if q.editorial_value is not None and q.editorial_value<=3 and q.confirmed_original_leads_7d==0:return "low"
    # Unknown stays medium, not treated as low quality.
    return "medium"

def due_at(q,now,identity,last_success,backlog=False):
    t=tier(q,now)
    if t=="excluded":return None
    # Stable per-source jitter avoids all sources becoming due after restart.
    if backlog:return max(now,last_success+30) # still subject to global gate
    interval=INTERVAL[t]
    # Passive events on existing memberships; sparse watchdog to recover gaps.
    # Unknown or unsubscribed means full, ordinary polling, no auto-joining.
    if q.subscribed is True:interval=min(8*HOUR,interval*3)
    jitter=int(hashlib.sha256(str(identity).encode()).hexdigest()[:8],16)%(interval//5+1)
    if not last_success:return now+jitter
    return last_success+interval+jitter

def next_job(jobs,now):
    """jobs: {kind, due, stable_key}. Live takes priority; late low work ages."""
    eligible=[j for j in jobs if j["kind"] in PRIORITY and j["due"]<=now]
    if not eligible:return None
    def rank(j):
        # Aging every hour prevents starvation, but batch still yields to urgent live.
        age=min(4,max(0,(now-j["due"])//HOUR))
        p=PRIORITY[j["kind"]]
        return (max(1,p-age) if p else 0,j["due"],j["stable_key"])
    return min(eligible,key=rank)

SCHEMA="""
CREATE TABLE IF NOT EXISTS tg_account_budget(
 id INTEGER PRIMARY KEY CHECK(id=1), next_allowed INTEGER NOT NULL DEFAULT 0,
 flood_until INTEGER NOT NULL DEFAULT 0, window_start INTEGER NOT NULL DEFAULT 0,
 calls INTEGER NOT NULL DEFAULT 0
);
INSERT OR IGNORE INTO tg_account_budget(id) VALUES(1);
"""

def init_budget(db):
    db.executescript(SCHEMA)

def reserve(db,now,*,gap_sec=8,per_minute=6):
    """One persisted account-wide reservation before each actual RPC.
    No parallel burst. Consumes reservations even on cancelled calls.
    The conservative starting values are adjustable only through reviewed config.
    """
    if type(now) is not int or not 4<=gap_sec<=120 or not 1<=per_minute<=12:raise ValueError("budget")
    db.execute("BEGIN IMMEDIATE")
    try:
        next_allowed,flood,window,calls=db.execute("SELECT next_allowed,flood_until,window_start,calls FROM tg_account_budget WHERE id=1").fetchone()
        if now<window:
            # Clock reversal must not reopen the budget.
            db.rollback();return dict(allowed=False,reason="clock_backwards",retry_at=window+60)
        if now>=window+60:window,calls=now,0
        retry=max(next_allowed,flood,window+60 if calls>=per_minute else 0)
        if now<retry:
            db.rollback();return dict(allowed=False,reason="floodwait" if flood>now else "pace",retry_at=retry)
        db.execute("UPDATE tg_account_budget SET next_allowed=?,window_start=?,calls=? WHERE id=1",(now+gap_sec,window,calls+1))
        db.commit();return dict(allowed=True,reason="reserved",retry_at=now+gap_sec)
    except BaseException:
        db.rollback();raise

def record_floodwait(db,now,seconds):
    if type(seconds) is not int or seconds<=0:raise ValueError("seconds")
    # No artificial upper cap; a long provider instruction remains binding.
    with db:db.execute("UPDATE tg_account_budget SET flood_until=MAX(flood_until,?) WHERE id=1",(now+seconds+5,))

def measure(message,observed_at):
    """Extract counts already returned by ordinary message retrieval; no increment."""
    def count(x):return x if type(x) is int and x>=0 else None
    reply=getattr(message,"replies",None)
    reaction=getattr(message,"reactions",None)
    entries=getattr(reaction,"results",None)
    vals=[count(getattr(x,"count",None)) for x in entries] if entries is not None else None
    return {"observed_at":observed_at,"views":count(getattr(message,"views",None)),
            "forwards":count(getattr(message,"forwards",None)),
            "replies":count(getattr(reply,"replies",None)),
            "reactions":sum(vals) if vals is not None and all(v is not None for v in vals) else None}

def metric_delta(previous,current):
    if previous is None or current["observed_at"]<=previous["observed_at"]:return None
    return {k:None if previous.get(k) is None or current.get(k) is None else current[k]-previous[k] for k in FIELDS}

def next_snapshot(published_at,now,observed_ages,source_tier):
    """Age-relative checkpoints; overdue checkpoints are skipped, never invented."""
    if source_tier not in ("high","medium","low","dormant") or now<published_at:return None
    targets=(HOUR,6*HOUR,24*HOUR) if source_tier=="high" else (6*HOUR,24*HOUR) if source_tier=="medium" else (24*HOUR,)
    for age in targets:
        if age in observed_ages:continue
        due=published_at+age
        if due+HOUR>=now:return max(now,due)
    return None

def comment_due(*,verified_public_channel,verified_public_discussion,source_tier,published_at,now,previous,current,lead_hint=False,
                last_completed_reply_count=None,first_known_reply_count=None,scan_in_progress=False,exploration_slot=False):
    if not verified_public_channel or not verified_public_discussion or source_tier not in ("high","medium"):return False
    if not 0<=now-published_at<=48*HOUR or current is None:return False
    if scan_in_progress:return True # resume a bounded partial scan after restart
    n=current.get("replies")
    if type(n) is not int or n<=0:return False
    if lead_hint:return True
    baseline=last_completed_reply_count if type(last_completed_reply_count) is int else first_known_reply_count
    if type(baseline) is not int or baseline<0:
        # Unknown baseline cannot be treated as zero. A bounded first look is
        # deliberately allowed for high priority or exploratory medium work.
        return source_tier=="high" or exploration_slot
    if last_completed_reply_count is None and exploration_slot:return True
    growth=n-baseline
    return growth>=(1 if source_tier=="high" else 3)

def comment_lead(*,channel_handle,post_id,discussion_handle,comment_id,text,published_at,verified_public_channel,verified_public_discussion):
    """Selective anonymous lead, not a fact or person dossier.
    The exact public discussion link is retained for editorial verification.
    Never resolve private discussion links or download media for a comment.
    """
    if not verified_public_channel or not verified_public_discussion:return None
    if not (HANDLE.fullmatch(channel_handle) and HANDLE.fullmatch(discussion_handle)):return None
    if any(type(v) is not int or v<=0 for v in (post_id,comment_id,published_at)):return None
    if not isinstance(text,str) or not LEAD.search(text) or RISK.search(text):return None
    return {"post_url":f"https://t.me/{channel_handle}/{post_id}","comment_url":f"https://t.me/{discussion_handle}/{comment_id}",
            "published_at":published_at,"excerpt":" ".join(text.split())[:400],"kind":"unverified_public_comment_lead",
            "verified_fact":False,"author_id":None}
