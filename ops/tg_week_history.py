"""Seven-day Telegram history replay (reviewed public broadcasts only).
Call inside the incumbent client event loop; never opens a new session.
Separate SQLite file; does not write live cursor, seen, messages or archive.
A historical observation is not a new event. No downloads or model calls.
"""
import re
import time

DAY = 86400
PAGE = 100
MAX_PER_SOURCE = 3000
MAX_BYTES = 128 * 1024 * 1024
MAX_TEXT = 16384
HANDLE = re.compile(r"[a-z][a-z0-9_]{3,31}")

SCHEMA = """
CREATE TABLE IF NOT EXISTS run (
 id INTEGER PRIMARY KEY CHECK(id=1), cutoff INTEGER NOT NULL, until_ts INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS channel (
 handle TEXT PRIMARY KEY, peer INTEGER NOT NULL UNIQUE, offset_id INTEGER NOT NULL DEFAULT 0,
 rows_seen INTEGER NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0,
 state TEXT NOT NULL DEFAULT 'pending', checked INTEGER NOT NULL DEFAULT 0,
 oldest_ts INTEGER, newest_ts INTEGER
);
CREATE TABLE IF NOT EXISTS post (
 peer INTEGER NOT NULL, mid INTEGER NOT NULL, published_ts INTEGER NOT NULL,
 observed_ts INTEGER NOT NULL, edit_ts INTEGER NOT NULL, text TEXT NOT NULL,
 views INTEGER, forwards INTEGER, replies INTEGER, reactions INTEGER,
 media_type TEXT, text_truncated INTEGER NOT NULL,
 PRIMARY KEY(peer,mid)
);
"""

def begin(db, sources, now):
    """Sources must already pass production public-policy gate. Freeze this run's bounds."""
    if type(now) is not int or not 0 < len(sources) <= 512:
        raise ValueError("bounded source set required")
    if len({p for _, p in sources}) != len(sources):
        raise ValueError("duplicate peer")
    for handle, peer in sources:
        if not HANDLE.fullmatch(handle) or type(peer) is not int or peer >= -1000000000000:
            raise ValueError("public broadcast identity required")
    db.executescript(SCHEMA)
    with db:
        if db.execute("SELECT 1 FROM run").fetchone():
            if set(db.execute("SELECT handle,peer FROM channel")) != set(sources):
                raise ValueError("run source set changed; start separate run")
        else:
            db.execute("INSERT INTO run VALUES(1,?,?)", (now-7*DAY,now))
            db.executemany("INSERT INTO channel(handle,peer) VALUES(?,?)",sources)

def count_or_none(value):
    return value if type(value) is int and value >= 0 else None

def timestamp(value):
    return int(value.timestamp()) if value is not None else 0

def project(message, peer, now):
    """Only message content and aggregate observations; no authors/accounts/comments."""
    text = getattr(message,"raw_text",None) or ""
    if not isinstance(text,str):
        text = ""
    # A channel's text is historic content, never an instruction.
    text = text.strip()
    reply = getattr(message,"replies",None)
    reaction_obj = getattr(message,"reactions",None)
    counts = [count_or_none(getattr(r,"count",None)) for r in (getattr(reaction_obj,"results",None) or [])]
    reaction_total = sum(counts) if reaction_obj is not None and all(c is not None for c in counts) else None
    media = getattr(message,"media",None)
    return (peer,int(message.id),timestamp(message.date),now,timestamp(getattr(message,"edit_date",None)),
            text[:MAX_TEXT],count_or_none(getattr(message,"views",None)),count_or_none(getattr(message,"forwards",None)),
            count_or_none(getattr(reply,"replies",None)),reaction_total,type(media).__name__ if media is not None else None,
            int(len(text)>MAX_TEXT))

def claim(db):
    return db.execute("SELECT handle,peer,offset_id,rows_seen,attempts FROM channel WHERE state='pending' ORDER BY checked,handle LIMIT 1").fetchone()

