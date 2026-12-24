"""Read-only archive admission estimator for existing messages schema.
No message content, IDs or filenames in output. Never grants mutation authority.
Caller must supply an independently proven DB/inflight growth bound; unknown
means blocked, never assume zero. Currently exercised only on synthetic DB.
"""
from .policy import MAX_ROWS, MAX_RAW, MAX_ROW, archive_reservation, decide, nonnegative

def estimate_message_batch(c, cutoff, *, limit=MAX_ROWS):
    if type(cutoff) is not int or cutoff<0 or type(limit) is not int or not 1<=limit<=MAX_ROWS:raise ValueError('invalid cutoff/limit')
    # Bounded oldest-first selection. SQLite returns byte counts/types only,
    # not identifiers or raw bodies. JSON worst-case escape 6 bytes per UTF-8
    # byte plus exact numeric representation and conservative separators.
    rows=c.execute("""SELECT typeof(chat),typeof(id),typeof(ts),typeof(text),typeof(media),
       length(CAST(chat AS TEXT)),length(CAST(id AS TEXT)),length(CAST(ts AS TEXT)),
       coalesce(length(CAST(text AS BLOB)),0),length(CAST(media AS TEXT))
       FROM messages WHERE ts<? ORDER BY ts,chat,id LIMIT ?""",(cutoff,limit+1)).fetchall()
    total=0;count=0;reason='ready' if rows else 'empty';truncated=len(rows)>limit
    for row in rows[:limit]:
        if tuple(row[i] for i in (0,1,2,4))!=('integer',)*4 or row[3] not in ('text','null') or any(type(x) is not int or x<0 for x in row[5:]):
            truncated=True;reason='invalid_row_shape';break
        if row[8]>MAX_ROW:
            truncated=True;reason='oversize_row';break
        size=sum(row[i] for i in (5,6,7,9))+6*row[8]+64
        if size>MAX_ROW:
            truncated=True;reason='oversize_row';break
        if total+size>MAX_RAW:
            truncated=True;reason='batch_byte_bound';break
        total+=size;count+=1
    return dict(row_count=count,raw_upper_bound_bytes=total,batch_truncated=truncated,reason=reason)

def archive_admission_preview(c, snapshot, cutoff, *, db_growth_bytes=None, other_inflight_bytes=None, previously_paused=False):
    batch=estimate_message_batch(c,cutoff)
    result=dict(method='archive_admission_preview_v1',batch=batch,archive_allowed=False,ingest_allowed=None,can_mutate=False,projected_data_bytes=None,projected_free_bytes=None,reserved_bytes=None,reasons=[])
    if batch['row_count']==0:
        result['reasons']=[batch['reason']];return result
    if not nonnegative(db_growth_bytes) or not nonnegative(other_inflight_bytes):
        result['reasons']=['growth_bound_unknown'];return result
    reserve=archive_reservation(batch['raw_upper_bound_bytes'],batch['row_count'],db_growth_bytes=db_growth_bytes,other_inflight_bytes=other_inflight_bytes)
    result.update(decide(snapshot,reserve,previously_paused=previously_paused))
    # Even on a passing projected bound this is an estimate, not an admission
    # lock or permission to prune. Integration needs shared reservations.
    result['can_mutate']=False
    return result
