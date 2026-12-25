#!/usr/bin/env python3
"""Bounded public-game forum evidence gateway. No arbitrary URLs, profiles or private data.
Production DB writes are limited to shared forum request reservations/cooldown.
"""
import datetime, fcntl, hashlib, json, os, pathlib, re, sqlite3, stat, sys, tempfile, time
import urllib.error, urllib.parse, urllib.request
from collections import Counter
ROOTS={"Surprise":1053,"Prescott":1132,"Glendale":1232,"Kingman":1290,"Winslow":1397,"Payson":1469,"Gilbert":1583,"Show Low":1685,"Casa-Grande":1779,"Page":1907,"Sun-City":1986,"Queen-Creek":2134,"Sedona":2298,"Holiday":2467,"Wednesday":2557,"Yava":2756,"Faraway":2905,"Bumble Bee":3005,"Christmas":3093,"Mirage":3206,"Love":3289,"Phoenix":338,"Tucson":339,"Scottdale":340,"Chandler":352,"Drake":3541,"Space":3798,"Brainburg":539,"Saint Rose":681,"Mesa":753,"Red-Rock":837,"Yuma":953}
NODES={"Surprise":[1053,1054,1055,1060,1061,1105,1106,1107,1678,2547],"Prescott":[1132,1133,1134,1136,1137,1138,1139,1140,1141],"Glendale":[1232,1233,1234,1235,1236,1237,1238,1286,1287,1546],"Kingman":[1290,1291,1294,1295,1296,1297,1298,1336,1346,1347,1366,3172],"Winslow":[1397,1398,1399,1400,1401,1402,1403,1404,1405,1406,1413],"Payson":[1469,1470,1471,1474,1475,1476,1477,1535,1976,1484],"Gilbert":[1583,1586,1587,1588,1589,1590,1591,1593,1595,1596],"Show Low":[1685,1689,1691,1692,1693,1694,1695,1697,1704],"Casa-Grande":[1779,1790,1792,1793,1794,1795,1796,1798,1855,1856,2550],"Page":[1907,1911,1912,1913,1914,1915,1916,1917,1967,1962,2374],"Sun-City":[1986,1988,1989,1990,1991,1992,1993,1994,1996,2461,3279],"Queen-Creek":[2134,2136,2137,2138,2139,2140,2141,2144,2145,2279],"Sedona":[2298,2300,2301,2302,2303,2304,2305,2308],"Holiday":[2467,2468,2469,2470,2471,2472,2473,2474,2475,2476,2477,2527],"Wednesday":[2557,2558,2567,2568,2569,2570,2571,2572,2573,2575,2577,2622],"Yava":[2756,2757,2764,2765,2766,2767,2768,2770,2771,2838],"Faraway":[2905,2906,2914,2915,2916,2917,2918,2920,2923,2924,2913],"Bumble Bee":[3005,3006,3013,3014,3016,3019,3020,3070,3071,3074,3012,3105],"Christmas":[3093,3094,3108,3109,3110,3111,3112,3113,3114,3117,3373],"Mirage":[3206,3207,3208,3209,3210,3211,3212,3213,3215,3216],"Love":[3289,3290,3298,3299,3300,3301,3302,3303,3304,3305],"Phoenix":[338,525,617,619,1188,1204,1205,1221,2376,894],"Tucson":[339,523,1202,1207,625,1208,627,1209,1370,1201,1554],"Scottdale":[340,521,1203,1212,1213,1214,632,633,1679,1540,1874,915,1565],"Chandler":[352,519,640,641,642,643,644,946,1215,1367,1122],"Drake":[3541,3542,3544,3545,3546,3547,3549,3550,3551,3630,3767],"Space":[3798,3849,3850,3851,3852,3853,3854,3856,3870,3843],"Brainburg":[539,540,634,635,636,638,639,948,1219,1359],"Saint Rose":[681,682,684,685,686,687,688,728,1123,1220,2045],"Mesa":[753,762,763,764,765,766,767,1218,1364,760],"Red-Rock":[837,838,839,840,842,843,844,911,1216,913],"Yuma":[953,955,957,959,961,1017,1019,1217,1677,1012]}
TOPICS={"appeal":"пересмотр","unban":"разбан","blacklist":"ЧСП","auction":"аукцион","sanction_lift":"наказание снято","rules":"правила"}
BASE="https://arizona-ai.ru/api/v1/forum/"
FORUM="https://forum.arizona-rp.com/"
PROD=pathlib.Path("/opt/arzpulse/data/pulse.db")
KEY=pathlib.Path("/opt/arzpulse/data/forum-api.key")
STATE=pathlib.Path("/var/lib/arzpulse-targeted-forum")
MAX_RUN=40
MIN_INTERVAL=1.0
FAIR_BATCH=8
FAIR_PAUSE=17.0
MAX_DAY=160
MAX_RESPONSE=1024*1024
MAX_RESULT=30
ID=re.compile(r"[1-9][0-9]{0,18}\Z")
NICK=re.compile(r"[A-Za-z][A-Za-z0-9-]{1,22}_[A-Za-z][A-Za-z0-9-]{1,22}\Z")
PRIVATE=re.compile(r"(?i)\b(?:телефон|паспорт|снилс|адрес проживания|реальное имя|настоящее имя|личн(?:ый|ые|ая) контакт|средство связи|пароль|токен|discord|телеграм|вконтакте|whatsapp|email|e-mail)\b|[\w.%+-]+@[\w.-]+\.[a-z]{2,}|(?:https?://|www\.)\S+|\b(?:\+?7|8)[ -]?\d{3}[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}\b|sk-or-v1-|\*\*\* Скрытый текст")
GAME=re.compile(r"(?i)\b(?:бан\w*|мут\w*|жалоб\w*|наказани\w*|пересмотр\w*|правил\w*|оск\w*|аукцион\w*|ставк\w*|бизнес\w*|недвижимост\w*|имуществ\w*|игров\w*|разбан\w*|чсп|чс|сервер\w*|выдан\w*|доказательств\w*|наруш\w*|отказ\w*|закрыт\w*|одобрен\w*|снижен\w*)\b")
GAME_FIELDS={
 "subject":re.compile(r'(?im)^\s*(?:\d+\.\s*)?Ваш игровой ник\s*:\s*["«]?([A-Za-z][A-Za-z0-9-]{1,22}_[A-Za-z][A-Za-z0-9-]{1,22})["»]?\s*$'),
 "accused":re.compile(r'(?im)^\s*(?:\d+\.\s*)?Игровой ник нарушителя\s*:\s*["«]?([A-Za-z][A-Za-z0-9-]{1,22}_[A-Za-z][A-Za-z0-9-]{1,22})["»]?\s*$'),
 "admin":re.compile(r'(?im)^\s*(?:\d+\.\s*)?Игровой ник администратора\s*:\s*["«]?([A-Za-z][A-Za-z0-9-]{1,22}_[A-Za-z][A-Za-z0-9-]{1,22})["»]?\s*$')
}

