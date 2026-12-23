import semantic
import re, math, time, collections, hashlib
STOP=set('это как что так для или уже еще его она они мы вы на по из за от до не но же то все был быть есть там тут про при который когда если очень просто только тоже свой этот того где кто чем над под'.split())
TOPICS={'Обновления':r'обновлен|патч|ивент|промокод|лихорадк|payday|добавил|релиз','Экономика':r'цен[аыу]|экономик|рынок|инфляц|крафт|донат|az.coins','Проблемы':r'баг|дюп|сбой|краш|откат|уязвим|не работает','Сообщество':r'бан|забан|конфликт|скандал|слив|админ|семь[яию]|блокиров'}
def tokens(s):
 return set(w[:7] for w in re.findall(r'[а-яёa-z0-9_]{3,}',s.lower().replace('ё','е')) if w not in STOP)
def classify(s,media):
 t=s.lower(); cats=[k for k,p in TOPICS.items() if re.search(p,t)]; spam=bool(re.search(r'куплю|продам|скупаю|розыгрыш|подпишись|вступай',t)); score=min(100,15+20*len(cats)+min(20,len(tokens(s)))+10*bool(media)-35*spam)
 return max(0,score),cats,spam

def run(db):
 now=int(time.time())
 with db() as c:
  c.execute('CREATE TABLE IF NOT EXISTS counters(name TEXT PRIMARY KEY,value INTEGER)')
  c.execute("INSERT OR IGNORE INTO counters VALUES('radar_epoch',0)")
  c.execute('CREATE TABLE IF NOT EXISTS radar(chat INTEGER,id INTEGER,score INTEGER,category TEXT,spam INTEGER,PRIMARY KEY(chat,id))')
  c.execute('CREATE TABLE IF NOT EXISTS radar_events(key TEXT PRIMARY KEY,score INTEGER,category TEXT,summary TEXT,members TEXT,updated INTEGER)')
  rows=c.execute('SELECT m.chat,m.id,m.ts,coalesce(m.text,\'\') || char(10) || coalesce(o.text,\'\'),m.media FROM messages m LEFT JOIN attachments a ON a.chat=m.chat AND a.id=m.id LEFT JOIN image_ocr o ON o.path=a.path LEFT JOIN radar r ON r.chat=m.chat AND r.id=m.id WHERE r.id IS NULL ORDER BY m.ts DESC LIMIT 1000').fetchall()
  for chat,mid,ts,s,media in rows:
   score,cats,spam=classify(s or '',media);c.execute('INSERT OR IGNORE INTO radar VALUES(?,?,?,?,?)',(chat,mid,score,', '.join(cats) or 'Другое',int(spam)))
  c.execute('DELETE FROM radar WHERE NOT EXISTS (SELECT 1 FROM messages m WHERE m.chat=radar.chat AND m.id=radar.id)')
  candidates=c.execute('SELECT m.chat,m.id,m.ts,coalesce(m.text,\'\') || char(10) || coalesce(o.text,\'\'),r.score,r.category FROM messages m LEFT JOIN attachments a ON a.chat=m.chat AND a.id=m.id LEFT JOIN image_ocr o ON o.path=a.path JOIN radar r ON r.chat=m.chat AND r.id=m.id WHERE m.ts>? AND r.score>=40 AND length(coalesce(m.text,\'\') || coalesce(o.text,\'\'))>=20 ORDER BY m.ts DESC LIMIT 800',(now-86400,)).fetchall()
  epoch=c.execute("SELECT value FROM counters WHERE name='radar_epoch'").fetchone()[0]
  # Release SQLite write lock before CPU inference.
  c.commit()
  vectors=semantic.vectors(candidates,db)
  groups=[]; index=collections.defaultdict(set)
  for row in candidates:
   words=tokens(row[3]); matches=collections.Counter(i for w in words for i in index[w]); best=None; similarity=.0
   for i,n in matches.most_common(30):
    g=groups[i]; overlap=len(words & g[0]); sim=overlap/max(1,len(words | g[0]))
    if overlap>=3 and sim>=.38 and sim>similarity:best=i;similarity=sim
   if best is None and row[:2] in vectors:
    import numpy as np
    v=vectors[row[:2]]
    for i,g in enumerate(groups):
     lead=g[1][0]; u=vectors.get(lead[:2])
     if u is None or abs(row[2]-lead[2])>21600 or row[5]!=lead[5]:continue
     sim=float(np.dot(v,u)/max(1e-9,np.linalg.norm(v)*np.linalg.norm(u)))
     if sim>=.90 and len(words & g[0])>=1 and sim>similarity:best=i;similarity=sim
   if best is None:
    best=len(groups);groups.append((words,[row]));
    for w in words:index[w].add(best)
   else:groups[best][1].append(row)
  import json
  c.execute('BEGIN IMMEDIATE')
  if c.execute("SELECT value FROM counters WHERE name='radar_epoch'").fetchone()[0]!=epoch:return
  c.execute('DELETE FROM radar_events')
  for words,rs in groups:
   lead=max(rs,key=lambda r:r[4]); peers=len(set(r[0] for r in rs)); score=min(100,lead[4]+min(20,5*(peers-1))); key=hashlib.sha256(str((lead[0],lead[1])).encode()).hexdigest()[:20]
   c.execute('INSERT INTO radar_events VALUES(?,?,?,?,?,?)',(key,score,lead[5],lead[3][:500],json.dumps([[r[0],r[1]] for r in rs]),now))
