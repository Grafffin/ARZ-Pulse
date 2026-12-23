import hmac, base64, secrets, resource, urllib.parse, os, sqlite3, json, asyncio, time, shutil, gzip, html, threading
from pathlib import Path
from PIL import Image, ImageOps
import hashlib, io, datetime, re, math, stat, urllib.request, urllib.error, urllib.robotparser, html.parser, email.utils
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
with db() as c:
 c.execute("CREATE TABLE IF NOT EXISTS media_jobs(chat INTEGER,id INTEGER,status TEXT NOT NULL DEFAULT 'pending',attempts INTEGER NOT NULL DEFAULT 0,next_due INTEGER NOT NULL DEFAULT 0,last_error TEXT NOT NULL DEFAULT '',PRIMARY KEY(chat,id))")
 c.execute('CREATE INDEX IF NOT EXISTS media_jobs_due ON media_jobs(status,next_due)')
 c.execute("""CREATE TABLE IF NOT EXISTS message_lifecycle(chat INTEGER,id INTEGER,revision INTEGER NOT NULL DEFAULT 1,
  edit_ts INTEGER NOT NULL DEFAULT 0,media_ref TEXT NOT NULL DEFAULT '',media_gen INTEGER NOT NULL DEFAULT 0,
  deleted INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(chat,id))""")
 c.execute("INSERT OR IGNORE INTO counters VALUES('radar_epoch',0)")
 # Recover incomplete old hot media, including the old NULL placeholder bug.
 c.execute("""INSERT OR IGNORE INTO media_jobs(chat,id)
 SELECT m.chat,m.id FROM messages m LEFT JOIN attachments a ON a.chat=m.chat AND a.id=m.id
 WHERE m.media=1 AND (a.id IS NULL OR (a.kind='photo' AND a.path IS NULL))
 AND EXISTS(SELECT 1 FROM sources s WHERE s.peer=m.chat)""")
ocr.init(db)
# External public metadata adapters. Keep separate from Telegram AI/radar.
EXT_FORUM_NODES={3630:'Администрация',3544:'Игроки вне организаций',3545:'Лидеры',3546:'Бандиты',
 3547:'Мафии',3548:'Государственные организации',3549:'НРП-разводы',3550:'Опровержения',3551:'Серверные мероприятия'}