# Separate event references from game excerpts. No personal account graph.
PERSONAL_LINE=re.compile(r"(?i)(?:\b(?:возраст|лет отроду|реальн(?:ое|ый|ая) (?:имя|возраст|фамилия)|(?:ваше|мо[её]) имя|фамилия|дата рождения|год рождения|меня зовут|мне\s+\d{1,3}\s*(?:лет|года?|годик)|средство связи|для связи|личн(?:ый|ые|ая) (?:контакт|аккаунт|страница)|напиши(?:те)? мне|мой юзернейм|логин|телефон|паспорт|пароль|токен|скрытый текст)\b|^\s*(?:\d+\.\s*)?(?:имя|возраст|фио)\s*[:—-])")
PUBLIC_CHANNEL_LABEL=re.compile(r"(?i)(?:\b(?:игровой|новостной)\s+(?:блог|канал|паблик)\b|\b(?:канал|блог|паблик)\s+(?:по|об|про|о)\s+(?:arizona(?:\s*rp)?|аризон\w*)\b)")
EVENT_REFERENCE=re.compile(r"(?i)(?:\b(?:доказательств\w*|видеозапис\w*|ролик\w*|видео|публикаци\w*|пост\b|трансляци\w*|новост\w*|аукцион\w*|бан\w*|жалоб\w*|разбан\w*|наказани\w*|игров\w*)\b|arizona\s*rp|аризон\w*)")
URL_TOKEN=re.compile(r"https?://[^\s<>\"'\[\]{}]+",re.I)
def public_reference_url(raw,channel_label=False):
 try:u=urllib.parse.urlsplit(raw.rstrip(".,;:!?)]»"))
 except ValueError:return None
 if u.scheme not in ("http","https") or u.username or u.password or u.port is not None or u.fragment:return None
 host=u.netloc.lower();path=u.path.rstrip("/")
 if host in ("t.me","telegram.me"):
  m=re.fullmatch(r"/(?:s/)?([A-Za-z][A-Za-z0-9_]{3,31})/([1-9][0-9]{0,12})",path)
  if m and not u.query and m.group(1).lower() not in ("c","joinchat","share","addstickers","login","proxy","socks"):
   return "telegram_post","https://t.me/"+m.group(1).lower()+"/"+m.group(2)
  # Explicitly named *public channel preview*, not a bare username/profile.
  m=re.fullmatch(r"/s/([A-Za-z][A-Za-z0-9_]{3,31})",path)
  if m and channel_label and not u.query:return "public_game_channel_candidate","https://t.me/s/"+m.group(1).lower()
 if host in ("vk.com","www.vk.com","m.vk.com") and not u.query:
  if re.fullmatch(r"/(?:wall|video)-[1-9][0-9]{0,15}_[1-9][0-9]{0,15}",path):
   return "vk_community_post","https://vk.com"+path
  if channel_label and re.fullmatch(r"/(?:club|public)[1-9][0-9]{0,15}",path):
   return "public_game_channel_candidate","https://vk.com"+path
 if host in ("youtube.com","www.youtube.com","m.youtube.com","youtu.be"):
  vid=None
  if host=="youtu.be" and not u.query:vid=path.removeprefix("/")
  elif path=="/watch":
   q=urllib.parse.parse_qs(u.query)
   if len(q.get("v",[]))==1:vid=q["v"][0]
  elif not u.query and re.fullmatch(r"/(?:shorts|live)/[A-Za-z0-9_-]{11}",path):vid=path.rsplit("/",1)[-1]
  if vid and re.fullmatch(r"[A-Za-z0-9_-]{11}",vid):return "youtube_video","https://www.youtube.com/watch?v="+vid
  if host!="youtu.be" and channel_label and not u.query and re.fullmatch(r"/channel/UC[A-Za-z0-9_-]{22}",path):
   return "public_game_channel_candidate","https://www.youtube.com"+path
 return None
