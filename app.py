import hmac, base64, secrets, resource, urllib.parse, os, sqlite3, json, asyncio, time, shutil, gzip, html, threading
from pathlib import Path
from PIL import Image, ImageOps
import hashlib, io, datetime, re
import radar, semantic, ocr
Image.MAX_IMAGE_PIXELS=25_000_000
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from telethon import TelegramClient, events, errors
ROOT=Path(__file__).resolve().parent; DATA=ROOT/'data'; DATA.mkdir(exist_ok=True)
def db():
 c=sqlite3.connect(DATA/'pulse.db',timeout=30); c.execute('PRAGMA journal_mode=WAL'); return c
with db() as c:
 c.execute('CREATE TABLE IF NOT EXISTS messages(chat INTEGER,id INTEGER,ts INTEGER,text TEXT,media INTEGER,PRIMARY KEY(chat,id))')
 c.execute('CREATE TABLE IF NOT EXISTS counters(name TEXT PRIMARY KEY,value INTEGER)')
with db() as c:
 c.execute('CREATE TABLE IF NOT EXISTS sources(name TEXT PRIMARY KEY, peer INTEGER, status TEXT DEFAULT "pending", history INTEGER DEFAULT 0)')
 c.execute('CREATE TABLE IF NOT EXISTS seen(chat INTEGER,id INTEGER,PRIMARY KEY(chat,id)) WITHOUT ROWID')
 c.execute('INSERT OR IGNORE INTO seen SELECT chat,id FROM messages')
with db() as c:
 for col,typ in [('cursor','INTEGER'),('checked','INTEGER DEFAULT 0'),('success','INTEGER DEFAULT 0'),('interval','INTEGER DEFAULT 300'),('next_due','INTEGER DEFAULT 0')]:
  if col not in {r[1] for r in c.execute('PRAGMA table_info(sources)')}:c.execute(f'ALTER TABLE sources ADD COLUMN {col} {typ}')
 c.execute('CREATE TABLE IF NOT EXISTS catalog(id TEXT PRIMARY KEY, platform TEXT, payload TEXT)')
 c.execute('CREATE TABLE IF NOT EXISTS removed_sources(name TEXT PRIMARY KEY COLLATE NOCASE)')
 c.execute('CREATE TABLE IF NOT EXISTS managed_chats(peer INTEGER PRIMARY KEY)')
with db() as c:
 c.execute('CREATE TABLE IF NOT EXISTS attachments(chat INTEGER,id INTEGER,kind TEXT,path TEXT,PRIMARY KEY(chat,id))')
 c.execute('CREATE TABLE IF NOT EXISTS channel_info(peer INTEGER PRIMARY KEY,title TEXT,username TEXT)')
MEDIA=DATA/'media'; MEDIA.mkdir(exist_ok=True)
ocr.init(db)
def media_kind(m):
 if m.sticker or m.gif:return 'ignored'
 if m.photo:return 'photo'
 if m.document and (m.document.mime_type or '').startswith('image/') and m.document.mime_type!='image/gif':return 'photo'
 if m.video:return 'video'
 return 'other' if m.media else 'none'
def encode_image(raw):
 with Image.open(io.BytesIO(raw)) as im:
  if im.width*im.height>25_000_000 or getattr(im,'is_animated',False):return None
  im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((1920,1920));out=io.BytesIO();im.save(out,'WEBP',quality=86,method=3);return out.getvalue()
def import_catalog(raw):
 items=json.loads(raw)['sources']
 if not isinstance(items,list) or len(items)>10000:raise ValueError('Invalid catalog')
 with db() as c:
  for item in items:
   if not isinstance(item,dict) or not isinstance(item.get('id'),str) or not isinstance(item.get('platform'),str):raise ValueError('Invalid source')
   c.execute('INSERT INTO catalog VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET platform=excluded.platform,payload=excluded.payload',(item['id'],item['platform'],json.dumps(item,ensure_ascii=False)))
   name=item.get('handle')
   if item['platform']=='tg' and item.get('status')!='excluded' and isinstance(name,str) and name and name.isascii() and all(x.isalnum() or x=='_' for x in name):
    if not c.execute('SELECT 1 FROM removed_sources WHERE name=?',(name,)).fetchone():c.execute('INSERT OR IGNORE INTO sources(name,history) VALUES(?,?)',(name.lower(),20))