EXT_FORUM_BASE='https://arizona-ai.ru/api/v1/'
EXT_FORUM_RESULTS=EXT_FORUM_BASE+'forum/search/threads?'+urllib.parse.urlencode(dict(query='Аукцион завершен',nodes=3767,include_children='false',search_type='post',sort='date'))
EXT_YT_CHANNELS={'UCXotYezBideUT6nfBryO1uw': 'Arizona Games — видео', 'UCilTeYSLWrLaXuE8CNNPeAg': 'Чикардо', 'UCdjP12lbrkYBniQ8HzFZR-A': 'Sanchezics', 'UCuWNmdHbXJ0fUMvfCUC7vdg': 'ХОМЕР', 'UCdm4DqOP4GyHcMl1_SihbJQ': 'хБим.', 'UCBvmDtemcjIGaRET5FZXPBg': 'MONTA', 'UC7WXK9o6Ji0mff2ZPln7jDw': 'treyz!', 'UC9ErqoQCk1ViLjLiBCCb9iA': 'Jayscore', 'UCUnegYVRTamiOhBJxN0I7rw': 'Bobylew', 'UCdkwPZqJGBBH4Ko3kuHHEmA': 'Рина', 'UCBgO4VWzJZhTArw0yAUOm_Q': 'Ernesto Show', 'UC6sLZEmljKETj2E45WCCPKA': 'Waldemar', 'UC5127mnNnKh3tJ_8hNaUaAA': 'Zlappy', 'UCQviKmxQcQexeHHkqH7kBOA': 'DEVDSTVX — Каратель Госки', 'UCYIopnTTpzWoFOFf9vX45Zw': 'Грозная Гантеля — YouTube', 'UChJEc_0Kpbu8Fhqo0zT-E1g': 'Стью — YouTube', 'UCsfJWA_lsGfFUklldG9-m0Q': 'Sergey Lance — YouTube', 'UCPaY06ykUqN5aQ3Z2vj9UVg': 'Vanilka — YouTube', 'UCiHPH2wnHA21DhYT7MBHJXA': 'Маструм — YouTube', 'UCkFDQjKYMsb7mQvpspTV6_A': 'Ринжи — YouTube', 'UCI5WIvTzOMlMpDN3VgUjt7w': 'Black Jesus — YouTube', 'UC91Qqy0dNsW5Fcj0eNgZWdg': 'Денказор — YouTube', 'UCCH5tjTkezWxLdSPQbIVPtg': 'Айдана — YouTube'}
EXT_YT_BASE="https://youtube.googleapis.com/youtube/v3/"
EXT_YT_TTL=28*86400
EXTERNAL_SPECS={
 **{"youtube."+k:("youtube","YouTube · "+v,"https://www.youtube.com/channel/"+k,3600) for k,v in EXT_YT_CHANNELS.items()},
 **{f'forum.{k}':('forum_thread','Drake · '+v,EXT_FORUM_BASE+f'forum/category/{k}/threads/details?page=1',28800) for k,v in EXT_FORUM_NODES.items()},
 'forum.3767':('forum_thread','Drake · Форумные аукционы',EXT_FORUM_BASE+'forum/category/3767/threads/details?page=1',28800),
 'arzhub.changes':('arzhub_changes','ArzHub · Изменения предметов','https://arzhub.top/items/changes',21600),
 'forum.results':('forum_result','Drake · Итоги аукционов',EXT_FORUM_RESULTS,28800),
 'official.patchnotes':('official_help','Официальные патчноуты','https://chatwoot.arizona-rp.com/hc/arizona-rp/ru/categories/patchnotes',1800),
 'official.updates':('official_help','Новости обновлений Arizona','https://chatwoot.arizona-rp.com/hc/arizona-rp/ru/categories/updates',1800),
 'rutube.51080761':('rutube','Ernesto Show · RUTUBE','https://rutube.ru/api/video/person/51080761/?format=json&page=1',3600),
 'rutube.21714835':('rutube','Маквин · RUTUBE','https://rutube.ru/api/video/person/21714835/?format=json&page=1',3600),
}
EXT_ROBOTS='https://chatwoot.arizona-rp.com/robots.txt'
EXT_ROBOTS_BY_HOST={'chatwoot.arizona-rp.com':EXT_ROBOTS,'rutube.ru':'https://rutube.ru/robots.txt','arzhub.top':'https://arzhub.top/robots.txt'}
EXT_UA='ARZPulse/0.1 (public link metadata)'
EXT_LIMIT=1024*1024
def external_init():
 with db() as c:
  c.execute("CREATE TABLE IF NOT EXISTS external_sources(id TEXT PRIMARY KEY,provider TEXT,label TEXT,url TEXT,interval INTEGER,enabled INTEGER DEFAULT 1,status TEXT DEFAULT 'pending',last_attempt INTEGER DEFAULT 0,last_success INTEGER DEFAULT 0,next_due INTEGER DEFAULT 0,etag TEXT DEFAULT '',modified TEXT DEFAULT '',baseline INTEGER DEFAULT 0,failures INTEGER DEFAULT 0)")
  c.execute("CREATE TABLE IF NOT EXISTS external_entries(provider TEXT,remote_id TEXT,title TEXT,url TEXT,first_seen INTEGER,last_seen INTEGER,revision INTEGER DEFAULT 1,baseline INTEGER DEFAULT 1,PRIMARY KEY(provider,remote_id))")
  for col in ('published_label','flags'):
   if col not in {r[1] for r in c.execute('PRAGMA table_info(external_entries)')}:c.execute(f"ALTER TABLE external_entries ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
  c.execute("CREATE TABLE IF NOT EXISTS external_refs(source_id TEXT,provider TEXT,remote_id TEXT,last_seen INTEGER,PRIMARY KEY(source_id,provider,remote_id))")
  c.executemany("INSERT OR IGNORE INTO external_sources(id,provider,label,url,interval,enabled,status) VALUES(?,?,?,?,?,?,?)",[(k,*v,int(not k.startswith(('forum.','youtube.'))),'Нужен ключ / включение' if k.startswith(('forum.','youtube.')) else 'pending') for k,v in EXTERNAL_SPECS.items()])
  c.execute("CREATE TABLE IF NOT EXISTS forum_calls(seq INTEGER PRIMARY KEY,ts INTEGER NOT NULL)")
  c.execute('CREATE INDEX IF NOT EXISTS forum_calls_ts ON forum_calls(ts)')
  c.execute("CREATE TABLE IF NOT EXISTS forum_budget(id INTEGER PRIMARY KEY CHECK(id=1),checked INTEGER DEFAULT 0,remaining INTEGER DEFAULT 0,cooldown INTEGER DEFAULT 0)")
  c.execute('INSERT OR IGNORE INTO forum_budget(id) VALUES(1)')
  c.execute('CREATE TABLE IF NOT EXISTS youtube_calls(seq INTEGER PRIMARY KEY,ts INTEGER NOT NULL)')
  c.execute('CREATE INDEX IF NOT EXISTS youtube_calls_ts ON youtube_calls(ts)')
  c.execute('CREATE TABLE IF NOT EXISTS youtube_budget(id INTEGER PRIMARY KEY CHECK(id=1),cooldown INTEGER DEFAULT 0)')
  c.execute('INSERT OR IGNORE INTO youtube_budget(id) VALUES(1)')
external_init()
VIDEO_STATES={'new','review','await_media','reviewed','discarded'}
VIDEO_PROVIDERS={'rutube','youtube'}
def video_init():
 with db() as c:
  c.execute("""CREATE TABLE IF NOT EXISTS video_review(
   provider TEXT NOT NULL,remote_id TEXT NOT NULL,revision INTEGER NOT NULL,
   state TEXT NOT NULL DEFAULT 'new',note TEXT NOT NULL DEFAULT '',
   manifest TEXT NOT NULL DEFAULT '',updated INTEGER NOT NULL DEFAULT 0,
   PRIMARY KEY(provider,remote_id))""")
video_init()
def external_yt_db():
 c=sqlite3.connect(DATA/'youtube-cache.db',timeout=30)
 c.execute('PRAGMA journal_mode=WAL');c.execute('PRAGMA secure_delete=ON')
 return c
def external_yt_init():
 with external_yt_db() as c:
  c.execute("CREATE TABLE IF NOT EXISTS external_entries(provider TEXT,remote_id TEXT,title TEXT,url TEXT,first_seen INTEGER,last_seen INTEGER,revision INTEGER DEFAULT 1,baseline INTEGER DEFAULT 1,published_label TEXT NOT NULL DEFAULT '',flags TEXT NOT NULL DEFAULT '',PRIMARY KEY(provider,remote_id))")
  c.execute("CREATE TABLE IF NOT EXISTS external_refs(source_id TEXT,provider TEXT,remote_id TEXT,last_seen INTEGER,PRIMARY KEY(source_id,provider,remote_id))")
  c.execute("CREATE TABLE IF NOT EXISTS video_review(provider TEXT NOT NULL,remote_id TEXT NOT NULL,revision INTEGER NOT NULL,state TEXT NOT NULL DEFAULT 'new',note TEXT NOT NULL DEFAULT '',manifest TEXT NOT NULL DEFAULT '',updated INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(provider,remote_id))")
external_yt_init()
def external_yt_purge(now):
 with external_yt_db() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('DELETE FROM external_entries WHERE last_seen<?',(now-EXT_YT_TTL,))
  for table in ('external_refs','video_review'):
   c.execute('DELETE FROM '+table+' WHERE NOT EXISTS(SELECT 1 FROM external_entries e WHERE e.provider='+table+'.provider AND e.remote_id='+table+'.remote_id)')
  c.commit()
  c.execute('PRAGMA wal_checkpoint(TRUNCATE)')
external_yt_purge(int(time.time()))
def external_yt_attach(c):
 # Only needed for combined read views, never put API data into pulse.db.
 c.execute('ATTACH DATABASE ? AS yt',(str(DATA/'youtube-cache.db'),))
def external_yt_counts():
 with external_yt_db() as c:
  return dict(c.execute('SELECT r.source_id,count(*) FROM external_refs r JOIN external_entries e ON e.provider=r.provider AND e.remote_id=r.remote_id WHERE e.last_seen>=? GROUP BY r.source_id',(int(time.time())-EXT_YT_TTL,)))
def video_manifest(raw):
 if not isinstance(raw,str) or len(raw)>60000:raise ValueError('invalid manifest')
 v=json.loads(raw)
 if not isinstance(v,dict) or v.get('rights') not in ('owner','permission') or v.get('version')!='0.1':raise ValueError('manifest rights/version')
 if not isinstance(v.get('input_sha256'),str) or not re.fullmatch('[a-f0-9]{64}',v['input_sha256']):raise ValueError('manifest hash')
 duration=float(v['duration'])
 if not math.isfinite(duration) or not 0<duration<=14400:raise ValueError('manifest duration')
 entries=v.get('candidates')
 if not isinstance(entries,list) or len(entries)>100:raise ValueError('manifest candidates')
 ids=set();out=[]
 for r in entries:
  if not isinstance(r,dict) or type(r.get('id')) is not int or r['id']<=0 or r['id'] in ids:raise ValueError('candidate id')
  ids.add(r['id']);start,end=float(r['start']),float(r['end'])
  if not 0<=start<end<=duration+.001 or end-start>90:raise ValueError('candidate time')
  tags=r.get('topics')
  if not isinstance(tags,list) or not 1<=len(tags)<=8 or any(not isinstance(x,str) or not 0<len(x)<=100 for x in tags):raise ValueError('candidate topics')
  if type(r.get('low_confidence')) is not bool:raise ValueError('candidate confidence')
  # Minimal manifest only: no transcript/context, paths, media or secrets.
  out.append(dict(id=r['id'],start=start,end=end,topics=tags,low_confidence=r['low_confidence']))
 return json.dumps(dict(version='0.1',rights=v['rights'],input_sha256=v['input_sha256'],duration=duration,candidates=out),ensure_ascii=False)
def video_change(provider,remote,rev,state,note='',manifest=None,clear=False):
 if provider not in VIDEO_PROVIDERS or state not in VIDEO_STATES or not isinstance(note,str) or len(note)>500:raise ValueError('invalid review')
 if manifest is not None:manifest=video_manifest(manifest)
 with (external_yt_db() if provider=='youtube' else db()) as c:
  c.execute('BEGIN IMMEDIATE')
  row=c.execute("SELECT revision FROM external_entries WHERE provider=? AND remote_id=? AND (provider<>'youtube' OR last_seen>=?)",(provider,remote,int(time.time())-EXT_YT_TTL)).fetchone()
  if not row or row[0]!=rev:raise ValueError('stale or unknown video')
  old=c.execute('SELECT revision,manifest FROM video_review WHERE provider=? AND remote_id=?',(provider,remote)).fetchone()
  retained=old[1] if old and old[0]==rev and not clear else ''
  c.execute("""INSERT INTO video_review VALUES(?,?,?,?,?,?,?) ON CONFLICT(provider,remote_id) DO UPDATE SET
   revision=excluded.revision,state=excluded.state,note=excluded.note,manifest=excluded.manifest,updated=excluded.updated""",
   (provider,remote,rev,state,note,manifest if manifest is not None else retained,int(time.time())))
def video_rows(query):
 state=query.get('state',['all'])[0]
 text=query.get('q',[''])[0][:200].casefold()
 raw_page=query.get('p',['1'])[0]
 page=max(1,min(1000,int(raw_page) if re.fullmatch('[0-9]{1,6}',raw_page) else 1))
 like='%'+text.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
 where="e.provider IN ('rutube','youtube') AND (e.provider<>'youtube' OR e.last_seen>=?) AND (casefold(e.title) LIKE ? ESCAPE '\\' OR casefold(e.remote_id) LIKE ? ESCAPE '\\')"
 args=[int(time.time())-EXT_YT_TTL,like,like]
 if state in VIDEO_STATES:
  where+=" AND CASE WHEN r.revision=e.revision THEN r.state ELSE 'new' END=?";args.append(state)
 with db() as c:
  external_yt_attach(c)
  c.create_function('casefold',1,lambda text:(text or '').casefold(),deterministic=True)
  n=c.execute("SELECT count(*) FROM (SELECT * FROM main.external_entries UNION ALL SELECT * FROM yt.external_entries) e LEFT JOIN (SELECT * FROM main.video_review UNION ALL SELECT * FROM yt.video_review) r ON r.provider=e.provider AND r.remote_id=e.remote_id WHERE "+where,args).fetchone()[0]
  rows=c.execute("""SELECT e.provider,e.remote_id,e.title,e.url,e.revision,e.baseline,e.published_label,e.flags,
   CASE WHEN r.revision=e.revision THEN r.state ELSE 'new' END,
   coalesce(r.note,''),CASE WHEN r.revision=e.revision THEN coalesce(r.manifest,'') ELSE '' END,
   CASE WHEN r.revision IS NOT NULL AND r.revision<>e.revision THEN 1 ELSE 0 END
   FROM (SELECT * FROM main.external_entries UNION ALL SELECT * FROM yt.external_entries) e LEFT JOIN (SELECT * FROM main.video_review UNION ALL SELECT * FROM yt.video_review) r ON r.provider=e.provider AND r.remote_id=e.remote_id WHERE """+where+
   " ORDER BY e.baseline,e.first_seen DESC,e.remote_id LIMIT 30 OFFSET ?",args+[(page-1)*30]).fetchall()
 return rows,n,page
def external_parse_help(raw):
 class Parser(html.parser.HTMLParser):
  def __init__(self):super().__init__(convert_charrefs=True);self.candidate=None;self.heading=False;self.parts=[];self.items={}
  def handle_starttag(self,tag,attrs):
   if tag=='a':
    attrs=dict(attrs);url=urllib.parse.urljoin(EXT_ROBOTS,attrs.get('href',''));u=urllib.parse.urlsplit(url)
    m=re.fullmatch(r'/hc/arizona-rp/articles/([0-9]{6,20})-[A-Za-z0-9_-]+',u.path)
    self.candidate=(m[1],urllib.parse.urlunsplit(('https',u.netloc,u.path,'',''))) if m and u.scheme=='https' and u.netloc=='chatwoot.arizona-rp.com' else None
    self.heading=False;self.parts=[]
   elif self.candidate and tag in ('h2','h3','h4'):self.heading=True
  def handle_data(self,data):
   if self.heading and len(self.parts)<64:self.parts.append(data[:500])
  def handle_endtag(self,tag):
   if tag in ('h2','h3','h4') and self.candidate:self.heading=False
   if tag=='a' and self.candidate:
    title=' '.join(' '.join(self.parts).split())[:250]
    if title:self.items.setdefault(self.candidate[0],(title,self.candidate[1]))
    self.candidate=None;self.heading=False;self.parts=[]
 p=Parser();p.feed(raw.decode('utf-8','strict'));p.close()
 if not p.items or len(p.items)>500:raise ValueError('unexpected_listing')
 return [(key,title,url) for key,(title,url) in p.items.items()]
def external_parse_rutube(raw,cid):
 data=json.loads(raw)
 if not isinstance(data,dict) or not isinstance(data.get('results'),list) or len(data['results'])>50:raise ValueError('unexpected_rutube_listing')
 items={}
 for x in data['results']:
  if not isinstance(x,dict) or str((x.get('author') or {}).get('id'))!=cid:raise ValueError('unexpected_rutube_author')
  if any(x.get(k) for k in ('is_hidden','is_deleted','is_paid','is_club','is_adult','is_audio')):continue
  ident=x.get('id');title=x.get('title')
  if not isinstance(ident,str) or not re.fullmatch(r'[0-9a-f]{32}',ident) or not isinstance(title,str):raise ValueError('invalid_rutube_item')
  title=' '.join(title.split())[:250]
  if not title:continue
  az=bool(re.search(r'arizona|аризон',title,re.I))
  if not az and re.search(r'родин|rodina',title,re.I):continue
  flags='Аризона' if az else 'Нужна проверка игры'
  pub=x.get('publication_ts','')
  if not isinstance(pub,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})?',pub):pub=''
  items.setdefault(ident,(ident,title,'https://rutube.ru/video/'+ident+'/',pub,flags))
 return list(items.values())