def public_event_references(body):
 if not isinstance(body,str) or len(body)>64000 or re.search(r'(?i)\*\*\*\s*скрытый текст',body):return []
 found={}
 for line in body.splitlines():
  if PERSONAL_LINE.search(line):continue
  if not EVENT_REFERENCE.search(line) and not PUBLIC_CHANNEL_LABEL.search(line):continue
  for raw in URL_TOKEN.findall(line):
   try:ref=public_reference_url(raw,bool(PUBLIC_CHANNEL_LABEL.search(line)))
   except ValueError:continue
   if ref:
    kind,url=ref
    found[url]={"kind":kind,"url":url,"access_verified":False,"event_relevance_verified":False,"ownership_verified":False}
    if len(found)>=12:return list(found.values())
 return list(found.values())

def num(v):
 s=str(v) if type(v) in (int,str) else ""
 return s if ID.fullmatch(s) else None
def safe(v,n=220):
 if not isinstance(v,str):return None
 v=" ".join(v.split())
 return v[:n] if v and not PRIVATE.search(v) else None
def parts(data):
 s=data.get("text_content")
 if not isinstance(s,str) or len(s)>64000:return {"claimed_game_roles":{},"game_excerpts":[],"public_event_references":[]}
 roles={}
 for k,p in GAME_FIELDS.items():
  found={x for x in p.findall(s) if NICK.fullmatch(x)}
  if len(found)==1:roles[k]=next(iter(found))
 lines=[]
 for line in re.split(r"[\r\n]+|(?<=[.!?])\s+",s):
  t=safe(line,300) if not PERSONAL_LINE.search(line) else None
  if t and GAME.search(t) and len(lines)<12:lines.append(t)
 return {"claimed_game_roles":roles,"game_excerpts":lines,"public_event_references":public_event_references(s)}
def canonical(v,tid=None,pid=None):
 if not isinstance(v,str):return None
 u=urllib.parse.urlsplit(v)
 if u.scheme!="https" or u.netloc!="forum.arizona-rp.com" or u.query or u.fragment:return None
 path=u.path.rstrip("/")
 if pid and tid:
  return FORUM+"threads/"+tid+"/post-"+pid if path in ("/threads/"+tid+"/post-"+pid,"/posts/"+pid) else None
 if tid:return FORUM+"threads/"+tid+"/" if path=="/threads/"+tid else None
 return None
