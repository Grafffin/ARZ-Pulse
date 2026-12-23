"""Synthetic SQLite cost of fair per-channel bounded reference scan, no live data."""
import sqlite3,time
from forum_link_reference import match_known
conn=sqlite3.connect(':memory:')
conn.executescript('''CREATE TABLE messages(chat INTEGER,id INTEGER,ts INTEGER,text TEXT,media INTEGER,PRIMARY KEY(chat,id));
CREATE TABLE message_lifecycle(chat INTEGER,id INTEGER,revision INTEGER NOT NULL DEFAULT 1,deleted INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(chat,id));''')
now=1800000000
peers=list(range(-1000000000103,-1000000000000))
sample='Фиктивная игровая новость '+('описание '*30)
rows=[(peer,mid,now-400+mid,sample+(' https://forum.arizona-rp.com/threads/111/' if mid==400 and idx%10==0 else ''),0) for idx,peer in enumerate(peers) for mid in range(1,401)]
conn.executemany('INSERT INTO messages VALUES(?,?,?,?,?)',rows)
conn.execute('INSERT INTO message_lifecycle VALUES(?,?,?,?)',(peers[0],400,2,1))
# Caller already passes verified public-only peers and handles. The SQL selects
# the most recent message IDs in each channel before evaluating text. Date and
# deleted checks then filter. Never fill unused slots by scanning another peer.
query='''SELECT m.id,m.ts,substr(m.text,1,16000),coalesce(l.revision,1)
FROM (SELECT id,chat,ts,text FROM messages WHERE chat=? ORDER BY id DESC LIMIT ?) m
LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
WHERE coalesce(l.deleted,0)=0 AND m.ts BETWEEN ? AND ?'''
plan=conn.execute('EXPLAIN QUERY PLAN '+query,(peers[0],40,now-30*86400,now+3600)).fetchall()
assert any('SEARCH messages USING INDEX' in x[3] for x in plan) and not any('SCAN messages' in x[3] for x in plan),plan
limit=4000
per,extra=divmod(limit,len(peers))
start=time.perf_counter();scanned=0;matches=0
for i,peer in enumerate(peers):
 batch=conn.execute(query,(peer,per+int(i<extra),now-30*86400,now+3600)).fetchall()
 scanned+=len(batch)
 for mid,ts,body,rev in batch:
  matches+=bool(match_known(body,'forum:111',set()))
elapsed=(time.perf_counter()-start)*1000
assert scanned==3999 and matches==10,(scanned,matches)
print('SQL PLAN:', '; '.join(x[3] for x in plan))
print(f'PASS {len(rows)} synthetic records / {len(peers)} channels, {scanned} checked, {matches} exact matches, {elapsed:.2f} ms total SQL+parser, no network.')