def external_parse_arzhub(raw):
 class Parser(html.parser.HTMLParser):
  def __init__(self):super().__init__(convert_charrefs=True);self.candidate=None;self.summary=False;self.parts=[];self.items={}
  def handle_starttag(self,tag,attrs):
   attrs=dict(attrs)
   if tag=='a':
    u=urllib.parse.urlsplit(urllib.parse.urljoin('https://arzhub.top/items/changes',attrs.get('href','')))
    m=re.fullmatch(r'/items/changes/(\d{4}-\d{2}-\d{2})',u.path)
    if m and u.scheme=='https' and u.netloc=='arzhub.top' and not u.query and not u.fragment:
     try:datetime.date.fromisoformat(m[1])
     except ValueError:return
     self.candidate=m[1];self.parts=[];self.summary=False
   elif tag=='span' and self.candidate and {'text-sm','text-neutral-400'}<=set(attrs.get('class','').split()):
    self.summary=True;self.parts=[]
  def handle_data(self,data):
   if self.summary and len(self.parts)<20:self.parts.append(data[:500])
  def handle_endtag(self,tag):
   if tag=='span' and self.summary:
    raw=' '.join(' '.join(self.parts).split())
    patterns=[('Новые',r'(\d+) нов(?:ых|ый|ые|ого) предмет'),('Переименованы',r'(\d+) переименован'),
      ('Выведены',r'(\d+) вывед(?:ен|ены|ено) из игры'),('Статы/свойства',r'(\d+) прав(?:ка|ки|ок) статов и свойств'),
      ('Описания',r'(\d+) прав(?:ка|ки|ок) описани')]
    values=[]
    for label,pat in patterns:
     m=re.search(pat,raw,re.I)
     if m and int(m[1])<=100000:values.append(f'{label}: {int(m[1])}')
    if values:
     date=self.candidate
     self.items[date]=(date,'Предметы · '+date+' · '+'; '.join(values),'https://arzhub.top/items/changes/'+date,date,
      'ArzHub — неофициальная сверка; дата обнаружения/выгрузки, не подтверждённая дата релиза')
    self.candidate=None;self.summary=False;self.parts=[]
   elif tag=='div' and self.candidate and not self.summary:self.candidate=None
 p=Parser();p.feed(raw.decode('utf-8','strict'));p.close()
 if not 1<=len(p.items)<=100:raise ValueError('unexpected_arzhub_listing')
 return list(p.items.values())
class ExternalNoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None
def external_get(url,etag='',modified=''):
 if url not in set(EXT_ROBOTS_BY_HOST.values()) and url not in {v[2] for v in EXTERNAL_SPECS.values()}:raise ValueError('unapproved_endpoint')
 headers={'User-Agent':EXT_UA,'Accept':'text/html,text/plain,application/json'}
 if etag and '\n' not in etag and '\r' not in etag:headers['If-None-Match']=etag
 if modified and '\n' not in modified and '\r' not in modified:headers['If-Modified-Since']=modified
 opener=urllib.request.build_opener(ExternalNoRedirect())
 try:
  with opener.open(urllib.request.Request(url,headers=headers),timeout=15) as response:
   raw=response.read(EXT_LIMIT+1)
   if len(raw)>EXT_LIMIT:raise ValueError('response_too_large')
   return response.status,response.headers,raw
 except urllib.error.HTTPError as e:return e.code,e.headers,b''
_ext_robots_cache={}
def external_allowed(url,now):
 host=urllib.parse.urlsplit(url).netloc
 if host not in EXT_ROBOTS_BY_HOST:return False
 deadline,parser=_ext_robots_cache.get(host,(0,None))
 if deadline<=now:
  status,_,raw=external_get(EXT_ROBOTS_BY_HOST[host])
  if status not in (200,404):return None
  parser=urllib.robotparser.RobotFileParser()
  if status==200:parser.parse(raw.decode('utf-8','replace').splitlines())
  else:parser.allow_all=True
  _ext_robots_cache[host]=(now+86400,parser)
 return parser.can_fetch('ARZPulse',url)
def external_forum_key():
 path=DATA/'forum-api.key'
 try:
  st=path.lstat()
  if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)&0o077 or st.st_size>256:return ''
  key=path.read_text().strip()
  return key if re.fullmatch('[A-Za-z0-9_-]{20,128}',key) else ''
 except (OSError,ValueError):return ''
def external_forum_request(url,key):
 if url!=EXT_FORUM_BASE+'user/limits' and url not in {v[2] for k,v in EXTERNAL_SPECS.items() if k.startswith('forum.')}:raise ValueError('forum_endpoint')
 if not re.fullmatch('[A-Za-z0-9_-]{20,128}',key):raise ValueError('forum_key')
 opener=urllib.request.build_opener(ExternalNoRedirect())
 try:
  with opener.open(urllib.request.Request(url,headers={'Authorization':'Bearer '+key,'Accept':'application/json','User-Agent':EXT_UA}),timeout=25) as resp:
   raw=resp.read(EXT_LIMIT+1)
   if len(raw)>EXT_LIMIT:raise ValueError('forum_response_too_large')
   return resp.status,resp.headers,raw
 except urllib.error.HTTPError as e:return e.code,e.headers,b''
def external_forum_data(raw):
 v=json.loads(raw)
 if not isinstance(v,dict) or v.get('status')!='success' or not isinstance(v.get('data'),list) or len(v['data'])>50:raise ValueError('forum_schema')
 return v['data']
def external_forum_list(raw,auction=False):
 items={}
 for row in external_forum_data(raw):
  if not isinstance(row,dict):raise ValueError('forum_row')
  ident=row.get('thread_id');title=row.get('thread_title');prefix=row.get('prefix') or ''
  if type(ident) is not int or ident<=0 or not isinstance(title,str) or not isinstance(prefix,str) or type(row.get('is_closed')) is not bool:raise ValueError('forum_metadata')
  title=' '.join(title.split())[:250];prefix=' '.join(prefix.split())[:80]
  if not title or prefix.lower() in ('правила','важно') and re.search(r'правил|информаци|оформлен',title,re.I):continue
  if auction and not re.search(r'аукцион',title,re.I):continue
  date=row.get('last_message_date')
  if type(date) is not int or not 0<=date<=4102444800:raise ValueError('forum_date')
  stamp=datetime.datetime.fromtimestamp(date,datetime.timezone.utc).isoformat() if date else ''
  flags=('Аукционная тема' if auction else 'Жалоба: заявление, не доказанный факт')+' · '+('Закрыта' if row['is_closed'] else 'Открыта')+(' · '+prefix if prefix else '')
  items[str(ident)]=(str(ident),title,'https://forum.arizona-rp.com/threads/'+str(ident)+'/',stamp,flags)
 return list(items.values())
def external_forum_results(raw):
 items={}
 for row in external_forum_data(raw):
  if not isinstance(row,dict):raise ValueError('forum_row')
  ident=row.get('thread_id');title=row.get('title');link=row.get('url');snippet=row.get('snippet')
  if type(ident) is not int or ident<=0 or not all(isinstance(s,str) for s in (title,link,snippet)):raise ValueError('forum_result_schema')
  u=urllib.parse.urlsplit(link)
  m=re.fullmatch(r'/threads/([0-9]+)/post-([0-9]+)/?',u.path)
  if u.scheme!='https' or u.netloc!='forum.arizona-rp.com' or not m or int(m[1])!=ident or u.query or u.fragment:continue
  if not re.search(r'аукцион',title,re.I):continue
  # The search snippet may be incomplete or a quoted message, not an official verdict.
  snippet=html.unescape(re.sub(r'<[^>]{0,100}>',' ',snippet))[:4000]
  if not re.search(r'аукцион\s+заверш[её]н',snippet,re.I):continue
  winner=re.search(r'победитель\s*[:—-]\s*([A-Za-z0-9_]{3,48})',snippet,re.I)
  price=re.search(r'ставка\s*[:—-]\s*([0-9][0-9. ]{0,26})(\$|AZ\s*(?:Coins?)?|VC\$)?',snippet,re.I)
  flags='Непроверенный поисковый фрагмент · Аукцион завершён'
  if winner:flags+=' · В тексте победитель: '+winner[1]
  if price:
   value=re.sub(r'[^0-9]','',price[1])
   if value:flags+=' · Сумма: '+value+(' '+price[2].strip() if price[2] else ' (валюта не указана)')
  date=row.get('create_date')
  if type(date) is not int or not 0<=date<=4102444800:raise ValueError('forum_date')
  stamp=datetime.datetime.fromtimestamp(date,datetime.timezone.utc).isoformat() if date else ''
  items[m[2]]=(m[2],' '.join(title.split())[:250],f'https://forum.arizona-rp.com/threads/{ident}/post-{m[2]}',stamp,flags)
 return list(items.values())