def date(v):
 return v if type(v) is int and 0<v<=4102444800 else safe(v,40)
def plan(v):
 if not isinstance(v,dict):raise ValueError("plan")
 mode=v.get("mode")
 if mode=="discover":
  if set(v)!={"mode","topic","servers"} or v["topic"] not in TOPICS:raise ValueError("topic")
  s=v["servers"]
  if s=="all":s=list(ROOTS)
  if not isinstance(s,list) or not 1<=len(s)<=32 or any(not isinstance(x,str) or x not in ROOTS for x in s) or len(set(s))!=len(s):raise ValueError("servers")
  return {"mode":mode,"servers":s,"topic":v["topic"]}
 if mode=="case":
  if set(v)!={"mode","cases"} or not isinstance(v["cases"],list) or not 1<=len(v["cases"])<=3:raise ValueError("cases")
  out=[]
  for x in v["cases"]:
   if not isinstance(x,dict) or set(x)!={"server","thread_id"} or x["server"] not in ROOTS or num(x["thread_id"]) is None:raise ValueError("case")
   out.append({"server":x["server"],"thread_id":num(x["thread_id"])})
  if len({(x["server"],x["thread_id"]) for x in out})!=len(out):raise ValueError("duplicate")
  return {"mode":mode,"cases":out}
 raise ValueError("mode")
def search_path(server,query,search_type="thread"):
 if server not in ROOTS or search_type not in ("thread","post") or not (query in TOPICS.values() or NICK.fullmatch(query)):raise ValueError("query")
 return "search/threads?"+urllib.parse.urlencode({"query":query,"sort":"date","nodes":ROOTS[server],"include_children":"true","search_type":search_type})
def search_rows(data):
 if not isinstance(data,list):raise ValueError("search shape")
 out=[]; seen=set()
 for x in data[:200]:
  if not isinstance(x,dict):continue
  tid=num(x.get("thread_id"));pid=num(x.get("post_id"))
  if not tid:continue
  url=canonical(x.get("url"),tid,pid) if pid else canonical(x.get("url"),tid)
  if not url or url in seen:continue
  title=safe(x.get("title"))
  if not title:continue
  seen.add(url);out.append({"thread_id":tid,"post_id":pid,"url":url,"title":title,"published":date(x.get("create_date")),"forum_label":safe(x.get("forum"),90),"scope_verified":False})
  if len(out)>=MAX_RESULT:break
 return {"provider_count":len(data),"kept":len(out),"truncated":len(data)>len(out),"items":out}
def do_sql(path):
 return sqlite3.connect(path,timeout=2)
def reserve(c,now,own_last=None):
 c.execute("BEGIN IMMEDIATE")
 try:
  row=c.execute("SELECT cooldown FROM forum_budget WHERE id=1").fetchone()
  if not row:raise ValueError("shared gate unavailable")
  last=c.execute("SELECT max(ts) FROM forum_calls").fetchone()[0] or 0
  if row[0]>now:c.rollback();return "cooldown",row[0]
  # The legacy shared ledger uses whole seconds. On another process\'s last
  # reservation, wait through its complete second plus one full second.
  # On our own reservation, monotonic spacing is also enforced before gate.
  due=last+(1 if own_last is not None and last==own_last else 2)
  if due>now:c.rollback();return "wait",due
  c.execute("INSERT INTO forum_calls(ts) VALUES(?)",(now,));c.commit();return "ok",now
 except BaseException:c.rollback();raise
def pause(seconds):
 with do_sql(PROD) as c:c.execute("UPDATE forum_budget SET cooldown=max(cooldown,?) WHERE id=1",(int(time.time())+seconds,))
def gate(deadline,own_last=None):
 for _ in range(60):
  now=int(time.time())
  if now>=deadline:return "deadline",None
  with do_sql(PROD) as c:state,due=reserve(c,now,own_last)
  if state!="wait":return state,due
  time.sleep(min(3,max(1,due-now)))
 return "busy",None
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**k):return None
class Stop(Exception):pass
def emit(x):print(json.dumps(x,ensure_ascii=False,separators=(",",":")),flush=True)
def save(report):
 fd,tmp=tempfile.mkstemp(prefix=".report-",dir=STATE)
 with os.fdopen(fd,"w",encoding="utf-8") as f:
  json.dump(report,f,ensure_ascii=False,separators=(",",":"));f.flush();os.fsync(f.fileno())
 os.replace(tmp,STATE/"last-report.json")
