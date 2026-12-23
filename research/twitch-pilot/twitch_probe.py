"""ARZ Pulse read-only Twitch pilot. API content is kept only in the calling
process. Do not write snapshots to archives, send them to models, or share them.
No calls are made by import. App registration and a protected credential file
are required for a live probe."""
from __future__ import annotations
import datetime as dt
import json
import re
import stat
import time
import urllib.parse as url
import urllib.request as req
import urllib.error as err
from collections import deque
from pathlib import Path

SOURCES = {
    "arz_online": ("ARZ Online", True), "marasshakursamp": ("Maras Shakur", True),
    "augusttbtw": ("Jellex", False), "puerchik992": ("puerchik992", True),
    "khomich044": ("khomich044", True), "kkarma1337": ("kkarma1337", True),
    "kamamber_gg": ("kamamber_gg", True), "kniazofficial": ("KniazOFFicial", True),
    "brulyovlive": ("Brulyov", False), "barry_slens": ("Slens", False),
    "vertey1": ("Vertey1", False), "letnoff": ("The Letoff", False),
    "ichironakata": ("Ichiro Nakata", False), "yumatoren": ("Leonardo Toren", False),
}
ID = re.compile(r"[1-9][0-9]{0,20}")
CLIP = re.compile(r"[A-Za-z0-9_-]{1,160}")
TOKEN = re.compile(r"[A-Za-z0-9_-]{20,128}")
GAME = re.compile(r"arizona\s*(?:rp|role\s*play|mobile)|аризон[аы]\s*(?:рп|rp)", re.I)
API = "https://api.twitch.tv/helix/"
AUTH = "https://id.twitch.tv/oauth2/"
TTL = 3600  # Snapshot visibility, shorter than 24h caching ceiling.
MAX_BODY = 1024 * 1024

class ProbeError(Exception):
    pass