def external_forum_reserve(now):
 # Every attempt, including quota checks, counts towards our conservative rolling budget.
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('DELETE FROM forum_calls WHERE ts<=?',(now-86400,))
  count,oldest,last=c.execute('SELECT count(*),min(ts),max(ts) FROM forum_calls').fetchone()
  checked,remaining,cooldown=c.execute('SELECT checked,remaining,cooldown FROM forum_budget WHERE id=1').fetchone()
  deadline=max(cooldown,(last or 0)+15,(oldest or 0)+86400 if count>=40 else 0)
  if deadline>now:return 'wait',deadline
  if checked and now-checked<28800 and remaining<=0:return 'wait',checked+28800
  probe=not checked or now-checked>=28800
  c.execute('INSERT INTO forum_calls(ts) VALUES(?)',(now,))
  if not probe:c.execute('UPDATE forum_budget SET remaining=max(0,remaining-1) WHERE id=1')
  return 'quota' if probe else 'fetch',0
def external_forum_defer(sid,now,due,status):
 with db() as c:c.execute('UPDATE external_sources SET status=?,next_due=? WHERE id=? AND enabled=1',(status,max(now+15,due),sid))
def external_forum_tick(sid,url,now):
 key=external_forum_key()
 if not key:external_fail(sid,'Нужен защищённый ключ',now,disable=True);return True
 mode,due=external_forum_reserve(now)
 if mode=='wait':external_forum_defer(sid,now,due,'Пауза бюджета');return True
 try:
  status,headers,raw=external_forum_request(EXT_FORUM_BASE+'user/limits' if mode=='quota' else url,key)
  now=int(time.time())
  if status in (401,403):
   with db() as c:c.execute("UPDATE external_sources SET enabled=0,status=? WHERE id LIKE 'forum.%'",(f'HTTP {status} — проверьте доступ',))
  elif status==429:
   try:delay=max(60,min(86400,int(headers.get('Retry-After','60'))))
   except ValueError:delay=3600
   with db() as c:c.execute('UPDATE forum_budget SET cooldown=? WHERE id=1',(now+delay,))
   external_forum_defer(sid,now,now+delay,'429 · пауза')
  elif status!=200:
   external_forum_defer(sid,now,now+3600,f'HTTP {status}')
   if mode=='quota':
    with db() as c:c.execute('UPDATE forum_budget SET cooldown=? WHERE id=1',(now+3600,))
  elif mode=='quota':
   q=json.loads(raw)
   if q.get('status')!='success':raise ValueError('forum_quota_status')
   remaining=q['data']['remaining'];day=remaining['day'];minute=remaining['minute']
   if type(day) is not int or type(minute) is not int or day<0 or minute<0:raise ValueError('forum_quota_schema')
   if minute==0:
    with db() as c:c.execute('UPDATE forum_budget SET checked=0,cooldown=? WHERE id=1',(now+60,))
    external_forum_defer(sid,now,now+60,'Минутная квота')
   else:
    with db() as c:c.execute('UPDATE forum_budget SET checked=?,remaining=?,cooldown=0 WHERE id=1',(now,min(day,40)))
    external_forum_defer(sid,now,now+15 if day else now+28800,'Квота проверена')
  else:
   entries=external_forum_results(raw) if sid=='forum.results' else external_forum_list(raw,sid=='forum.3767')
   external_save(sid,entries,{},now)
 except Exception:
  # No error body or Authorization token in logs.
  with db() as c:c.execute('UPDATE forum_budget SET cooldown=? WHERE id=1',(now+3600,))
  external_forum_defer(sid,now,now+3600,'Ошибка API / схема — пауза')
 return True
def external_yt_key():
 path=DATA/'youtube-api.key'
 try:
  st=path.lstat()
  if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)&0o077 or st.st_size>256:return ''
  key=path.read_text().strip()
  return key if re.fullmatch('[A-Za-z0-9_-]{20,128}',key) else ''
 except (OSError,ValueError):return ''
def external_yt_request(method,params,key):
 if method not in ('channels','playlistItems','videos') or not re.fullmatch('[A-Za-z0-9_-]{20,128}',key):raise ValueError('yt_request')
 url=EXT_YT_BASE+method+'?'+urllib.parse.urlencode(params)
 opener=urllib.request.build_opener(ExternalNoRedirect())
 try:
  with opener.open(urllib.request.Request(url,headers={'x-goog-api-key':key,'Accept':'application/json','User-Agent':EXT_UA}),timeout=15) as resp:
   raw=resp.read(EXT_LIMIT+1)
   if len(raw)>EXT_LIMIT:raise ValueError('yt_response_size')
   data=json.loads(raw)
 except urllib.error.HTTPError as e:raise RuntimeError('HTTP '+str(e.code)) from None
 if not isinstance(data,dict) or not isinstance(data.get('items'),list) or len(data['items'])>50:raise ValueError('yt_response_schema')
 return data['items']
