import semantic
import re, math, time, collections, hashlib
STOP=set('это как что так для или уже еще его она они мы вы на по из за от до не но же то все был быть есть там тут про при который когда если очень просто только тоже свой этот того где кто чем над под'.split())
TOPICS={'Обновления':r'обновлен|патч|ивент|промокод|лихорадк|payday|добавил|релиз','Экономика':r'цен[аыу]|экономик|рынок|инфляц|крафт|донат|az.coins','Проблемы':r'баг|дюп|сбой|краш|откат|уязвим|не работает','Сообщество':r'бан|забан|конфликт|скандал|слив|админ|семь[яию]|блокиров'}
def tokens(s):
 return set(w[:7] for w in re.findall(r'[а-яёa-z0-9_]{3,}',s.lower().replace('ё','е')) if w not in STOP)
def classify(s,media):
 t=s.lower(); cats=[k for k,p in TOPICS.items() if re.search(p,t)]; spam=bool(re.search(r'куплю|продам|скупаю|розыгрыш|подпишись|вступай',t)); score=min(100,15+20*len(cats)+min(20,len(tokens(s)))+10*bool(media)-35*spam)
 return max(0,score),cats,spam

def normalized_copy(s):
 # Exact normalized text only. Do not remove URLs, names, numbers, or punctuation.
 # The hash is used only in this bounded pass; never persisted or exported.
 return hashlib.sha256(' '.join(s.casefold().split()).encode()).digest()

def group_candidates(candidates,vectors,server_names=()):
 # A candidate is a topic signal, never proof that two reports are independent.
 server_rx=[(name,re.compile(r'(?<![а-яёa-z0-9])'+re.escape(name.casefold())+r'(?![а-яёa-z0-9])')) for name in sorted(set(server_names))]
 groups=[];index=collections.defaultdict(set);copies={};seen=set()
 for row in candidates:
  if row[:2] in seen:continue
  seen.add(row[:2]);words=tokens(row[3]);digest=normalized_copy(row[3])
  cats=set(row[5].split(', ')) - {'Другое'}
  servers={name for name,rx in server_rx if rx.search(row[3].casefold())}
  best=copies.get(digest);similarity=0.0
  if best is None:
   matches=collections.Counter(i for w in words for i in index[w])
   for i,n in matches.most_common(30):
    g=groups[i];lead=g['rows'][0]
    if abs(row[2]-lead[2])>21600 or (servers and g['servers'] and servers!=g['servers']) or not cats&g['cats']:continue
    overlap=len(words & g['words']);sim=overlap/max(1,len(words | g['words']))
    if overlap>=3 and sim>=.38 and sim>similarity:best=i;similarity=sim
   if best is None and row[:2] in vectors:
    import numpy as np
    v=vectors[row[:2]]
    for i,g in enumerate(groups):
     lead=g['rows'][0];u=vectors.get(lead[:2])
     if u is None or abs(row[2]-lead[2])>21600 or row[5]!=lead[5] or (servers and g['servers'] and servers!=g['servers']):continue
     sim=float(np.dot(v,u)/max(1e-9,np.linalg.norm(v)*np.linalg.norm(u)))
     if sim>=.90 and len(words & g['words'])>=1 and sim>similarity:best=i;similarity=sim
  if best is None:
   best=len(groups);groups.append(dict(words=words,rows=[row],servers=servers,cats=cats,digests={digest}))
   for w in words:index[w].add(best)
  else:
   g=groups[best];g['rows'].append(row);g['digests'].add(digest);g['servers'].update(servers)
  copies[digest]=best
 return groups