def seed_telegram():
 items=json.loads((ROOT/'telegram-sources.json').read_text())['sources']
 with db() as c:
  c.execute('CREATE TABLE IF NOT EXISTS subscriptions(name TEXT PRIMARY KEY, joined INTEGER)')
  for item in items:
   c.execute('INSERT OR IGNORE INTO catalog VALUES(?,?,?)',(item['id'],'tg',json.dumps(item)))
   if item['status']!='excluded' and not c.execute('SELECT 1 FROM removed_sources WHERE name=?',(item['handle'],)).fetchone() and not c.execute('SELECT 1 FROM sources WHERE lower(name)=?',(item['handle'].lower(),)).fetchone():
    c.execute('INSERT INTO sources(name,history) VALUES(?,20)',(item['handle'].lower(),))
seed_telegram()
def config(): return json.loads((ROOT/'config.json').read_text())
def archive():
 cutoff=int(time.time())-3*86400
 with db() as c:
  rows=c.execute('SELECT * FROM messages WHERE ts<? ORDER BY ts LIMIT 10000',(cutoff,)).fetchall()
  if not rows:return
  p=DATA/f'archive-{time.time_ns()}.jsonl.gz'; tmp=p.with_suffix('.tmp')
  with gzip.open(tmp,'wt',encoding='utf8') as f:
   for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')
  with open(tmp,'rb') as f:os.fsync(f.fileno())
  tmp.rename(p)
  c.executemany('DELETE FROM messages WHERE chat=? AND id=?',[(r[0],r[1]) for r in rows])
  c.execute("INSERT INTO counters VALUES('archived',?) ON CONFLICT(name) DO UPDATE SET value=value+excluded.value",(len(rows),))
def capacity():
 return sum(p.stat().st_size for p in DATA.rglob('*') if p.is_file())<5*1024**3 and shutil.disk_usage(DATA).free>8*1024**3
def add_sources(values, history=0):
 with db() as c:
  for v in values:
   v=v.strip().removeprefix('https://t.me/').removeprefix('@')
   if v and len(v)<=100 and all(x.isalnum() or x in '_-' for x in v):
    v=v.lower();c.execute('DELETE FROM removed_sources WHERE name=?',(v,));c.execute('INSERT OR IGNORE INTO sources(name,history) VALUES(?,?)',(v,history))
TOKEN=(ROOT/'panel.password').read_text().strip() if (ROOT/'panel.password').exists() else ''
CSRF=secrets.token_urlsafe(24)
def source_link(name):
 if not re.fullmatch(r'[A-Za-z0-9_]+',name) or name.isdigit():return ''
 return f'<a style="color:#9dbaff" target="_blank" rel="noopener noreferrer" href="https://t.me/{name}">Открыть / вступить</a>'
def catalog_html(items):
 out='<h3>Полный каталог</h3>'
 for platform in sorted({i['platform'] for i in items}):
  group=[i for i in items if i['platform']==platform]
  out+=f'<details><summary>{html.escape(platform)} — {len(group)}</summary><table>'
  for i in group:
   url=i.get('discord_invite') or i.get('url') or ''
   if not isinstance(url,str) or not url.startswith('https://'):url=''
   label=html.escape(str(i.get('name') or i['id'])); status=html.escape(str(i.get('status','')))
   link=f'<a style="color:#9dbaff" target="_blank" rel="noopener noreferrer" href="{html.escape(url,quote=True)}">Открыть / вступить</a>' if url else ''
   out+=f'<tr><td>{label}<td>{status}<td>{link}</tr>'
  out+='</table></details>'
 return out