def external_yt_collect(channel,key,get=None):
 if channel not in EXT_YT_CHANNELS:raise ValueError('yt_channel')
 get=get or external_yt_request
 rows=get('channels',{'part':'contentDetails','id':channel,'fields':'items(id,contentDetails/relatedPlaylists/uploads)'},key)
 if len(rows)!=1 or rows[0].get('id')!=channel:raise ValueError('yt_channel_not_found')
 pl=rows[0].get('contentDetails',{}).get('relatedPlaylists',{}).get('uploads','')
 if not isinstance(pl,str) or not re.fullmatch('[A-Za-z0-9_-]{12,80}',pl):raise ValueError('yt_playlist')
 rows=get('playlistItems',{'part':'contentDetails','playlistId':pl,'maxResults':50,'fields':'items(contentDetails/videoId)'},key)
 ids=[]
 for row in rows:
  ident=row.get('contentDetails',{}).get('videoId','')
  if not isinstance(ident,str) or not re.fullmatch('[A-Za-z0-9_-]{11}',ident):raise ValueError('yt_video_id')
  if ident not in ids:ids.append(ident)
 if not ids:return [],ids
 rows=get('videos',{'part':'snippet,status','id':','.join(ids),'fields':'items(id,snippet(channelId,title,publishedAt,liveBroadcastContent),status/privacyStatus)'},key)
 items={}
 for row in rows:
  ident=row.get('id');sn=row.get('snippet',{})
  if ident not in ids or sn.get('channelId')!=channel:raise ValueError('yt_owner_or_id')
  if row.get('status',{}).get('privacyStatus')!='public':continue
  title=sn.get('title');pub=sn.get('publishedAt')
  if not isinstance(title,str) or not title.strip() or not isinstance(pub,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?(?:Z|[+-]\d{2}:\d{2})',pub):raise ValueError('yt_metadata')
  az=bool(re.search(r'arizona|аризон',title,re.I))
  if not az and re.search(r'родин|rodina|grand mobile|гранд мобайл|black russia',title,re.I):continue
  flags='Аризона' if az else 'Проверить игру'
  if sn.get('liveBroadcastContent') in ('upcoming','live'):flags+=' · трансляция/премьера'
  items[ident]=(ident,' '.join(title.split())[:250],'https://www.youtube.com/watch?v='+ident,pub,flags)
 return list(items.values()),ids
def external_yt_reserve(now):
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('DELETE FROM youtube_calls WHERE ts<=?',(now-86400,))
  n,old=c.execute('SELECT count(*),min(ts) FROM youtube_calls').fetchone()
  cooldown=c.execute('SELECT cooldown FROM youtube_budget WHERE id=1').fetchone()[0]
  due=max(cooldown,(old or 0)+86400 if n+3>2500 else 0)
  if due>now:return due
  c.executemany('INSERT INTO youtube_calls(ts) VALUES(?)',[(now,)]*3)
  return 0
def external_yt_save(sid,entries,ids,now):
 with db() as main:
  main.execute('BEGIN IMMEDIATE')
  row=main.execute('SELECT enabled,baseline,interval,last_success FROM external_sources WHERE id=?',(sid,)).fetchone()
  if not row or not row[0]:return False
  baseline=bool(row[1] and row[3]>=now-EXT_YT_TTL)
  with external_yt_db() as c:
   c.execute('BEGIN IMMEDIATE')
   visible={e[0] for e in entries}
   for ident in set(ids)-visible:
    c.execute("DELETE FROM external_entries WHERE provider='youtube' AND remote_id=?",(ident,))
    c.execute("DELETE FROM external_refs WHERE provider='youtube' AND remote_id=?",(ident,))
    c.execute("DELETE FROM video_review WHERE provider='youtube' AND remote_id=?",(ident,))
   for ident,title,url,pub,flags in entries:
    c.execute("""INSERT INTO external_entries(provider,remote_id,title,url,first_seen,last_seen,baseline,published_label,flags) VALUES('youtube',?,?,?,?,?,?,?,?)
     ON CONFLICT(provider,remote_id) DO UPDATE SET revision=revision+CASE WHEN title<>excluded.title OR published_label<>excluded.published_label OR flags<>excluded.flags THEN 1 ELSE 0 END,
      title=excluded.title,last_seen=excluded.last_seen,published_label=excluded.published_label,flags=excluded.flags""",(ident,title,url,now,now,0 if baseline else 1,pub,flags))
    c.execute("INSERT INTO external_refs VALUES(?,'youtube',?,?) ON CONFLICT(source_id,provider,remote_id) DO UPDATE SET last_seen=excluded.last_seen",(sid,ident,now))
  main.execute("UPDATE external_sources SET baseline=1,status='OK',last_attempt=?,last_success=?,next_due=?,failures=0 WHERE id=?",(now,now,now+row[2],sid))
 return True
def external_yt_tick(sid,now):
 key=external_yt_key()
 if not key:external_fail(sid,'Нужен защищённый ключ',now,disable=True);return True
 due=external_yt_reserve(now)
 if due:
  external_forum_defer(sid,now,due,'Пауза бюджета');return True
 try:
  entries,ids=external_yt_collect(sid.split('.',1)[1],key)
  external_yt_save(sid,entries,ids,int(time.time()))
 except RuntimeError as e:
  if str(e) in ('HTTP 401','HTTP 403','HTTP 429'):
   with db() as c:c.execute('UPDATE youtube_budget SET cooldown=? WHERE id=1',(now+21600,))
   external_forum_defer(sid,now,now+21600,'API отказ / квота — пауза')
  else:external_fail(sid,'YouTube API error',now,retry=3600)
 except Exception:external_fail(sid,'YouTube API/schema error',now,retry=3600)
 return True
def external_provider_order(provider):
 if provider=='forum':return ['forum.3767','forum.results','forum.3630']+['forum.'+str(k) for k in EXT_FORUM_NODES if k!=3630]
 if provider=='youtube':return ['youtube.'+k for k in EXT_YT_CHANNELS]
 raise ValueError('unknown provider')
def external_provider_enable(c,provider,enabled,now):
 ids=external_provider_order(provider)
 for i,sid in enumerate(ids):
  c.execute("UPDATE external_sources SET enabled=?,status=?,next_due=? WHERE id=?",(int(enabled),'pending' if enabled else 'paused',now+i*15 if enabled else 0,sid))
def external_yt_enable(enabled):
 if enabled and not external_yt_key():raise ValueError('youtube key required')
 with db() as c:
  c.execute('BEGIN IMMEDIATE');external_provider_enable(c,'youtube',enabled,int(time.time()))
def external_auto_activate(now=None):
 # Installing a key is the owner's explicit opt-in for untouched, initial rows only.
 # Never re-enable a paused, previously attempted, or denied provider after restart.
 now=int(time.time()) if now is None else now
 activated=[]
 for provider,keyfn in (('forum',external_forum_key),('youtube',external_yt_key)):
  if not keyfn():continue
  ids=external_provider_order(provider)
  with db() as c:
   c.execute('BEGIN IMMEDIATE')
   n,initial=c.execute("""SELECT count(*),coalesce(sum(CASE WHEN enabled=0 AND status='Нужен ключ / включение'
    AND last_attempt=0 AND last_success=0 THEN 1 ELSE 0 END),0) FROM external_sources WHERE id LIKE ?""",(provider+'.%',)).fetchone()
   if n==initial==len(ids):
    external_provider_enable(c,provider,True,now);activated.append(provider)
 return activated
def external_fail(sid,status,now,retry=0,disable=False):
 with db() as c:
  row=c.execute('SELECT failures,enabled FROM external_sources WHERE id=?',(sid,)).fetchone()
  if not row or not row[1]:return
  failures=row[0]+1;delay=max(retry,min(21600,60*2**min(failures,8)))
  c.execute('UPDATE external_sources SET status=?,last_attempt=?,next_due=?,failures=?,enabled=? WHERE id=?',(status,now,now+delay,failures,0 if disable else 1,sid))
def external_save(sid,entries,headers,now):
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  row=c.execute('SELECT provider,baseline,enabled,interval FROM external_sources WHERE id=?',(sid,)).fetchone()
  if not row or not row[2]:return False
  provider,baseline,_,interval=row
  for entry in entries:
   remote,title,url=entry[:3];pub,flags=entry[3:5] if len(entry)==5 else ('','')
   c.execute("""INSERT INTO external_entries(provider,remote_id,title,url,first_seen,last_seen,baseline,published_label,flags) VALUES(?,?,?,?,?,?,?,?,?)
    ON CONFLICT(provider,remote_id) DO UPDATE SET revision=revision+CASE WHEN title<>excluded.title OR url<>excluded.url OR published_label<>excluded.published_label OR flags<>excluded.flags THEN 1 ELSE 0 END,
    title=excluded.title,url=excluded.url,last_seen=excluded.last_seen,published_label=excluded.published_label,flags=excluded.flags""",(provider,remote,title,url,now,now,0 if baseline else 1,pub,flags))
   c.execute('INSERT INTO external_refs VALUES(?,?,?,?) ON CONFLICT(source_id,provider,remote_id) DO UPDATE SET last_seen=excluded.last_seen',(sid,provider,remote,now))
  c.execute("UPDATE external_sources SET baseline=1,status='OK',last_attempt=?,last_success=?,next_due=?,etag=?,modified=?,failures=0 WHERE id=?",(now,now,now+interval,headers.get('ETag','')[:1024],headers.get('Last-Modified','')[:256],sid))
 return True
def external_tick():
 now=int(time.time())
 with db() as c:
  row=c.execute('SELECT id,url,etag,modified,baseline,interval FROM external_sources WHERE enabled=1 AND next_due<=? ORDER BY next_due,id LIMIT 1',(now,)).fetchone()
 if not row or not capacity():return False
 sid,url,etag,modified,baseline,interval=row
 if sid not in EXTERNAL_SPECS or url!=EXTERNAL_SPECS[sid][2]:external_fail(sid,'endpoint_not_approved',now,disable=True);return True
 if sid.startswith('forum.'):return external_forum_tick(sid,url,now)
 if sid.startswith('youtube.'):return external_yt_tick(sid,now)
 try:
  permitted=external_allowed(url,now)
  if permitted is False:external_fail(sid,'robots_denied',now,disable=True);return True
  if permitted is None:external_fail(sid,'robots_unavailable',now,retry=3600);return True
  status,headers,raw=external_get(url,etag if baseline else '',modified if baseline else '')
  now=int(time.time())
  if status==304 and baseline:
   with db() as c:c.execute("UPDATE external_sources SET status='304 unchanged',last_attempt=?,last_success=?,next_due=?,failures=0 WHERE id=? AND enabled=1",(now,now,now+interval,sid))
  elif status==200:
   provider=EXTERNAL_SPECS[sid][0]
   entries=external_parse_rutube(raw,sid.split('.')[1]) if provider=='rutube' else external_parse_arzhub(raw) if provider=='arzhub_changes' else external_parse_help(raw)
   external_save(sid,entries,headers,now)
  elif status in (401,403,404,410):external_fail(sid,f'HTTP {status}',now,disable=True)
  else:
   retry=0
   try:retry=max(0,min(86400,int(headers.get('Retry-After','0'))))
   except ValueError:
    try:retry=max(0,min(86400,int(email.utils.parsedate_to_datetime(headers.get('Retry-After','')).timestamp())-now))
    except (ValueError,TypeError,OverflowError):pass
   external_fail(sid,f'HTTP {status}',now,retry)
 except Exception as e:external_fail(sid,type(e).__name__+(':'+str(e)[:80] if isinstance(e,ValueError) else ''),now)
 return True
async def external_worker():
 last_purge=0
 while True:
  try:
   now=int(time.time())
   await asyncio.to_thread(external_auto_activate,now)
   if now-last_purge>=3600:
    await asyncio.to_thread(external_yt_purge,now);last_purge=now
   await asyncio.to_thread(external_tick)
  except Exception as e:print('External:',type(e).__name__,flush=True)
  await asyncio.sleep(30)
def external_forum_enable(enabled):
 if enabled and not external_forum_key():raise ValueError('forum key required')
 with db() as c:
  c.execute('BEGIN IMMEDIATE');external_provider_enable(c,'forum',enabled,int(time.time()))
def external_toggle(sid,enabled):
 if sid not in EXTERNAL_SPECS:raise ValueError('unknown source')
 if enabled and sid.startswith('forum.') and not external_forum_key():raise ValueError('forum key required')
 if enabled and sid.startswith('youtube.') and not external_yt_key():raise ValueError('youtube key required')
 with db() as c:c.execute("UPDATE external_sources SET enabled=?,status=?,next_due=0 WHERE id=?",(int(enabled),'pending' if enabled else 'paused',sid))
def media_kind(m):
 if m.sticker or m.gif:return 'ignored'
 if m.photo:return 'photo'
 if m.document and (m.document.mime_type or '').startswith('image/') and m.document.mime_type!='image/gif':return 'photo'
 if m.video:return 'video'
 return 'other' if m.media else 'none'
def media_identity(m,kind):
 if kind not in ('photo','video','other'):return kind
 obj=m.photo or getattr(m,'document',None)
 ident=getattr(obj,'id',None)
 return kind+':'+str(ident) if isinstance(ident,int) else kind+':unknown'
def invalidate_message(c,peer,mid):
 tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
 for table in ('radar','embeddings'):
  if table in tables:c.execute('DELETE FROM '+table+' WHERE chat=? AND id=?',(peer,mid))
 if 'radar_events' in tables:
  c.execute("""DELETE FROM radar_events WHERE EXISTS(SELECT 1 FROM json_each(radar_events.members)
    WHERE json_extract(value,'$[0]')=? AND json_extract(value,'$[1]')=?)""",(peer,mid))
 c.execute("INSERT INTO counters VALUES('radar_epoch',1) ON CONFLICT(name) DO UPDATE SET value=value+1")
def lifecycle_deleted(peer,ids):
 if peer is None:return 0
 count=0
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM sources WHERE peer=?',(peer,)).fetchone():return 0
  for mid in list(dict.fromkeys(i for i in ids if type(i) is int and i>0))[:1000]:
   old=c.execute('SELECT deleted FROM message_lifecycle WHERE chat=? AND id=?',(peer,mid)).fetchone()
   if old and old[0]:continue
   c.execute('INSERT OR IGNORE INTO seen VALUES(?,?)',(peer,mid))
   c.execute("""INSERT INTO message_lifecycle(chat,id,deleted,media_gen) VALUES(?,?,1,1)
    ON CONFLICT(chat,id) DO UPDATE SET deleted=1,revision=revision+1,media_gen=media_gen+1""",(peer,mid))
   c.execute('DELETE FROM messages WHERE chat=? AND id=?',(peer,mid))
   c.execute('DELETE FROM attachments WHERE chat=? AND id=?',(peer,mid))
   c.execute('DELETE FROM media_jobs WHERE chat=? AND id=?',(peer,mid))
   invalidate_message(c,peer,mid);count+=1
 return count
def media_generation(c,peer,mid):
 row=c.execute('SELECT media_gen FROM message_lifecycle WHERE chat=? AND id=?',(peer,mid)).fetchone()
 return row[0] if row else 0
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
  rows=c.execute('SELECT * FROM messages WHERE ts<? ORDER BY ts LIMIT 2000',(cutoff,)).fetchall()
  if not rows:return
  p=DATA/f'archive-{time.time_ns()}.jsonl.gz'; tmp=p.with_suffix('.tmp')
  with gzip.open(tmp,'wt',encoding='utf8') as f:
   for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')
  with open(tmp,'rb') as f:os.fsync(f.fileno())
  tmp.rename(p)
  c.executemany('DELETE FROM messages WHERE chat=? AND id=?',[(r[0],r[1]) for r in rows])
  c.execute('DELETE FROM media_jobs WHERE NOT EXISTS(SELECT 1 FROM messages m WHERE m.chat=media_jobs.chat AND m.id=media_jobs.id)')
  c.execute('DELETE FROM message_lifecycle WHERE deleted=0 AND edit_ts=0 AND NOT EXISTS(SELECT 1 FROM messages m WHERE m.chat=message_lifecycle.chat AND m.id=message_lifecycle.id)')
  c.execute("INSERT INTO counters VALUES('archived',?) ON CONFLICT(name) DO UPDATE SET value=value+excluded.value",(len(rows),))
MIB=1024**2
_resource_lock=threading.Lock()
_resource_cache=(0,None)
_resource_prev='normal'
def memory_probe(proc=Path('/proc'),cgroup=Path('/sys/fs/cgroup')):
 def number(path):
  try:return int(path.read_text().strip())
  except (OSError,ValueError):return None
 available=rss=None
 try:
  for line in (proc/'meminfo').read_text().splitlines():
   if line.startswith('MemAvailable:'):available=int(line.split()[1])*1024
  for line in (proc/'self/status').read_text().splitlines():
   if line.startswith('VmRSS:'):rss=int(line.split()[1])*1024
 except (OSError,ValueError,IndexError):pass
 used=limit=headroom=oom=None
 try:
  cg=next(x.split(':',2)[2] for x in (proc/'self/cgroup').read_text().splitlines() if x.startswith('0::'))
  root=cgroup.resolve();own=(root/cg.lstrip('/')).resolve()
  if not own.is_relative_to(root):raise ValueError('invalid cgroup')
  used=number(own/'memory.current');limit=number(own/'memory.max')
  for path in (own,*own.parents):
   if not path.is_relative_to(root):break
   mx,cur=number(path/'memory.max'),number(path/'memory.current')
   if mx is not None and cur is not None:
    remaining=max(0,mx-cur);headroom=remaining if headroom is None else min(headroom,remaining)
  try:
   oom=int(dict(x.split() for x in (own/'memory.events').read_text().splitlines()).get('oom_kill','0'))
  except (OSError,ValueError):pass
 except (OSError,ValueError,StopIteration,IndexError):pass
 return dict(host_available=available,rss=rss,cgroup_used=used,cgroup_limit=limit,cgroup_headroom=headroom,oom_kill=oom)
def memory_policy(snap,previous='normal'):
 # Hysteresis prevents repeated stop/start due to transient page cache.
 host,cg=snap['host_available'],snap['cgroup_headroom']
 if host is None:return 'unknown'
 if host<384*MIB or (cg is not None and cg<96*MIB):return 'critical'
 if previous=='critical' and (host<512*MIB or (cg is not None and cg<160*MIB)):return 'critical'
 if host<768*MIB or (cg is not None and cg<256*MIB):return 'heavy_paused'
 if previous in ('heavy_paused','critical','unknown') and (host<1024*MIB or (cg is not None and cg<320*MIB)):return 'heavy_paused'
 return 'normal'
def resource_snapshot(force=False):
 global _resource_cache,_resource_prev
 with _resource_lock:
  now=time.monotonic()
  if not force and _resource_cache[1] is not None and now-_resource_cache[0]<5:return _resource_cache[1].copy()
  snap=memory_probe();state=memory_policy(snap,_resource_prev)
  _resource_prev=state;snap['state']=state
  _resource_cache=(now,snap)
  return snap.copy()
def heavy_ok():return resource_snapshot(force=True)['state']=='normal'
def capacity():
 if resource_snapshot()['state']=='critical':return False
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
   elif self.path=='/external-toggle':external_toggle(f['id'][0],f['enabled'][0]=='1')
   elif self.path=='/forum-enable':external_forum_enable(f['enabled'][0]=='1')
   elif self.path=='/youtube-enable':external_yt_enable(f['enabled'][0]=='1')
   elif self.path=='/video-review':
    video_change(f['provider'][0],f['id'][0],int(f['revision'][0]),f['state'][0],f.get('note',[''])[0],clear=f.get('clear',[''])[0]=='1')
   elif self.path=='/video-import':
    if f.get('confirmed',[''])[0]!='1':raise ValueError('confirmation required')
    video_change(f['provider'][0],f['id'][0],int(f['revision'][0]),'review',f.get('note',[''])[0],manifest=f['manifest'][0])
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
  except (ValueError,KeyError,TypeError,OverflowError,IndexError):self.send_error(400);return
  self.send_response(303);self.send_header('Location','/?page=external' if self.path in ('/external-toggle','/forum-enable','/youtube-enable') else '/?page=video' if self.path in ('/video-review','/video-import') else '/');self.end_headers()
 def do_GET(self):
  if self.path=='/healthz':
   # Local operational counters ONLY. No credentials, names/IDs of Telegram chats, content or paths.
   if self.client_address[0]!='127.0.0.1' or self.headers.get('Host','')!='127.0.0.1:8788' or any(self.headers.get(k) for k in ('Forwarded','X-Forwarded-For','X-Forwarded-Host','X-Real-IP')):
    self.send_error(403);return
   with db() as c:
    ext=c.execute("SELECT id,enabled,status,last_success,next_due,(SELECT count(*) FROM external_refs r WHERE r.source_id=external_sources.id) FROM external_sources ORDER BY id").fetchall()
    counts=dict(c.execute("SELECT status,count(*) FROM media_jobs GROUP BY status"))
    tg=c.execute("SELECT count(*),sum(CASE WHEN status='Опрос OK' THEN 1 ELSE 0 END) FROM sources").fetchone()
    forum_used=c.execute('SELECT count(*) FROM forum_calls WHERE ts>?',(int(time.time())-86400,)).fetchone()[0]
    lifetime=c.execute('SELECT coalesce(sum(CASE WHEN deleted=0 AND revision>1 THEN 1 ELSE 0 END),0),coalesce(sum(deleted),0) FROM message_lifecycle').fetchone()
    external_yt_attach(c)
    youtube_used=c.execute('SELECT count(*) FROM youtube_calls WHERE ts>?',(int(time.time())-86400,)).fetchone()[0]
    video=c.execute("""SELECT count(*),coalesce(sum(CASE WHEN r.revision=e.revision AND r.state='reviewed' THEN 1 ELSE 0 END),0),
     coalesce(sum(CASE WHEN r.revision=e.revision AND r.manifest<>'' THEN 1 ELSE 0 END),0)
     FROM (SELECT * FROM main.external_entries UNION ALL SELECT * FROM yt.external_entries) e LEFT JOIN (SELECT * FROM main.video_review UNION ALL SELECT * FROM yt.video_review) r ON r.provider=e.provider AND r.remote_id=e.remote_id
     WHERE e.provider IN ('rutube','youtube') AND (e.provider<>'youtube' OR e.last_seen>=?)""",(int(time.time())-EXT_YT_TTL,)).fetchone()
   yc=external_yt_counts(); ext=[(*r[:5],yc.get(r[0],r[5])) for r in ext]
   payload=json.dumps({'version':'0.13.8','external':[dict(zip(('id','enabled','status','last_success','next_due','count'),r)) for r in ext],'media_pending':counts.get('pending',0)+counts.get('retry',0),'media_done':counts.get('done',0),'media_failed':counts.get('failed',0),'youtube_budget_24h':youtube_used,'youtube_key_configured':bool(external_yt_key()),'forum_calls_24h':forum_used,'forum_key_configured':bool(external_forum_key()),'message_edits':lifetime[0],'message_deleted':lifetime[1],'memory':resource_snapshot(force=True),'video_total':video[0],'video_reviewed':video[1],'video_manifests':video[2],'telegram_sources':tg[0],'telegram_poll_ok':tg[1] or 0},ensure_ascii=False).encode()
   self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(payload);return
  if not self.auth():return
  if self.path.startswith('/media/'):
   name=self.path[7:]
   if not re.fullmatch(r'[a-f0-9]{64}\.webp',name):self.send_error(404);return
   path=MEDIA/name
   with db() as c:linked=c.execute('SELECT 1 FROM attachments a JOIN messages m ON m.chat=a.chat AND m.id=a.id WHERE a.path=? LIMIT 1',(name,)).fetchone()
   if not path.is_file() or not linked:self.send_error(404);return
   self.send_response(200);self.send_header('Content-Type','image/webp');self.send_header('Cache-Control','private, max-age=3600');self.end_headers();self.wfile.write(path.read_bytes());return
  with db() as c:
   catalog_count=c.execute('SELECT count(*) FROM catalog').fetchone()[0]; n=c.execute('SELECT count(*) FROM messages').fetchone()[0]; a=c.execute("SELECT value FROM counters WHERE name='archived'").fetchone(); rows=c.execute('SELECT m.chat,m.id,m.text,m.ts,coalesce(i.title,cast(m.chat as text)),i.username,a.path,a.kind,coalesce(l.revision,1) FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id LEFT JOIN channel_info i ON i.peer=m.chat LEFT JOIN attachments a ON a.chat=m.chat AND a.id=m.id ORDER BY m.ts DESC LIMIT 50').fetchall(); sources=c.execute('SELECT name,status,peer,(SELECT count(*) FROM seen WHERE chat=sources.peer) FROM sources ORDER BY name').fetchall()
  esc=html.escape
  with db() as c:
   catalog=[json.loads(r[0]) for r in c.execute('SELECT payload FROM catalog ORDER BY platform,id')]
   managed={r[0] for r in c.execute('SELECT peer FROM managed_chats')}
   joined=dict(c.execute('SELECT name,joined FROM subscriptions'))
   titles=dict(c.execute('SELECT peer,title FROM channel_info'))
   timing={r[0]:r[1:] for r in c.execute("SELECT name,success,interval FROM sources")}
  hidden=f'<input type=hidden name=csrf value="{CSRF}">'
  from panel_ui import header, source_table, external_table, video_table
  query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
  page=query.get('page',['sources'])[0]
  body=header(page,n,a[0] if a else 0,shutil.disk_usage(DATA).free/1024**3,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,os.getloadavg()[0],capacity(),resource_snapshot())
  if page=='sources':
   body+=source_table(sources,catalog,joined,managed,timing,hidden,query,titles)
   body+=f'<details class="panel"><summary>Добавить источник / импорт каталога</summary><form method=post action=/import>{hidden}<textarea name=catalog placeholder="JSON каталога"></textarea><button>Импорт</button></form><form method=post action=/add>{hidden}<textarea name=sources placeholder="@канал или ссылка"></textarea><input type=number name=history min=0 max=1000 value=20><button>Добавить</button></form></details>'
  elif page=='external':
   with db() as c:
    ext=c.execute("SELECT id,label,url,enabled,status,last_success,next_due,(SELECT count(*) FROM external_refs r WHERE r.source_id=external_sources.id) FROM external_sources ORDER BY label").fetchall()
    external_yt_attach(c)
    links=c.execute("SELECT title,url,first_seen,last_seen,revision,baseline,published_label,flags FROM (SELECT * FROM main.external_entries UNION ALL SELECT * FROM yt.external_entries) WHERE provider<>'youtube' OR last_seen>=? ORDER BY baseline,first_seen DESC,remote_id DESC LIMIT 100",(int(time.time())-EXT_YT_TTL,)).fetchall()
    youtube_used=c.execute('SELECT count(*) FROM youtube_calls WHERE ts>?',(int(time.time())-86400,)).fetchone()[0]
    forum_used=c.execute('SELECT count(*) FROM forum_calls WHERE ts>?',(int(time.time())-86400,)).fetchone()[0]
   yc=external_yt_counts();ext=[(*r[:7],yc.get(r[0],r[7])) for r in ext]
   body+=external_table(ext,links,hidden,bool(external_forum_key()),forum_used,bool(external_yt_key()),youtube_used)
  elif page=='video':
   videos,total,pageno=video_rows(query);body+=video_table(videos,total,pageno,query,hidden)
  elif page=='catalog':body+=catalog_html(catalog)
  elif page=='radar':body+='<h2>Радар инфоповодов</h2><p>Предварительная оценка, не проверка фактов.</p>'
  with db() as c:
   exists=c.execute("SELECT 1 FROM sqlite_master WHERE name='radar_events'").fetchone()
   events_rows=c.execute('SELECT score,category,summary,members FROM radar_events ORDER BY score DESC LIMIT 30').fetchall() if exists else []
   stats=c.execute('SELECT count(*),coalesce(sum(spam),0) FROM radar').fetchone() if exists else (0,0)
   media_counts=dict(c.execute('SELECT status,count(*) FROM media_jobs GROUP BY status'))
  body+=f'<section>Модель: {esc(semantic.status)} · Обработано: {stats[0]} · Возможная реклама: {stats[1]} · OCR: {esc(ocr.status)} · Медиа: очередь {media_counts.get("pending",0)+media_counts.get("retry",0)}, ошибок {media_counts.get("failed",0)}, недоступно {media_counts.get("access_denied",0)+media_counts.get("unavailable",0)}</section>'
  for score,cat,summary,members in (events_rows if page=='radar' else []):
   ids=json.loads(members); body+=f'<article><small>{esc(cat)} · Приоритет {score}/100 · Сообщений {len(ids)} · Каналов {len(set(x[0] for x in ids))}</small>\n{esc(summary)}'
   with db() as c:
    for peer,mid in ids[:10]:
     info=c.execute('SELECT username,title FROM channel_info WHERE peer=?',(peer,)).fetchone()
     if info and info[0] and re.fullmatch(r'[A-Za-z0-9_]+',info[0]):body+=f'<div><a style="color:#9dbaff" href="https://t.me/{info[0]}/{mid}" target="_blank" rel="noopener noreferrer">{esc(info[1] or info[0])} · {mid}</a></div>'
   body+='</article>'
  if page=='feed':body+='<h2>Последние сообщения</h2>' 
  for chat,mid,text,ts,title,user,path,kind,revision in (rows if page=='feed' else []):
   link=f'https://t.me/{user}/{mid}' if user and re.fullmatch(r'[A-Za-z0-9_]+',user) else ''
   stamp=datetime.datetime.fromtimestamp(ts,datetime.timezone.utc).strftime('%d.%m.%Y %H:%M UTC')
   body+=f'<article><small>{esc(title)} · {stamp}{f" · Исправлено (версия {revision})" if revision>1 else ""}</small>\n{esc(text or ("" if path else "[вложение]"))}'
   if link:body+=f' <a style="color:#9dbaff" href="{link}" target="_blank" rel="noopener noreferrer">Оригинал</a>'
   if path:body+=f'<div><a href="/media/{esc(path)}"><img loading="lazy" style="max-width:100%;max-height:420px;border-radius:8px" src="/media/{esc(path)}"></a></div>'
   if path:
    with db() as c: recognized=c.execute('SELECT text FROM image_ocr WHERE path=?',(path,)).fetchone()
    if recognized and recognized[0]:body+=f'<details><summary>Текст изображения (OCR)</summary>{esc(recognized[0])}</details>'
   body+='</article>'

  self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write((body+'</main></body></html>').encode())
async def main():
 from telethon import utils, functions, types
 cfg=config(); client=TelegramClient(str(DATA/'telegram'),int(cfg['api_id']),cfg['api_hash'],flood_sleep_threshold=0); await client.connect()
 if not await client.is_user_authorized(): raise RuntimeError('Run login.py first')
 if not (DATA/'sources.initialized').exists():
  add_sources(cfg.get('sources',[]));(DATA/'sources.initialized').touch()
 active=set()
 heavy_lock=asyncio.Lock()
 provider_until=0.0
 def pause_provider(seconds):
  nonlocal provider_until
  provider_until=max(provider_until,time.monotonic()+max(0,seconds))
 async def wait_provider():
  while provider_until>time.monotonic():
   await asyncio.sleep(max(0.05,provider_until-time.monotonic()))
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
    await wait_provider()
    async for dialog in client.iter_dialogs():
     entity=dialog.entity
     if isinstance(entity,types.Channel) and (getattr(entity,'username',None) or '').lower() in names:
      found.add(entity.username.lower())
      await organize(entity,utils.get_peer_id(entity))
    with db() as c:c.executemany("INSERT OR REPLACE INTO subscriptions VALUES(?,?)",[(n,int(n in found)) for n in names])
   except errors.FloodWaitError as e:pause_provider(e.seconds+5);await asyncio.sleep(e.seconds+5)
   except Exception as e:print('Subscriptions:',type(e).__name__,flush=True)
   await asyncio.sleep(120)

 async def store(peer,m,edited=False):
  kind=media_kind(m)
  if not capacity():return False
  edit_date=getattr(m,'edit_date',None);edit_ts=int(edit_date.timestamp()) if edit_date else 0
  ref=media_identity(m,kind)
  with db() as c:
   c.execute('BEGIN IMMEDIATE')
   if not c.execute('SELECT 1 FROM sources WHERE peer=?',(peer,)).fetchone():return False
   life=c.execute('SELECT revision,edit_ts,media_ref,media_gen,deleted FROM message_lifecycle WHERE chat=? AND id=?',(peer,m.id)).fetchone()
   if life and life[4]:return True
   inserted=c.execute('INSERT OR IGNORE INTO seen VALUES(?,?)',(peer,m.id)).rowcount
   if inserted:
    if kind=='ignored' and not m.raw_text:return True
    c.execute('INSERT OR IGNORE INTO messages VALUES(?,?,?,?,?)',(peer,m.id,int(m.date.timestamp()),m.raw_text,int(kind not in ('ignored','none'))))
    c.execute('INSERT OR IGNORE INTO message_lifecycle(chat,id,edit_ts,media_ref) VALUES(?,?,?,?)',(peer,m.id,edit_ts,ref))
   elif edit_ts or edited:
    old=c.execute('SELECT text,media FROM messages WHERE chat=? AND id=?',(peer,m.id)).fetchone()
    if not old:return True # Do not recreate archived messages.
    if not edit_ts or (life and edit_ts<life[1]):return True
    media_changed=(not life and bool(old[1] or kind not in ('ignored','none'))) or (life and life[2]!=ref)
    if life and edit_ts==life[1]:
     return True # duplicate or ambiguous same-second version; never regress.
    changed=(old[0] or '')!=(m.raw_text or '') or media_changed or old[1]!=int(kind not in ('ignored','none'))
    if changed:
     c.execute('UPDATE messages SET text=?,media=? WHERE chat=? AND id=?',(m.raw_text,int(kind not in ('ignored','none')),peer,m.id))
     if media_changed:
      c.execute('DELETE FROM attachments WHERE chat=? AND id=?',(peer,m.id))
      c.execute('DELETE FROM media_jobs WHERE chat=? AND id=?',(peer,m.id))
     invalidate_message(c,peer,m.id)
    c.execute("""INSERT INTO message_lifecycle(chat,id,revision,edit_ts,media_ref,media_gen) VALUES(?,?,?, ?,?,?)
     ON CONFLICT(chat,id) DO UPDATE SET revision=excluded.revision,edit_ts=excluded.edit_ts,media_ref=excluded.media_ref,media_gen=excluded.media_gen""",
     (peer,m.id,(life[0] if life else 1)+int(changed),edit_ts,ref,(life[3] if life else 0)+int(media_changed)))
   elif life and life[1]:
    return True # A delayed original cannot change an edited media job.
   if kind=='photo':
    c.execute("""INSERT OR IGNORE INTO media_jobs(chat,id)
      SELECT ?,? WHERE EXISTS(SELECT 1 FROM messages WHERE chat=? AND id=?)
      AND NOT EXISTS(SELECT 1 FROM attachments WHERE chat=? AND id=? AND path IS NOT NULL)""",(peer,m.id,peer,m.id,peer,m.id))
   elif kind not in ('ignored','none'):
    c.execute('INSERT OR IGNORE INTO attachments SELECT ?,?,?,NULL WHERE EXISTS(SELECT 1 FROM messages WHERE chat=? AND id=?)',(peer,m.id,kind,peer,m.id))
  return True
 def media_active(c,peer,mid):
  return bool(c.execute("SELECT 1 FROM messages m WHERE m.chat=? AND m.id=? AND EXISTS(SELECT 1 FROM sources s WHERE s.peer=m.chat)",(peer,mid)).fetchone())
 def media_retry(peer,mid,attempts,reason,delay=None,generation=None):
  # No penalty for an account-wide FloodWait or local capacity pause.
  if delay is None:
   attempts+=1;delay=min(600,30*2**(attempts-1))
  status='failed' if attempts>=5 else 'retry'
  with db() as c:
   c.execute('BEGIN IMMEDIATE')
   if generation is not None and media_generation(c,peer,mid)!=generation:return
   c.execute("UPDATE media_jobs SET status=?,attempts=?,next_due=?,last_error=? WHERE chat=? AND id=? AND status IN ('pending','retry')",(status,attempts,int(time.time())+delay,reason,peer,mid))
 def media_finish(peer,mid,status,kind=None,path=None,encoded=None,generation=None):
  with db() as c:
   # Recheck under the same transaction before promoting file/row.
   c.execute('BEGIN IMMEDIATE')
   if generation is not None and media_generation(c,peer,mid)!=generation:return
   if not media_active(c,peer,mid):
    c.execute("UPDATE media_jobs SET status='cancelled',last_error='source_or_message_removed' WHERE chat=? AND id=?",(peer,mid));return
   if path and encoded is not None:
    dest=MEDIA/path
    if not dest.exists():
     tmp=MEDIA/(path+'.'+secrets.token_hex(4)+'.tmp')
     try:tmp.write_bytes(encoded);os.replace(tmp,dest)
     finally:
      if tmp.exists():tmp.unlink()
   if kind is not None:
    c.execute('INSERT INTO attachments VALUES(?,?,?,?) ON CONFLICT(chat,id) DO UPDATE SET kind=excluded.kind,path=excluded.path',(peer,mid,kind,path))
   c.execute("UPDATE media_jobs SET status=?,next_due=0,last_error='' WHERE chat=? AND id=?",(status,peer,mid))
 async def media_tick():
  if not capacity():return False
  with db() as c:
   row=c.execute("""SELECT j.chat,j.id,j.attempts,coalesce(l.media_gen,0) FROM media_jobs j JOIN messages m ON m.chat=j.chat AND m.id=j.id LEFT JOIN message_lifecycle l ON l.chat=j.chat AND l.id=j.id
    WHERE j.status IN ('pending','retry') AND j.next_due<=? AND EXISTS(SELECT 1 FROM sources s WHERE s.peer=j.chat)
    ORDER BY CASE WHEN j.next_due>0 THEN 0 ELSE 1 END,j.next_due,m.ts DESC,j.chat,j.id LIMIT 1""",(int(time.time()),)).fetchone()
  if not row:return False
  peer,mid,attempts,generation=row
  try:
   await wait_provider()
   with db() as c:
    if not media_active(c,peer,mid) or media_generation(c,peer,mid)!=generation:return False
   m=await asyncio.wait_for(client.get_messages(peer,ids=mid),timeout=90)
   if m is None:media_finish(peer,mid,'unavailable',generation=generation);return True
   if getattr(m,'edit_date',None):
    if not await store(peer,m):return False
    with db() as c:
     if media_generation(c,peer,mid)!=generation:return True
   kind=media_kind(m)
   if kind!='photo':media_finish(peer,mid,'skipped',kind if kind not in ('ignored','none') else None,generation=generation);return True
   size=getattr(m.file,'size',None)
   if not size or size<0:media_finish(peer,mid,'size_unknown',generation=generation);return True
   if size>12*1024**2:media_finish(peer,mid,'too_large',generation=generation);return True
   if not capacity():media_retry(peer,mid,attempts,'capacity',30,generation=generation);return True
   await wait_provider()
   with db() as c:
    if not media_active(c,peer,mid) or media_generation(c,peer,mid)!=generation:return False
   raw=await asyncio.wait_for(client.download_media(m,file=bytes),timeout=120)
   if not raw:media_retry(peer,mid,attempts,'empty_download',generation=generation);return True
   if len(raw)>12*1024**2:media_finish(peer,mid,'too_large',generation=generation);return True
   if not heavy_ok():media_retry(peer,mid,attempts,'memory_pressure',30,generation=generation);return True
   encoded=await asyncio.to_thread(encode_image,raw)
   if not encoded:media_finish(peer,mid,'unsupported',generation=generation);return True
   if not capacity():media_retry(peer,mid,attempts,'capacity',30,generation=generation);return True
   name=hashlib.sha256(encoded).hexdigest()+'.webp'
   media_finish(peer,mid,'done','photo',name,encoded,generation=generation)
  except errors.FloodWaitError as e:
   pause_provider(e.seconds+5);media_retry(peer,mid,attempts,'FloodWait',e.seconds+5,generation=generation)
  except Exception as e:
   reason=type(e).__name__
   if reason in ('ChannelPrivateError','ChatAdminRequiredError','UserBannedInChannelError','ChannelInvalidError'):
    media_finish(peer,mid,'access_denied',generation=generation)
   else:media_retry(peer,mid,attempts,reason,generation=generation)
   print('Media:',reason,flush=True)
  return True
 async def media_worker():
  while True:
   try:
    async with heavy_lock:
     if heavy_ok():await media_tick()
   except Exception as e:print('Media worker:',type(e).__name__,flush=True)
   await asyncio.sleep(10)
 @client.on(events.NewMessage())
 async def receive(e):
  if e.chat_id in active:await store(e.chat_id,e.message)
 @client.on(events.MessageEdited())
 async def receive_edit(e):
  if type(e.chat_id) is int:
   with db() as c:tracked=c.execute('SELECT 1 FROM sources WHERE peer=?',(e.chat_id,)).fetchone()
   if tracked:await store(e.chat_id,e.message,edited=True)
 @client.on(events.MessageDeleted())
 async def receive_delete(e):
  # Telegram may omit chat ID. Never guess based on a message ID alone.
  if type(e.chat_id) is int:lifecycle_deleted(e.chat_id,e.deleted_ids)
 async def refresh():
  entities={}
  while True:
   with db() as c:rows=c.execute('SELECT name,peer,history,cursor FROM sources WHERE CASE WHEN coalesce(next_due,0)>0 THEN next_due ELSE coalesce(checked,0)+interval END<=cast(strftime("%s","now") as integer) ORDER BY CASE WHEN coalesce(next_due,0)>0 THEN next_due ELSE coalesce(checked,0)+interval END,name').fetchall()
   with db() as c:active.intersection_update({r[0] for r in c.execute("SELECT peer FROM sources")})
   for name,peer,history,cursor in rows:
    if not capacity():break
    try:
     await wait_provider()
     entity=entities.get(name)
     if entity is None:
      entity=await client.get_entity(int(name) if name.lstrip('-').isdigit() else name);entities[name]=entity
     peer=utils.get_peer_id(entity)
     with db() as c:
      if not c.execute('UPDATE sources SET peer=? WHERE name=?',(peer,name)).rowcount:continue
     active.add(peer)
     with db() as c:c.execute('INSERT OR REPLACE INTO channel_info VALUES(?,?,?)',(peer,getattr(entity,'title',name),getattr(entity,'username',None)))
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
     pause_provider(e.seconds+5);await asyncio.sleep(e.seconds+5)
    except Exception as e:
     entities.pop(name,None)
     with db() as c:c.execute('UPDATE sources SET status=?,checked=?,next_due=0 WHERE name=?',(type(e).__name__,int(time.time()),name))
    await asyncio.sleep(2)
   await asyncio.sleep(15)
 async def maintenance():
  while True:
   async with heavy_lock:
    if heavy_ok() and shutil.disk_usage(DATA).free>8*1024**3:await asyncio.to_thread(archive)
   await asyncio.sleep(300)
 async def analyze():
  while True:
   try:
    async with heavy_lock:
     if heavy_ok():
      await asyncio.to_thread(radar.run,db)
      if capacity() and heavy_ok():await asyncio.to_thread(ocr.run,db,MEDIA)
     else:
      # Release only the idle optional model; keep database and collectors intact.
      if getattr(semantic,'_encoder',None) is not None:
       semantic._encoder=None
       semantic.status='Пауза: нехватка памяти'
       import gc
       await asyncio.to_thread(gc.collect)
   except Exception as e:print('Radar:',type(e).__name__,flush=True)
   await asyncio.sleep(60)
 tasks=[asyncio.create_task(refresh()),asyncio.create_task(subscriptions()),asyncio.create_task(maintenance()),asyncio.create_task(analyze()),asyncio.create_task(media_worker()),asyncio.create_task(external_worker())]
 try:await client.run_until_disconnected()
 finally:
  for task in tasks:task.cancel()
  await client.disconnect()
if __name__=='__main__':
 import sys
 if len(sys.argv)==3 and sys.argv[1]=='--import':
  import_catalog(Path(sys.argv[2]).read_text());sys.exit(0)
 threading.Thread(target=ThreadingHTTPServer(('127.0.0.1',8788),Panel).serve_forever,daemon=True).start();asyncio.run(main())