def key_read():
 st=KEY.lstat()
 if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid() or stat.S_IMODE(st.st_mode)&0o077 or st.st_size>256:raise ValueError("protected key unavailable")
 key=KEY.read_text().strip()
 if not re.fullmatch(r"[A-Za-z0-9_-]{20,128}",key):raise ValueError("key format")
 return key
class Gateway:
 def __init__(self,report,ledger,key):
  self.report=report;self.ledger=ledger;self.key=key;self.deadline=int(time.time())+40*60;self.last_reserved=None;self.last_started=None
 def request(self,path,kind):
  if not (re.fullmatch(r"thread/[1-9][0-9]{0,18}(?:/category|/posts\?page=[1-9][0-9]{0,5})?|post/[1-9][0-9]{0,18}",path) or path.startswith("search/threads?")):raise Stop("route")
  if path.startswith("search/"):
   q=urllib.parse.parse_qs(path.split("?",1)[1],strict_parsing=True);servers=[s for s,n in ROOTS.items() if q.get("nodes")==[str(n)]]
   if len(servers)!=1 or len(q.get("query",[]))!=1 or len(q.get("search_type",[]))!=1 or path!=search_path(servers[0],q["query"][0],q["search_type"][0]):raise Stop("search route")
  now=int(time.time())
  if self.report["requests"]>=MAX_RUN or self.ledger.execute("SELECT count(*) FROM calls WHERE ts>?",(now-86400,)).fetchone()[0]>=MAX_DAY:raise Stop("request cap")
  # Every eighth request yields a full legacy slot to the normal collector.
  n=self.report["requests"]
  if n and n%FAIR_BATCH==0:time.sleep(FAIR_PAUSE)
  if self.last_started is not None:time.sleep(max(0.0,MIN_INTERVAL-(time.monotonic()-self.last_started)))
  state,stamp=gate(self.deadline,self.last_reserved)
  if state!="ok":raise Stop("shared_"+state)
  self.last_reserved=stamp
  with self.ledger:self.ledger.execute("INSERT INTO calls(ts) VALUES(?)",(int(time.time()),))
  self.report["requests"]+=1;save(self.report)
  emit({"progress":"REQUEST_STARTED","stage":kind,"requests":self.report["requests"]})
  try:
   op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
   self.last_started=time.monotonic()
   with op.open(urllib.request.Request(BASE+path,headers={"Authorization":"Bearer "+self.key,"Accept":"application/json","User-Agent":"ARZPulse/1.0 bounded public-game evidence"}),timeout=25) as r:
    raw=r.read(MAX_RESPONSE+1)
    if len(raw)>MAX_RESPONSE:raise Stop("response limit")
    obj=json.loads(raw)
    if not isinstance(obj,dict) or obj.get("status")!="success" or "data" not in obj:return "schema",None
    return "ok",obj["data"]
  except urllib.error.HTTPError as e:
   if e.code==429:
    try:d=max(60,min(86400,int(e.headers.get("Retry-After","60"))))
    except ValueError:d=3600
    pause(d);raise Stop("provider_429")
   if e.code in (401,403):raise Stop("provider_auth")
   if e.code>=500:pause(60);raise Stop("provider_5xx")
   return "http_"+str(e.code),None
  except (TimeoutError,urllib.error.URLError,OSError):pause(60);raise Stop("network")
  except (ValueError,UnicodeError):return "schema",None
 def discovery(self,server,query,search_type):
  status,data=self.request(search_path(server,query,search_type),"search")
  out={"stage":"search","server":server,"query_kind":"game_alias" if NICK.fullmatch(query) else "topic","status":status}
  if status=="ok":
   try:out.update(search_rows(data))
   except ValueError:out["status"]="schema"
  self.report["results"].append(out);save(self.report)
 def case(self,server,tid):
  out={"stage":"case","server":server,"thread_id":tid,"scope_verified":False,"posts":[]}
  self.report["results"].append(out)
  stat_,d=self.request("thread/"+tid+"/category","category")
  if stat_!="ok" or not isinstance(d,dict) or num(d.get("id")) is None or int(num(d["id"])) not in NODES[server]:
   out["status"]="scope_not_established";save(self.report);return
  out["scope_verified"]=True
  s,d=self.request("thread/"+tid,"thread")
  if s!="ok" or not isinstance(d,dict) or num(d.get("id"))!=tid or not canonical(d.get("url"),tid):
   out["status"]="thread_unavailable";save(self.report);return
  orig=num(d.get("thread_post_id"))
  out.update(title=safe(d.get("title")),date=date(d.get("create_date")),closed=d.get("is_closed") if type(d.get("is_closed")) is bool else None,
             prefix=safe(d.get("prefix"),80),original={"url":FORUM+"threads/"+tid+"/post-"+orig if orig else FORUM+"threads/"+tid+"/",**parts(d)})
  pages=num(d.get("pages_count"));seen=set();ids=[]
  if pages and int(pages)<=999999:
   for pg in dict.fromkeys(["1",pages]):
    st,v=self.request("thread/"+tid+"/posts?page="+pg,"posts")
    if st=="ok" and isinstance(v,list):
     for x in v[:250]:
      z=num(x)
      if z and z!=orig and z not in seen:seen.add(z);ids.append(z)
  for pid in ids[-4:]:
   s,v=self.request("post/"+pid,"post")
   thread=v.get("thread") if isinstance(v,dict) else None
   if s=="ok" and isinstance(thread,dict) and num(thread.get("id"))==tid and num(v.get("id"))==pid and canonical(v.get("url"),tid,pid):
    out["posts"].append({"url":canonical(v["url"],tid,pid),"date":date(v.get("create_date")),**parts(v),"authority_verified":False})
  out["status"]="partial" if ids and len(out["posts"])<min(len(ids),4) else "observed"
  out["reply_ids_seen_on_edge_pages"]=len(ids);out["reply_pages_complete"]=pages=="1" and len(ids)<=4
  save(self.report)
  subject=out["original"]["claimed_game_roles"].get("subject")
  if subject and NICK.fullmatch(subject):self.discovery(server,subject,"thread")
