#!/usr/bin/python3
"""ARZDATA public game property map collector; object-scoped, no real identities.
One public HTML page per server, JSON literal only (never execute page JS).
Staggered hourly checks, bounded storage and persistent provider backoff.
"""
import argparse,collections,datetime,email.utils,hashlib,html,json,math,os,pathlib,re,sqlite3,time,shutil
import urllib.error,urllib.request
from html.parser import HTMLParser

HOST="https://arzdata.com"
SERVERS={i+1:n for i,n in enumerate(("Phoenix","Tucson","Scottdale","Chandler","Brainburg","Saint-Rose","Mesa","Red-Rock","Yuma","Surprise","Prescott","Glendale","Kingman","Winslow","Payson","Gilbert","Show Low","Casa-Grande","Page","Sun-City","Queen-Creek","Sedona","Holiday","Wednesday","Yava","Faraway","Bumble Bee","Christmas","Mirage","Love","Drake","Space","Home"))}
HOUR=3600
MAX_HTML=2*1024*1024
MAX_DB=256*1024*1024
MAX_ROWS=10000
USER_AGENT="ARZPulse/1.0 (public game property map; hourly checks)"
HEADER=re.compile(r'window\.ARZ_MAP_PAGE\s*=\s*\{\s*RE:\s*\{\s*server:\s*(\d+)\s*,\s*serverName:\s*("(?:[^"\\]|\\.)*")\s*,\s*kind:\s*"business"\s*,\s*status:\s*"all"\s*,\s*group:\s*false\s*,\s*data:\s*')
BTYPES=re.compile(r'^\s*,\s*btypes:\s*')
UPDATED=re.compile(r'Обновлено\s*(\d{1,2}\.\d{1,2}\s*,\s*\d{1,2}:\d{2})',re.I)
NICK=re.compile(r"[A-Za-z0-9_-]{2,40}")
SENSITIVE=re.compile(r"(?i)\b(?:паспорт|снилс|телефон|адрес проживания|пароль|токен)\b|sk-or-v1-|[\w.%+-]+@[\w.-]+\.[a-z]{2,}")
SCHEMA="""
CREATE TABLE IF NOT EXISTS map_server(
 server INTEGER PRIMARY KEY, next_due INTEGER NOT NULL, last_check INTEGER,
 last_success INTEGER, source_label TEXT, payload_sha TEXT, business_count INTEGER, house_count INTEGER,
 status TEXT NOT NULL DEFAULT 'pending', etag TEXT, modified TEXT
);
CREATE TABLE IF NOT EXISTS map_control(id INTEGER PRIMARY KEY CHECK(id=1), next_request INTEGER NOT NULL DEFAULT 0, pause_until INTEGER NOT NULL DEFAULT 0);
INSERT OR IGNORE INTO map_control(id) VALUES(1);
CREATE TABLE IF NOT EXISTS map_object(
 server INTEGER NOT NULL, kind TEXT NOT NULL, game_no INTEGER NOT NULL,
 provider_id INTEGER, name TEXT, type_code INTEGER, type_name TEXT, x REAL, y REAL,
 owner_nick TEXT, raw_status TEXT, present INTEGER NOT NULL, changed_at INTEGER NOT NULL,
 PRIMARY KEY(server,kind,game_no)
);
CREATE TABLE IF NOT EXISTS map_change(
 id INTEGER PRIMARY KEY, server INTEGER NOT NULL, kind TEXT NOT NULL, game_no INTEGER NOT NULL,
 observed INTEGER NOT NULL, source_label TEXT, before_json TEXT, after_json TEXT
);
"""
class Scripts(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.scripts=[];self.text=[];self.current=False;self.buf=[]
    def handle_starttag(self,tag,attrs):
        if tag=="script":self.current=True;self.buf=[]
    def handle_data(self,d):
        if self.current:self.buf.append(d)
        else:self.text.append(d)
    def handle_endtag(self,tag):
        if tag=="script" and self.current:self.scripts.append("".join(self.buf));self.current=False

def bounded_text(value,limit=160):
    if not isinstance(value,str):return None
    value=" ".join(value.split())
    return value[:limit] if value and not SENSITIVE.search(value) else None
def integer(v):return v if type(v) is int and v>=0 else None
def coord(v):
    return round(float(v),3) if type(v) in (int,float) and math.isfinite(v) and abs(v)<=100000 else None
def raw_status(v):
    if type(v) is int:return str(v)
    return bounded_text(v,32)
def projection(kind,r,types):
    n=integer(r.get("n"))
    if n is None:raise ValueError("missing game number")
    t=integer(r.get("t"))
    owner=r.get("o")
    return dict(kind=kind,game_no=n,provider_id=integer(r.get("id")),name=bounded_text(r.get("nm")),
                type_code=t,type_name=bounded_text(types.get(str(t))) if kind=="business" and t is not None else None,
                x=coord(r.get("x")),y=coord(r.get("y")),owner_nick=owner if isinstance(owner,str) and NICK.fullmatch(owner) else None,
                raw_status=raw_status(r.get("st")),present=1)
def parse_map(raw,expected_server):
    if type(expected_server) is not int or expected_server not in SERVERS:raise ValueError("server")
    if not isinstance(raw,bytes) or len(raw)>MAX_HTML:raise ValueError("html bound")
    p=Scripts();p.feed(raw.decode("utf-8","strict"))
    matches=[(s,HEADER.search(s)) for s in p.scripts if "window.ARZ_MAP_PAGE" in s]
    matches=[(s,m) for s,m in matches if m is not None]
    if len(matches)!=1:raise ValueError("map literal missing/ambiguous")
    s,m=matches[0]
    if int(m[1])!=expected_server or re.sub(r'[-\s]+','',json.loads(m[2]).casefold())!=re.sub(r'[-\s]+','',SERVERS[expected_server].casefold()):raise ValueError("server mismatch")
    data,end=json.JSONDecoder().raw_decode(s[m.end():])
    tail=s[m.end()+end:];tm=BTYPES.match(tail)
    if not tm:raise ValueError("business types missing")
    types,_=json.JSONDecoder().raw_decode(tail[tm.end():])
    if not isinstance(data,dict) or not isinstance(types,dict):raise ValueError("schema")
    out=[]; counts={}
    for kind in ("business","house"):
        rows=data.get(kind)
        if not isinstance(rows,list) or not 1<=len(rows)<=MAX_ROWS:raise ValueError("bad layer")
        seen=set()
        for row in rows:
            if not isinstance(row,dict):raise ValueError("bad row")
            r=projection(kind,row,types)
            if r["game_no"] in seen:raise ValueError("duplicate object")
            if r["x"] is None or r["y"] is None:raise ValueError("invalid coordinates")
            seen.add(r["game_no"]);out.append(r)
        counts[kind]=len(rows)
    if counts["business"]<100 or counts["house"]<100:raise ValueError("partial snapshot")
    label=UPDATED.search(" ".join(p.text))
    out.sort(key=lambda r:(r["kind"],r["game_no"]))
    digest=hashlib.sha256(json.dumps(out,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return dict(server=expected_server,source_label=label[1] if label else None,objects=out,counts=counts,payload_sha=digest)
def init(db,now):
    db.executescript(SCHEMA)
    with db:
        db.executemany("INSERT OR IGNORE INTO map_server(server,next_due) VALUES(?,?)",[(i,now+j*109) for j,i in enumerate((32,31,*[k for k in SERVERS if k not in (31,32)]))])
def reserve(db,now):
    db.execute("BEGIN IMMEDIATE")
    try:
        next_req,pause=db.execute("SELECT next_request,pause_until FROM map_control WHERE id=1").fetchone()
        if now<max(next_req,pause):db.rollback();return None
        row=db.execute("SELECT server,etag,modified FROM map_server WHERE next_due<=? ORDER BY next_due,server LIMIT 1",(now,)).fetchone()
        if not row:db.rollback();return None
        db.execute("UPDATE map_control SET next_request=? WHERE id=1",(now+55,))
        db.execute("UPDATE map_server SET last_check=?,next_due=?,status='requesting' WHERE server=?",(now,now+HOUR,row[0]))
        db.commit();return row
    except BaseException:db.rollback();raise
def fail(db,server,now,reason,wait=900,global_pause=False):
    wait=max(60,int(wait))
    with db:
        db.execute("UPDATE map_server SET status=?,next_due=? WHERE server=?",(reason,now+wait,server))
        if global_pause:db.execute("UPDATE map_control SET pause_until=max(pause_until,?) WHERE id=1",(now+wait,))
FIELDS=("provider_id","name","type_code","type_name","x","y","owner_nick","raw_status","present")
def persist(db,snapshot,now,etag=None,modified=None):
    server=snapshot["server"];counts=snapshot["counts"]
    db.execute("BEGIN IMMEDIATE")
    try:
        prev=db.execute("SELECT business_count,house_count,payload_sha FROM map_server WHERE server=?",(server,)).fetchone()
        if prev is None:raise ValueError("unseeded server")
        if any(old is not None and counts[k]<old*0.8 for k,old in zip(("business","house"),prev[:2])):
            db.rollback();fail(db,server,now,"suspect_partial",3600);return {"state":"suspect_partial","server":server}
        changed=0
        if prev[2]!=snapshot["payload_sha"]:
            old={(r[0],r[1]):dict(zip(FIELDS,r[2:])) for r in db.execute("SELECT kind,game_no,provider_id,name,type_code,type_name,x,y,owner_nick,raw_status,present FROM map_object WHERE server=?",(server,))}
            for r in snapshot["objects"]:
                key=(r["kind"],r["game_no"]);before=old.pop(key,None);after={k:r[k] for k in FIELDS}
                if before==after:continue
                changed+=1
                db.execute("""INSERT INTO map_object VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                      ON CONFLICT(server,kind,game_no) DO UPDATE SET provider_id=excluded.provider_id,name=excluded.name,type_code=excluded.type_code,
                      type_name=excluded.type_name,x=excluded.x,y=excluded.y,owner_nick=excluded.owner_nick,raw_status=excluded.raw_status,present=1,changed_at=excluded.changed_at""",
                      (server,*key,*[after[k] for k in FIELDS],now))
                # Initial observation is a baseline, never a change of ownership.
                if before is not None:
                    db.execute("INSERT INTO map_change(server,kind,game_no,observed,source_label,before_json,after_json) VALUES(?,?,?,?,?,?,?)",(server,*key,now,snapshot["source_label"],json.dumps(before,ensure_ascii=False),json.dumps(after,ensure_ascii=False)))
            for (kind,n),before in old.items():
                if before["present"]==0:continue
                after=dict(before,present=0);changed+=1
                db.execute("UPDATE map_object SET present=0,changed_at=? WHERE server=? AND kind=? AND game_no=?",(now,server,kind,n))
                db.execute("INSERT INTO map_change(server,kind,game_no,observed,source_label,before_json,after_json) VALUES(?,?,?,?,?,?,?)",(server,kind,n,now,snapshot["source_label"],json.dumps(before,ensure_ascii=False),json.dumps(after,ensure_ascii=False)))
        db.execute("UPDATE map_server SET last_success=?,source_label=?,payload_sha=?,business_count=?,house_count=?,status='ok',etag=?,modified=? WHERE server=?",(now,snapshot["source_label"],snapshot["payload_sha"],counts["business"],counts["house"],etag,modified,server))
        db.commit();return dict(state="ok",server=server,businesses=counts["business"],houses=counts["house"],changed_or_initial=changed,same_snapshot=prev[2]==snapshot["payload_sha"],source_updated=snapshot["source_label"])
    except BaseException:db.rollback();raise
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
def retry_seconds(value,now):
    try:return max(3600,int(value))
    except (ValueError,TypeError):
        try:return max(3600,int(email.utils.parsedate_to_datetime(value).timestamp())-now)
        except Exception:return 3600
def poll(db,path,now):
    if shutil.disk_usage(path.parent).free<8*1024**3:return {"state":"disk_reserve"}
    if path.is_symlink() or sum(p.stat().st_size for p in (path,pathlib.Path(str(path)+"-wal"),pathlib.Path(str(path)+"-journal")) if p.is_file())>MAX_DB-2*1024**2:return {"state":"storage_cap"}
    row=reserve(db,now)
    if row is None:return {"state":"idle_or_backoff"}
    server,etag,modified=row
    req=urllib.request.Request(f"{HOST}/map?server={server}&type=business",headers={"User-Agent":USER_AGENT,"Accept":"text/html",**({"If-None-Match":etag} if etag else {}),**({"If-Modified-Since":modified} if modified else {})})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as r:
            if r.status!=200:raise ValueError("unexpected status")
            raw=r.read(MAX_HTML+1);new_etag=r.headers.get("ETag");new_modified=r.headers.get("Last-Modified")
        return persist(db,parse_map(raw,server),int(time.time()),new_etag,new_modified)
    except urllib.error.HTTPError as e:
        if e.code==304:
            with db:db.execute("UPDATE map_server SET status='not_modified',last_success=? WHERE server=?",(int(time.time()),server))
            return {"state":"not_modified","server":server}
        if e.code in (403,429):
            delay=retry_seconds(e.headers.get("Retry-After"),now)
            fail(db,server,now,"http_"+str(e.code),max(86400,delay) if e.code==403 else delay,True)
        else:fail(db,server,now,"http_"+str(e.code),900)
        return {"state":"http_"+str(e.code),"server":server}
    except Exception as exc:
        fail(db,server,now,"error_"+type(exc).__name__,900)
        return {"state":"error","server":server,"error_class":type(exc).__name__}
def lookup(db,server,kind,n):
    if server not in SERVERS or kind not in ("business","house") or integer(n) is None:raise ValueError("scope")
    s=db.execute("SELECT last_success,source_label,status FROM map_server WHERE server=?",(server,)).fetchone()
    r=db.execute("SELECT "+",".join(FIELDS)+",changed_at FROM map_object WHERE server=? AND kind=? AND game_no=?",(server,kind,n)).fetchone()
    base=dict(server=server,server_name=SERVERS[server],kind=kind,game_no=n,observed_at=s[0] if s else None,source_updated=s[1] if s else None,source_status=s[2] if s else None,source="ARZDATA unofficial game map",source_url=f"{HOST}/map?server={server}&type={kind}",authority_verified=False,price_or_sale_verified=False)
    if not s or s[0] is None:return dict(base,state="unknown_no_snapshot")
    if r is None or not r[-2]:return dict(base,state="not_listed",absence_is_proof=False)
    return dict(base,state="observed",object=dict(zip(FIELDS+("changed_at",),r)))
def status(db):
    return dict(method="arzdata_map_hourly_v1",servers=dict(db.execute("SELECT status,count(*) FROM map_server GROUP BY status")),
                observed_servers=db.execute("SELECT count(*) FROM map_server WHERE last_success IS NOT NULL").fetchone()[0],
                objects=dict(db.execute("SELECT kind,count(*) FROM map_object WHERE present=1 GROUP BY kind")),
                changes=db.execute("SELECT count(*) FROM map_change").fetchone()[0],latest_success=db.execute("SELECT max(last_success) FROM map_server").fetchone()[0],
                pause_until=db.execute("SELECT pause_until FROM map_control WHERE id=1").fetchone()[0],publication_ready=False)
def main():
    p=argparse.ArgumentParser();p.add_argument("db",type=pathlib.Path);p.add_argument("action",choices=("poll","status","lookup"));p.add_argument("--server",type=int);p.add_argument("--kind",choices=("business","house"));p.add_argument("--number",type=int);a=p.parse_args()
    if a.db.is_symlink():raise ValueError("database symlink")
    if a.action=="poll":
        with sqlite3.connect(a.db,timeout=5) as db:
            os.chmod(a.db,0o600);db.execute("PRAGMA max_page_count=%d"%(MAX_DB//db.execute("PRAGMA page_size").fetchone()[0]));init(db,int(time.time()));out=poll(db,a.db,int(time.time()))
    else:
        with sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True,timeout=5) as db:
            db.execute("PRAGMA query_only=ON");out=status(db) if a.action=="status" else lookup(db,a.server,a.kind,a.number)
    print(json.dumps(out,ensure_ascii=False))
if __name__=="__main__":main()
