# Re-observe only legacy local hot posts of the verified official broadcast.
# At most one bounded ordinary Telegram read per six hours; reserve before API.
def official_model_lifecycle_summary(c,peer,now):
 if peer is None:return dict(current=0,missing=0,recheck={})
 r=c.execute("""SELECT coalesce(sum(l.revision IS NOT NULL AND l.deleted=0),0),coalesce(sum(l.revision IS NULL),0)
 FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
 WHERE m.chat=? AND m.ts BETWEEN ? AND ? AND length(m.text) BETWEEN 1 AND 16000
 AND coalesce(l.deleted,0)=0""",(peer,now-3*86400,now)).fetchone()
 checks=dict(c.execute("SELECT state,count(*) FROM official_model_rechecks WHERE peer=? AND checked>=? GROUP BY state",(peer,now-7*86400)))
 return dict(current=r[0],missing=r[1],recheck=checks)
def official_model_recheck_reserve(peer,now):
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if _model_official_peer(c)!=peer:return []
  due=c.execute('SELECT next_due FROM official_model_recheck_budget WHERE id=1').fetchone()[0]
  if due>now:return []
  rows=c.execute("""SELECT m.id FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
   LEFT JOIN official_model_rechecks r ON r.peer=m.chat AND r.mid=m.id
   WHERE m.chat=? AND m.ts BETWEEN ? AND ? AND l.revision IS NULL AND length(m.text) BETWEEN 1 AND 16000
   AND (r.mid IS NULL OR r.checked<=?) ORDER BY m.ts,m.id LIMIT 5""",(peer,now-3*86400,now,now-21600)).fetchall()
  ids=[x[0] for x in rows if type(x[0]) is int and 1<=x[0]<=2**31-1]
  if ids:
   c.execute('UPDATE official_model_recheck_budget SET next_due=? WHERE id=1',(now+21600,))
   c.executemany("INSERT INTO official_model_rechecks VALUES(?,?,?,'reserved') ON CONFLICT(peer,mid) DO UPDATE SET checked=excluded.checked,state=excluded.state",[(peer,mid,now) for mid in ids])
  return ids
def official_model_recheck_finish(peer,mid,now,status):
 if status not in ('observed_current','mismatch','not_returned','provider_error','floodwait','local_db_error','local_io_error','local_store_error','local_deferred'):raise ValueError('recheck status')
 with db() as c:c.execute('UPDATE official_model_rechecks SET state=?,checked=? WHERE peer=? AND mid=? AND state=\'reserved\'',(status,now,peer,mid))
def official_model_observe_unversioned(c,peer,mid,ts,text,media,ref):
 # Remote message just observed via ordinary source route, exact local
 # content/date/media. Revision 1 means first tracked local snapshot,
 # not that the provider never edited the post.
 if _model_official_peer(c)!=peer:return False
 r=c.execute("SELECT text,ts,media FROM messages WHERE chat=? AND id=?",(peer,mid)).fetchone()
 if not r or not isinstance(text,str) or r[0]!=text or r[1]!=ts or r[2]!=media:return False
 return c.execute('INSERT OR IGNORE INTO message_lifecycle(chat,id,edit_ts,media_ref) VALUES(?,?,0,?)',(peer,mid,ref)).rowcount==1