def selftest():
 assert len(plan({"mode":"discover","topic":"appeal","servers":"all"})["servers"])==32
 for bad in ({"mode":"discover","topic":"http://example.net","servers":"all"},{"mode":"case","cases":[{"server":"Space","thread_id":"../1"}]},{"mode":"discover","topic":"appeal","servers":["Home"]}):
  try:plan(bad);raise AssertionError("invalid accepted")
  except ValueError:pass
 assert "nodes=3798" in search_path("Space","appeal" if False else TOPICS["appeal"])
 assert canonical("https://forum.arizona-rp.com/threads/123/","123")
 assert not canonical("https://evil.example/threads/123/","123")
 assert not canonical("https://forum.arizona-rp.com/threads/123/post-234","123","235")
 x=parts({"text_content":"Ваш игровой ник: Game_Player\nИгровой ник администратора: Other_Player\nБан 10 дней.\nСредство связи: https://t.me/private"})
 assert x["claimed_game_roles"]=={"subject":"Game_Player","admin":"Other_Player"} and len(x["game_excerpts"])>=1 and not any("https" in y for y in x["game_excerpts"])
 c=sqlite3.connect(":memory:");c.executescript("CREATE TABLE forum_budget(id INT,cooldown INT);INSERT INTO forum_budget VALUES(1,0);CREATE TABLE forum_calls(ts INT);")
 assert reserve(c,100)[0]=="ok" and reserve(c,101)[0]=="wait" and reserve(c,101,100)[0]=="ok" and reserve(c,101,101)[0]=="wait" and reserve(c,102,101)[0]=="ok" and reserve(c,103)[0]=="wait" and reserve(c,104)[0]=="ok"
 c.execute("UPDATE forum_budget SET cooldown=200");c.commit();assert reserve(c,130)[0]=="cooldown"
 assert search_rows([{"thread_id":123,"url":"https://forum.arizona-rp.com/threads/123/","title":"жалоба"},{"thread_id":123,"url":"https://forum.arizona-rp.com/threads/123/","title":"дубль"}])["kept"]==1
 emit({"result":"SELFTEST_OK","network_calls":0,"server_roots":len(ROOTS)})