class Panel(BaseHTTPRequestHandler):
 def auth(self):
  expected='Basic '+base64.b64encode(('admin:'+TOKEN).encode()).decode()
  if TOKEN and hmac.compare_digest(self.headers.get('Authorization',''),expected):return True
  self.send_response(401);self.send_header('WWW-Authenticate','Basic realm="ARZ Pulse"');self.end_headers();return False
 def do_POST(self):
  if not self.auth():return
  try:
   size=int(self.headers.get('Content-Length','0'))
   if not 0<size<=8388608:raise ValueError()
   f=urllib.parse.parse_qs(self.rfile.read(size).decode())
   if f.get('csrf',[''])[0]!=CSRF:raise ValueError()
   if self.path=='/add':add_sources(f.get('sources',[''])[0].replace(',','\n').splitlines(),max(0,min(1000,int(f.get('history',['0'])[0]))))
   elif self.path=='/import':import_catalog(f['catalog'][0])
   elif self.path=='/interval':
    with db() as c:c.execute('UPDATE sources SET interval=? WHERE name=?',(max(120,min(3600,int(f['interval'][0]))),f['name'][0]))
   elif self.path=='/remove':
    names=f.get('name',[])
    if not names or len(names)>10000:raise ValueError()
    with db() as c:
     for name in names:
      c.execute('INSERT OR IGNORE INTO removed_sources VALUES(?)',(name.lower(),))
      c.execute('DELETE FROM sources WHERE lower(name)=lower(?)',(name,))
      c.execute('DELETE FROM subscriptions WHERE lower(name)=lower(?)',(name,))
   else:raise ValueError()
  except (ValueError,KeyError,TypeError):self.send_error(400);return
  self.send_response(303);self.send_header('Location','/');self.end_headers()
 def do_GET(self):
  if not self.auth():return
  if self.path.startswith('/media/'):
   name=self.path[7:]
   if not re.fullmatch(r'[a-f0-9]{64}\.webp',name):self.send_error(404);return
   path=MEDIA/name
   if not path.is_file():self.send_error(404);return
   self.send_response(200);self.send_header('Content-Type','image/webp');self.send_header('Cache-Control','private, max-age=3600');self.end_headers();self.wfile.write(path.read_bytes());return
  with db() as c:
   catalog_count=c.execute('SELECT count(*) FROM catalog').fetchone()[0]; n=c.execute('SELECT count(*) FROM messages').fetchone()[0]; a=c.execute("SELECT value FROM counters WHERE name='archived'").fetchone(); rows=c.execute('SELECT m.chat,m.id,m.text,m.ts,coalesce(i.title,cast(m.chat as text)),i.username,a.path,a.kind FROM messages m LEFT JOIN channel_info i ON i.peer=m.chat LEFT JOIN attachments a ON a.chat=m.chat AND a.id=m.id ORDER BY m.ts DESC LIMIT 50').fetchall(); sources=c.execute('SELECT name,status,peer,(SELECT count(*) FROM seen WHERE chat=sources.peer) FROM sources ORDER BY name').fetchall()
  esc=html.escape
  with db() as c:
   catalog=[json.loads(r[0]) for r in c.execute('SELECT payload FROM catalog ORDER BY platform,id')]
   managed={r[0] for r in c.execute('SELECT peer FROM managed_chats')}
   joined=dict(c.execute('SELECT name,joined FROM subscriptions'))
   titles=dict(c.execute('SELECT peer,title FROM channel_info'))
   timing={r[0]:r[1:] for r in c.execute("SELECT name,success,interval FROM sources")}
  hidden=f'<input type=hidden name=csrf value="{CSRF}">'
  from panel_ui import header, source_table
  query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
  page=query.get('page',['sources'])[0]
  body=header(page,n,a[0] if a else 0,shutil.disk_usage(DATA).free/1024**3,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,os.getloadavg()[0],capacity())
  if page=='sources':
   body+=source_table(sources,catalog,joined,managed,timing,hidden,query,titles)
   body+=f'<details class="panel"><summary>Добавить источник / импорт каталога</summary><form method=post action=/import>{hidden}<textarea name=catalog placeholder="JSON каталога"></textarea><button>Импорт</button></form><form method=post action=/add>{hidden}<textarea name=sources placeholder="@канал или ссылка"></textarea><input type=number name=history min=0 max=1000 value=20><button>Добавить</button></form></details>'
  elif page=='catalog':body+=catalog_html(catalog)
  elif page=='radar':body+='<h2>Радар инфоповодов</h2><p>Предварительная оценка, не проверка фактов.</p>'
  with db() as c:
   exists=c.execute("SELECT 1 FROM sqlite_master WHERE name='radar_events'").fetchone()
   events_rows=c.execute('SELECT score,category,summary,members FROM radar_events ORDER BY score DESC LIMIT 30').fetchall() if exists else []
   stats=c.execute('SELECT count(*),coalesce(sum(spam),0) FROM radar').fetchone() if exists else (0,0)
  body+=f'<section>Модель: {esc(semantic.status)} · Обработано: {stats[0]} · Возможная реклама: {stats[1]} · OCR: {esc(ocr.status)}</section>'
  for score,cat,summary,members in (events_rows if page=='radar' else []):
   ids=json.loads(members); body+=f'<article><small>{esc(cat)} · Приоритет {score}/100 · Сообщений {len(ids)} · Каналов {len(set(x[0] for x in ids))}</small>\n{esc(summary)}'
   with db() as c:
    for peer,mid in ids[:10]:
     info=c.execute('SELECT username,title FROM channel_info WHERE peer=?',(peer,)).fetchone()
     if info and info[0] and re.fullmatch(r'[A-Za-z0-9_]+',info[0]):body+=f'<div><a style="color:#9dbaff" href="https://t.me/{info[0]}/{mid}" target="_blank" rel="noopener noreferrer">{esc(info[1] or info[0])} · {mid}</a></div>'
   body+='</article>'
  if page=='feed':body+='<h2>Последние сообщения</h2>' 
  for chat,mid,text,ts,title,user,path,kind in (rows if page=='feed' else []):
   link=f'https://t.me/{user}/{mid}' if user and re.fullmatch(r'[A-Za-z0-9_]+',user) else ''
   stamp=datetime.datetime.fromtimestamp(ts,datetime.timezone.utc).strftime('%d.%m.%Y %H:%M UTC')
   body+=f'<article><small>{esc(title)} · {stamp}</small>\n{esc(text or ("" if path else "[вложение]"))}'
   if link:body+=f' <a style="color:#9dbaff" href="{link}" target="_blank" rel="noopener noreferrer">Оригинал</a>'
   if path:body+=f'<div><a href="/media/{esc(path)}"><img loading="lazy" style="max-width:100%;max-height:420px;border-radius:8px" src="/media/{esc(path)}"></a></div>'
   if path:
    with db() as c: recognized=c.execute('SELECT text FROM image_ocr WHERE path=?',(path,)).fetchone()
    if recognized and recognized[0]:body+=f'<details><summary>Текст изображения (OCR)</summary>{esc(recognized[0])}</details>'
   body+='</article>'

  self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write((body+'</main></body></html>').encode())