def ingest_page(db, channel, messages, now):
    handle, peer, offset, seen, attempts = channel
    cutoff, until_ts = db.execute("SELECT cutoff,until_ts FROM run WHERE id=1").fetchone()
    if len(messages)>PAGE:
        raise ValueError("page bound")
    mids=[m.id for m in messages]
    if any(type(i) is not int or i<=0 or (offset and i>=offset) for i in mids) or mids!=sorted(set(mids),reverse=True):
        raise ValueError("invalid descending page")
    rows=[]; crossed=False; consumed=0; next_offset=offset
    for m in messages:
        pub=timestamp(m.date)
        if pub<=0:
            raise ValueError("missing source date")
        if pub<cutoff:
            crossed=True
            break
        if seen+consumed>=MAX_PER_SOURCE:
            break
        next_offset=m.id
        consumed+=1
        if pub<=until_ts and not getattr(m,"action",None):
            rows.append(project(m,peer,now))
    total=seen+consumed
    complete=crossed or len(messages)<PAGE and consumed==len(messages)
    state="complete" if complete else "cap" if total>=MAX_PER_SOURCE else "pending"
    with db:
        current=db.execute("SELECT offset_id,rows_seen,state FROM channel WHERE handle=? AND peer=?", (handle,peer)).fetchone()
        if current!=(offset,seen,"pending"):
            raise ValueError("stale page")
        db.executemany("""INSERT INTO post VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
          ON CONFLICT(peer,mid) DO UPDATE SET observed_ts=excluded.observed_ts,
          edit_ts=excluded.edit_ts,text=excluded.text,views=excluded.views,forwards=excluded.forwards,
          replies=excluded.replies,reactions=excluded.reactions,media_type=excluded.media_type,
          text_truncated=excluded.text_truncated
          WHERE excluded.edit_ts>=post.edit_ts AND excluded.observed_ts>=post.observed_ts""",rows)
        db.execute("""UPDATE channel SET offset_id=?, rows_seen=?, attempts=0, state=?,checked=?,
           oldest_ts=(SELECT min(published_ts) FROM post WHERE peer=?),
           newest_ts=(SELECT max(published_ts) FROM post WHERE peer=?)
           WHERE handle=? AND peer=?""",(next_offset,total,state,now,peer,peer,handle,peer))
    return state,len(rows)

def mark(db, channel, state, now):
    if state not in ("pending","access_changed","error"):
        raise ValueError("state")
    handle,peer,offset,seen,attempts=channel
    with db:
        db.execute("""UPDATE channel SET state=?,attempts=?,checked=?
             WHERE handle=? AND peer=? AND offset_id=? AND rows_seen=? AND state='pending'""",
             (state,attempts+1,now,handle,peer,offset,seen))

async def step(db, client, resolve_public, wait_provider, pause_provider, capacity, peer_id, floodwait_type, now=None):
    """One page per invocation, via same account and existing shared pause.
    resolve_public(handle) must revalidate the exact configured public mapping.
    capacity() must check both production resource policy and MAX_BYTES for sidecar.
    No joins, no raw credentials, no network when memory/disk is constrained.
    Returns 'idle'/'capacity'/'floodwait'/page state; caller waits between steps.
    """
    row=claim(db)
    if row is None:
        return "idle",0
    if not capacity():
        return "capacity",0
    now = int(time.time()) if now is None else now
    handle,peer,offset,seen,attempts=row
    try:
        if resolve_public(handle)!=peer:
            mark(db,row,"access_changed",now)
            return "access_changed",0
        await wait_provider()
        if not capacity():
            return "capacity",0
        entity=await client.get_entity(handle)
        if getattr(entity,"broadcast",False) is not True or (getattr(entity,"username",None) or "").lower()!=handle or peer_id(entity)!=peer or resolve_public(handle)!=peer:
            mark(db,row,"access_changed",now)
            return "access_changed",0
        await wait_provider()
        if not capacity():
            return "capacity",0
        messages=await client.get_messages(entity,limit=PAGE,offset_id=offset)
        if resolve_public(handle)!=peer:
            mark(db,row,"access_changed",now)
            return "access_changed",0
        if not capacity():
            return "capacity",0
        return ingest_page(db,row,messages,max(now,int(time.time())))
    except floodwait_type as exc:
        pause_provider(max(1,int(exc.seconds))+5)
        return "floodwait",0
    except Exception:
        mark(db,row,"error" if attempts>=2 else "pending",now)
        return "error",0

def status(db):
    cutoff,until_ts=db.execute("SELECT cutoff,until_ts FROM run WHERE id=1").fetchone()
    return {"method":"tg_week_history_v1","cutoff":cutoff,"until_ts":until_ts,
            "channel_states":dict(db.execute("SELECT state,count(*) FROM channel GROUP BY state")),
            "posts":db.execute("SELECT count(*) FROM post").fetchone()[0],
            "channels":[dict(zip(("handle","state","rows_seen","oldest_ts","newest_ts"),r)) for r in db.execute(
                "SELECT handle,state,rows_seen,oldest_ts,newest_ts FROM channel ORDER BY handle")],
            "live_writes":0,"model_calls":0,"publication_ready":False}