def run(db,eligible=None,server_names=()):
 now=int(time.time())
 with db() as c:
  c.execute('CREATE TABLE IF NOT EXISTS counters(name TEXT PRIMARY KEY,value INTEGER)')
  c.execute("INSERT OR IGNORE INTO counters VALUES('radar_epoch',0)")
  c.execute('CREATE TABLE IF NOT EXISTS radar(chat INTEGER,id INTEGER,score INTEGER,category TEXT,spam INTEGER,PRIMARY KEY(chat,id))')
  c.execute('CREATE TABLE IF NOT EXISTS radar_events(key TEXT PRIMARY KEY,score INTEGER,category TEXT,summary TEXT,members TEXT,updated INTEGER)')
  cols={r[1] for r in c.execute('PRAGMA table_info(radar_events)')}
  for col in ('distinct_texts','copy_count','channel_count'):
   if col not in cols:c.execute('ALTER TABLE radar_events ADD COLUMN '+col+' INTEGER NOT NULL DEFAULT 0')
  # Production passes a policy resolver, tests may use explicit synthetic sources.
  peers=tuple(sorted(set(eligible(c)))) if eligible else None
  if peers is not None and not peers:
   c.execute('DELETE FROM radar_events');c.execute("INSERT INTO counters VALUES('radar_last_rebuild',?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",(now,));return
  gate='' if peers is None else ' AND m.chat IN ('+','.join('?' for _ in peers)+')'
  args=() if peers is None else peers
  if c.execute("SELECT 1 FROM sqlite_master WHERE name='message_lifecycle'").fetchone():gate+=" AND NOT EXISTS(SELECT 1 FROM message_lifecycle l WHERE l.chat=m.chat AND l.id=m.id AND l.deleted=1)"
  # Only current hot messages from eligible channels (attachments are one row per message).
  rows=c.execute("SELECT m.chat,m.id,m.ts,substr(coalesce(m.text,'') || char(10) || coalesce(o.text,''),1,16000),m.media FROM messages m LEFT JOIN attachments a ON a.chat=m.chat AND a.id=m.id LEFT JOIN image_ocr o ON o.path=a.path LEFT JOIN radar r ON r.chat=m.chat AND r.id=m.id WHERE r.id IS NULL"+gate+" ORDER BY m.ts DESC LIMIT 1000",args).fetchall()
  for chat,mid,ts,s,media in rows:
   score,cats,spam=classify(s or '',media);c.execute('INSERT OR IGNORE INTO radar VALUES(?,?,?,?,?)',(chat,mid,score,', '.join(cats) or 'Другое',int(spam)))
  c.execute('DELETE FROM radar WHERE NOT EXISTS (SELECT 1 FROM messages m WHERE m.chat=radar.chat AND m.id=radar.id)')
  candidates=c.execute("SELECT m.chat,m.id,m.ts,substr(coalesce(m.text,'') || char(10) || coalesce(o.text,''),1,16000),r.score,r.category FROM messages m LEFT JOIN attachments a ON a.chat=m.chat AND a.id=m.id LEFT JOIN image_ocr o ON o.path=a.path JOIN radar r ON r.chat=m.chat AND r.id=m.id WHERE m.ts>? AND r.score>=40 AND length(coalesce(m.text,'') || coalesce(o.text,''))>=20"+gate+" ORDER BY m.ts DESC LIMIT 800",(now-86400,*args)).fetchall()
  epoch=c.execute("SELECT value FROM counters WHERE name='radar_epoch'").fetchone()[0]
  # Release SQLite write lock before CPU inference.
  c.commit()
  vectors=semantic.vectors(candidates,db)
  groups=group_candidates(candidates,vectors,server_names)
  import json
  c.execute('BEGIN IMMEDIATE')
  if c.execute("SELECT value FROM counters WHERE name='radar_epoch'").fetchone()[0]!=epoch:return
  current=set(eligible(c)) if eligible else None
  c.execute('DELETE FROM radar_events')
  c.execute("INSERT INTO counters VALUES('radar_last_rebuild',?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",(now,))
  for group in groups:
   rs=group['rows']
   if current is not None and any(r[0] not in current for r in rs):continue
   lead=max(rs,key=lambda r:r[4]);channels=len(set(r[0] for r in rs));unique=len(group['digests'])
   # Copies don't increase the editorial score. Different texts help triage
   # (still not independent proof, never label them as verified).
   score=min(100,lead[4]+min(12,4*(unique-1)));key=hashlib.sha256(str((lead[0],lead[1])).encode()).hexdigest()[:20]
   c.execute('INSERT INTO radar_events(key,score,category,summary,members,updated,distinct_texts,copy_count,channel_count) VALUES(?,?,?,?,?,?,?,?,?)',(key,score,lead[5],lead[3][:500],json.dumps([[r[0],r[1]] for r in rs]),now,unique,len(rs)-unique,channels))