async def main():
 from telethon import utils, functions, types
 cfg=config(); client=TelegramClient(str(DATA/'telegram'),int(cfg['api_id']),cfg['api_hash']); await client.connect()
 if not await client.is_user_authorized(): raise RuntimeError('Run login.py first')
 if not (DATA/'sources.initialized').exists():
  add_sources(cfg.get('sources',[]));(DATA/'sources.initialized').touch()
 active=set()
 async def organize(entity,peer):
  if not isinstance(entity,types.Channel) or getattr(entity,'left',True):return
  with db() as c:
   if c.execute('SELECT 1 FROM managed_chats WHERE peer=?',(peer,)).fetchone():return
  inp=await client.get_input_entity(entity)
  await client(functions.account.UpdateNotifySettingsRequest(peer=types.InputNotifyPeer(peer=inp),settings=types.InputPeerNotifySettings(mute_until=2147483647)))
  await client.edit_folder(inp,folder=1)
  with db() as c:c.execute('INSERT OR IGNORE INTO managed_chats VALUES(?)',(peer,))
 async def subscriptions():
  while True:
   try:
    with db() as c: names={r[0].lower() for r in c.execute('SELECT name FROM sources')}
    found=set()
    async for dialog in client.iter_dialogs():
     entity=dialog.entity
     if isinstance(entity,types.Channel) and (getattr(entity,'username',None) or '').lower() in names:
      found.add(entity.username.lower())
      await organize(entity,utils.get_peer_id(entity))
    with db() as c:c.executemany("INSERT OR REPLACE INTO subscriptions VALUES(?,?)",[(n,int(n in found)) for n in names])
   except errors.FloodWaitError as e:await asyncio.sleep(e.seconds+5)
   except Exception as e:print('Subscriptions:',type(e).__name__,flush=True)
   await asyncio.sleep(120)

 async def store(peer,m):
  with db() as c:
   if not c.execute('SELECT 1 FROM sources WHERE peer=?',(peer,)).fetchone():return False
  kind=media_kind(m)
  if kind=='ignored' and not m.raw_text:
   with db() as c:c.execute('INSERT OR IGNORE INTO seen VALUES(?,?)',(peer,m.id))
   return True
  if not capacity():return False
  with db() as c:
   if c.execute('INSERT OR IGNORE INTO seen VALUES(?,?)',(peer,m.id)).rowcount:
    c.execute('INSERT OR IGNORE INTO messages VALUES(?,?,?,?,?)',(peer,m.id,int(m.date.timestamp()),m.raw_text,int(kind not in ('ignored','none'))))
  if kind=='photo':
   with db() as c:done=c.execute('SELECT 1 FROM attachments WHERE chat=? AND id=?',(peer,m.id)).fetchone()
   if not done:
    try:
     size=getattr(m.file,'size',None)
     if size and size<=12*1024**2 and capacity():
      raw=await client.download_media(m,file=bytes)
      if raw and len(raw)<=12*1024**2:
       encoded=await asyncio.to_thread(encode_image,raw)
       if encoded and capacity():
        name=hashlib.sha256(encoded).hexdigest()+'.webp'; dest=MEDIA/name
        if not dest.exists():
         tmp=MEDIA/(name+'.'+secrets.token_hex(4)+'.tmp');tmp.write_bytes(encoded);os.replace(tmp,dest)
        with db() as c:c.execute('INSERT OR IGNORE INTO attachments VALUES(?,?,?,?)',(peer,m.id,kind,name))
    except errors.FloodWaitError:raise
    except Exception as e:print('Media:',type(e).__name__,flush=True)
  return True
 @client.on(events.NewMessage())
 async def receive(e):
  if e.chat_id in active:await store(e.chat_id,e.message)
 async def refresh():
  entities={}
  while True:
   with db() as c:rows=c.execute('SELECT name,peer,history,cursor FROM sources WHERE CASE WHEN coalesce(next_due,0)>0 THEN next_due ELSE coalesce(checked,0)+interval END<=cast(strftime("%s","now") as integer) ORDER BY CASE WHEN coalesce(next_due,0)>0 THEN next_due ELSE coalesce(checked,0)+interval END,name').fetchall()
   with db() as c:active.intersection_update({r[0] for r in c.execute("SELECT peer FROM sources")})
   for name,peer,history,cursor in rows:
    if not capacity():break
    try:
     entity=entities.get(name)
     if entity is None:
      entity=await client.get_entity(int(name) if name.lstrip('-').isdigit() else name);entities[name]=entity
     peer=utils.get_peer_id(entity)
     with db() as c:
      if not c.execute('UPDATE sources SET peer=? WHERE name=?',(peer,name)).rowcount:continue
     active.add(peer)
     with db() as c:c.execute('INSERT OR REPLACE INTO channel_info VALUES(?,?,?)',(peer,getattr(entity,'title',name),getattr(entity,'username',None)))
     with db() as c:old=c.execute('SELECT m.id FROM messages m LEFT JOIN attachments a ON a.chat=m.chat AND a.id=m.id WHERE m.chat=? AND m.media=1 AND a.id IS NULL ORDER BY m.ts DESC LIMIT 10',(peer,)).fetchall()
     if old:
      for m in await client.get_messages(entity,ids=[r[0] for r in old]):
       if m is None:continue
       kind=media_kind(m)
       if kind=='ignored':
        with db() as c:
         if m.raw_text:c.execute('UPDATE messages SET media=0 WHERE chat=? AND id=?',(peer,m.id))
         else:c.execute('DELETE FROM messages WHERE chat=? AND id=?',(peer,m.id))
       else:
        await store(peer,m)
        with db() as c:c.execute('INSERT OR IGNORE INTO attachments VALUES(?,?,?,NULL)',(peer,m.id,kind))
     partial=False
     if cursor is None:
      latest=await client.get_messages(entity,limit=1)
      cursor=latest[0].id if latest else 0
      if history:
       complete=True
       async for m in client.iter_messages(entity,limit=history,max_id=cursor+1):
        if not await store(peer,m):complete=False;break
       if not complete:partial=True
      if not partial:
       with db() as c:c.execute('UPDATE sources SET cursor=?,history=0 WHERE name=?',(cursor,name))
     else:
      # Read one sentinel beyond the page, never advance the cursor past stored data.
      processed=0
      async for m in client.iter_messages(entity,min_id=cursor,reverse=True,limit=201):
       if processed>=200 or not await store(peer,m):
        partial=True;break
       cursor=m.id;processed+=1
       with db() as c:c.execute('UPDATE sources SET cursor=? WHERE name=?',(cursor,name))
     now=int(time.time())
     with db() as c:
      if partial:
       c.execute('UPDATE sources SET peer=?,status=?,checked=?,next_due=? WHERE name=?',(peer,'Очередь: продолжение',now,now+15,name))
      else:
       c.execute('UPDATE sources SET peer=?,status=?,checked=?,success=?,next_due=0 WHERE name=?',(peer,'Опрос OK',now,now,name))
    except errors.FloodWaitError as e:
     with db() as c:c.execute('UPDATE sources SET status=? WHERE name=?',(f'FloodWait {e.seconds}s',name))
     await asyncio.sleep(e.seconds+5)
    except Exception as e:
     entities.pop(name,None)
     with db() as c:c.execute('UPDATE sources SET status=?,checked=?,next_due=0 WHERE name=?',(type(e).__name__,int(time.time()),name))
    await asyncio.sleep(2)
   await asyncio.sleep(15)
 async def maintenance():
  while True:
   if shutil.disk_usage(DATA).free>8*1024**3:await asyncio.to_thread(archive)
   await asyncio.sleep(300)
 async def analyze():
  while True:
   try:
    await asyncio.to_thread(radar.run,db)
    if capacity():await asyncio.to_thread(ocr.run,db,MEDIA)
   except Exception as e:print('Radar:',type(e).__name__,flush=True)
   await asyncio.sleep(60)
 tasks=[asyncio.create_task(refresh()),asyncio.create_task(subscriptions()),asyncio.create_task(maintenance()),asyncio.create_task(analyze())]
 try:await client.run_until_disconnected()
 finally:
  for task in tasks:task.cancel()
  await client.disconnect()
if __name__=='__main__':
 import sys
 if len(sys.argv)==3 and sys.argv[1]=='--import':
  import_catalog(Path(sys.argv[2]).read_text());sys.exit(0)
 threading.Thread(target=ThreadingHTTPServer(('127.0.0.1',8788),Panel).serve_forever,daemon=True).start();asyncio.run(main())