class NoRedirect(req.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def transport(method, endpoint, params, headers):
    if endpoint not in (AUTH+"token", AUTH+"validate", API+"users", API+"streams", API+"videos", API+"clips"):
        raise ProbeError("invalid endpoint")
    data = url.urlencode(params, doseq=True).encode() if method == "POST" else None
    address = endpoint + ("?" + url.urlencode(params, doseq=True) if method == "GET" and params else "")
    request = req.Request(address, data=data, headers=headers, method=method)
    try:
        with req.build_opener(NoRedirect()).open(request, timeout=12) as result:
            raw = result.read(MAX_BODY+1)
            if len(raw)>MAX_BODY: raise ProbeError("response too large")
            return result.status, dict(result.headers), json.loads(raw)
    except err.HTTPError as e:
        return e.code, dict(e.headers), {}
    except (OSError, ValueError):
        raise ProbeError("transport or malformed JSON") from None

def load_credentials(path: Path):
    # Credentials supplied specifically for this app. No environment scanning.
    if path.is_symlink(): raise ProbeError("unsafe credential path")
    st=path.stat()
    if not stat.S_ISREG(st.st_mode) or st.st_mode & 0o077 or st.st_size>1024:
        raise ProbeError("credential file must be regular, mode 0600")
    try:
        result=json.loads(path.read_text())
        cid,secret=result["client_id"],result["client_secret"]
        if not isinstance(cid,str) or not TOKEN.fullmatch(cid) or not isinstance(secret,str) or not TOKEN.fullmatch(secret):
            raise ValueError()
        return cid,secret
    except (ValueError,TypeError,KeyError):
        raise ProbeError("invalid credential file") from None

def check_rows(payload):
    rows=payload.get("data") if isinstance(payload,dict) else None
    if not isinstance(rows,list) or len(rows)>100 or any(not isinstance(x,dict) for x in rows):
        raise ProbeError("bad data shape")
    return rows

def strid(value):
    return value if isinstance(value,str) and ID.fullmatch(value) else ""

def label(value):
    # No descriptions, creator fields, links, or contact details in output.
    if not isinstance(value,str):return ""
    value=re.sub(r"https?://\S+|(?:@|t\.me/)\w+|\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b","[ссылка]",value)
    return " ".join(value.split())[:180]

def date(value):
    if not isinstance(value,str): return ""
    try: return dt.datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(dt.timezone.utc).isoformat() if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",value) else ""
    except ValueError:return ""

def normalize(rows, kind, identities):
    inverse={uid:handle for handle,uid in identities.items()}
    out={}
    for x in rows:
        uid=strid(x.get("broadcaster_id") if kind=="clip" else x.get("user_id"))
        handle=inverse.get(uid); ident=x.get("id")
        if not handle or not isinstance(ident,str) or not (CLIP.fullmatch(ident) if kind=="clip" else ID.fullmatch(ident)):continue
        if kind=="vod" and x.get("viewable")!="public":continue
        if kind=="live" and x.get("type")!="live":continue
        title=label(x.get("title"))
        published=date(x.get("started_at") if kind=="live" else x.get("created_at"))
        if not title or not published:continue
        link=("https://www.twitch.tv/"+handle if kind=="live" else "https://www.twitch.tv/videos/"+ident if kind=="vod" else "https://clips.twitch.tv/"+ident)
        out[(kind,ident)]={"kind":kind,"id":ident,"handle":handle,"label":title,"published":published,"url":link,"topic":"Arizona RP" if GAME.search(title) else "unverified"}
    return list(out.values())

class TwitchProbe:
    def __init__(self, client_id, client_secret, request=transport, clock=time.time):
        if not all(isinstance(v,str) and TOKEN.fullmatch(v) for v in (client_id,client_secret)):
            raise ProbeError("invalid app credentials")
        self.cid=client_id;self.secret=client_secret;self.request=request;self.clock=clock
        self.token="";self.validated=0;self.expires=0;self.cooldown=0;self.disabled=False
        self.calls=deque();self.next_allowed=0;self.snapshot=None;self.snapshot_expires=0
    def _call(self,method,endpoint,params,headers):
        now=self.clock()
        if self.disabled or now<self.cooldown:raise ProbeError("provider paused")
        while self.calls and self.calls[0]<=now-86400:self.calls.popleft()
        if len(self.calls)>=2000:raise ProbeError("local daily budget")
        self.calls.append(now)
        code,head,payload=self.request(method,endpoint,params,headers)
        if code==429:
            try: self.cooldown=max(now+60,min(now+86400,int(next(v for k,v in head.items() if k.lower()=="ratelimit-reset"))))
            except (StopIteration,ValueError,TypeError):self.cooldown=now+300
            self.snapshot=None;raise ProbeError("rate limited")
        if code in (401,403):
            self.token="";self.disabled=True;self.snapshot=None;raise ProbeError("authorization rejected")
        if code!=200:raise ProbeError("HTTP "+str(code))
        return payload
    def _auth(self):
        now=self.clock()
        if not self.token or self.expires<=now+120:
            p=self._call("POST",AUTH+"token",{"client_id":self.cid,"client_secret":self.secret,"grant_type":"client_credentials"},{"Content-Type":"application/x-www-form-urlencoded"})
            token=p.get("access_token") if isinstance(p,dict) else None
            try:expires=int(p["expires_in"])
            except (ValueError,TypeError,KeyError):raise ProbeError("invalid token response") from None
            if not isinstance(token,str) or not TOKEN.fullmatch(token) or expires<=120:raise ProbeError("invalid token response")
            self.token=token;self.expires=now+expires;self.validated=0
        if not self.validated or now-self.validated>=3600:
            check=self._call("GET",AUTH+"validate",{},{"Authorization":"OAuth "+self.token})
            if not isinstance(check,dict) or check.get("client_id")!=self.cid or check.get("user_id") or check.get("scopes") not in (None,[]):
                self.disabled=True;self.token="";raise ProbeError("not a matching app token")
            try: remaining=int(check["expires_in"])
            except (ValueError,TypeError,KeyError):raise ProbeError("invalid validation response") from None
            if remaining<=120:raise ProbeError("token expires too soon")
            self.expires=min(self.expires,now+remaining);self.validated=now
    def _get(self,endpoint,params):
        self._auth()
        return check_rows(self._call("GET",API+endpoint,params,{"Client-Id":self.cid,"Authorization":"Bearer "+self.token}))
    def poll(self, include_candidates=False, include_archive=False):
        now=self.clock()
        if now<self.next_allowed:raise ProbeError("minimum 15 minute interval")
        self.next_allowed=now+900
        self.snapshot=None
        wanted=[h for h,(_,active) in SOURCES.items() if active or include_candidates]
        users=self._get("users",{"login":wanted})
        mapping={}
        for user in users:
            login=user.get("login");uid=strid(user.get("id"))
            if isinstance(login,str) and login in wanted and uid:
                if login in mapping or uid in mapping.values():raise ProbeError("ambiguous channel identity")
                mapping[login]=uid
        result=[]
        if mapping:
            result+=normalize(self._get("streams",{"user_id":list(mapping.values()),"first":len(mapping)}),"live",mapping)
        if include_archive:
            begin=dt.datetime.fromtimestamp(now-86400,dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            end=dt.datetime.fromtimestamp(now,dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            for login,uid in mapping.items():
                current={login:uid}
                result+=normalize(self._get("videos",{"user_id":uid,"type":"archive","first":10,"sort":"time"}),"vod",current)
                result+=normalize(self._get("clips",{"broadcaster_id":uid,"started_at":begin,"ended_at":end,"first":10}),"clip",current)
        self.snapshot={"checked":now,"missing":len(wanted)-len(mapping),"resolved":len(mapping),"rows":result}
        self.snapshot_expires=now+TTL
        return self.current()
    def current(self):
        if self.clock()>=self.snapshot_expires:
            self.snapshot=None
        return self.snapshot