def reference_selftest():
    cases=[
      ("Видео жалобы https://youtu.be/TESTvideo01",["youtube_video"]),
      ("Пост об аукционе https://t.me/GameNews/123",["telegram_post"]),
      ("Новость: https://vk.com/wall-123_456",["vk_community_post"]),
      ("Игровой канал https://t.me/s/GameNews",["public_game_channel_candidate"]),
      ("Канал про Arizona RP https://vk.com/public123",["public_game_channel_candidate"]),
      ("Средство связи: https://t.me/SomeUser",[]),
      ("Мой юзернейм @someuser",[]),
      ("Игровой канал https://t.me/SomeUser",[]),
      ("Имя: Test; игровой пост https://t.me/GameNews/123",[]),
      ("Возраст: 19; видео https://youtu.be/TESTvideo01",[]),
      ("Пост https://t.me/c/12345/333",[]),
      ("Жалоба https://vk.com/id123",[]),
      ("Видео https://youtube.com.evil.invalid/watch?v=TESTvideo01",[]),
      ("Видео https://www.youtube.com/watch?v=TESTvideo01&si=secret",["youtube_video"]),
      ("Пост https://t.me/GameNews/123\nПост https://t.me/GameNews/123",["telegram_post"]),
      ("Discord https://discord.gg/example",[]),
      ("*** Скрытый текст видео https://youtu.be/TESTvideo01",[]),
      ("Время события: 10:30",[]),
    ]
    for body,expected in cases:
        got=public_event_references(body)
        assert [x["kind"] for x in got]==expected,(body,got)
        assert all(not x["ownership_verified"] and not x["access_verified"] for x in got)
    r=parts({"text_content":"Ваш игровой ник: Game_Player\nВозраст: 19, игра Arizona RP\nВидеозапись жалобы https://youtu.be/TESTvideo01"})
    assert r["claimed_game_roles"]=={"subject":"Game_Player"}
    assert not any("Возраст" in s for s in r["game_excerpts"])
    assert r["public_event_references"][0]["url"]=="https://www.youtube.com/watch?v=TESTvideo01"
    assert len(public_event_references("\n".join("Пост https://t.me/GameNews/"+str(i+1) for i in range(20))))==12
    print("REFERENCE_SELFTEST_OK 20 cases; no network")

def main():
 if sys.argv[1:]==["--self-test"]:selftest();reference_selftest();return
 if sys.argv[1:]==["--report"]:
  if not (STATE/"last-report.json").is_file():emit({"status":"not_started"});return
  print((STATE/"last-report.json").read_text());return
 if sys.argv[1:]:raise ValueError("arguments")
 raw=sys.stdin.buffer.read(8193)
 if len(raw)>8192:raise ValueError("plan size")
 p=plan(json.loads(raw))
 if os.geteuid()==0 or STATE.is_symlink() or not STATE.is_dir() or STATE.stat().st_uid!=os.geteuid():raise ValueError("service state")
 os.umask(0o077)
 with open(STATE/"run.lock","a") as lock:
  try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:emit({"status":"busy"});return
  key=key_read()
  with sqlite3.connect(STATE/"ledger.db") as led:
   led.execute("CREATE TABLE IF NOT EXISTS calls(ts INTEGER NOT NULL)")
   # Bound local bookkeeping; production ledger untouched except reservations/cooldown.
   led.execute("DELETE FROM calls WHERE ts<=?",(int(time.time())-86400,));led.commit()
   report={"method":"targeted_forum_gateway_v3_candidate","started":int(time.time()),"plan":p,"status":"running","requests":0,"results":[],"publication_ready":False,"production_content_writes":0}
   save(report);g=Gateway(report,led,key)
   try:
    if p["mode"]=="discover":
     for server in p["servers"]:g.discovery(server,TOPICS[p["topic"]],"thread")
    else:
     for case in p["cases"]:g.case(case["server"],case["thread_id"])
    report["status"]="complete"
   except Stop as e:report.update(status="stopped",reason=str(e))
   except BaseException as e:report.update(status="stopped",reason=type(e).__name__)
   finally:
    report["finished"]=int(time.time());save(report)
    emit({"result":"FORUM_TARGETED_REPORT","status":report["status"],"reason":report.get("reason"),"requests":report["requests"],"stages":dict(Counter(x["stage"] for x in report["results"])),"search_candidates":sum(x.get("kept",0) for x in report["results"]),"publication_ready":False})
if __name__=="__main__":
 try:main()
 except BaseException as e:emit({"result":"STOP","error_class":type(e).__name__});sys.exit(1)
