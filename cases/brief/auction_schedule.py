"""Strict labeled auction fields from one public opening post.
Two representations of the same post are not independent. No timezone guess.
Only typed fields/offsets and hashes; never raw body or player identity.
"""
import datetime as dt
import hashlib
import re
H=r"[^\S\r\n]"
ZONE=r"(?:МСК|MSK|UTC|GMT|(?:UTC|GMT)[+-](?:0?[0-9]|1[0-4])(?::[0-5][0-9])?)"
DAY=r"(?:[0-9]{2}\.[0-9]{2}\.20[0-9]{2}|20[0-9]{2}-[0-9]{2}-[0-9]{2})"
TIME=r"(?:[0-9]{2}:[0-9]{2})"
LABELS={
 "auction_start_time_mentioned":r"(?:дата(?: и время)? начала(?: аукциона| торгов)?|начало(?: аукциона| торгов)?|старт(?: аукциона| торгов)?)",
 "auction_end_time_mentioned":r"(?:дата(?: и время)? окончания(?: аукциона| торгов)?|окончание(?: аукциона| торгов)?|конец(?: аукциона| торгов)?|завершение(?: аукциона| торгов)?)",
}
DATE_RE={k:re.compile(rf"^{H}*{label}{H}*[:—-]{H}*(?P<date>{DAY}){H}+(?P<time>{TIME}){H}*(?:\({H}*(?P<zonep>{ZONE}){H}*\)|(?P<zone>{ZONE})){H}*\.?{H}*$",re.I|re.M) for k,label in LABELS.items()}
OBJECT_RE=re.compile(rf"^{H}*(?:(?:номер|ID){H}+(?P<type1>дома|бизнеса|киоска|отеля){H}*[:—-]{H}*|(?P<type2>дом|бизнес|киоск|отель){H}*(?:№|#){H}*)(?P<id>[1-9][0-9]{{0,8}}){H}*\.?{H}*$",re.I|re.M)
ROUND_RE=re.compile(rf"^{H}*(?:раунд|номер раунда){H}*[:—-]{H}*(?P<round>[1-9][0-9]{{0,2}}){H}*\.?{H}*$",re.I|re.M)
OBJECT_TYPES={"дом":"house","дома":"house","бизнес":"business","бизнеса":"business","киоск":"kiosk","киоска":"kiosk","отель":"hotel","отеля":"hotel"}
def _offset(zone):
 z=zone.upper()
 if z in ("МСК","MSK"):return 180
 if z in ("UTC","GMT"):return 0
 m=re.fullmatch(r"(?:UTC|GMT)([+-])([0-9]{1,2})(?::([0-9]{2}))?",z)
 if not m:return None
 n=int(m[2])*60+int(m[3] or 0);n=-n if m[1]=="-" else n
 return n if -720<=n<=840 else None
def _date(m):
 offset=_offset(m["zone"] or m["zonep"])
 if offset is None:return None
 try:
  date=dt.datetime.strptime(m["date"],"%d.%m.%Y" if "." in m["date"] else "%Y-%m-%d").date()
  time=dt.datetime.strptime(m["time"],"%H:%M").time()
  if not 2000<=date.year<=2100:return None
  return dt.datetime.combine(date,time,dt.timezone(dt.timedelta(minutes=offset))).isoformat(timespec="minutes")
 except ValueError:return None
def literals(text):
 if not isinstance(text,str) or not 1<=len(text)<=64000:return {}
 # Reported blocks and quoted markup are not a current opening statement.
 if re.search(r"(?im)\[/?quote(?:=[^\]]*)?\]|^\s*>|\b(?:цитат[ауы]|пример|шаблон|вопрос|сообщил[аи]?|написал[аи]?|сказал[аи]?)[^:\n]{0,80}:",text):return {}
 fields={}
 def add(kind,val,m):
  if val is None:return
  a,b=m.span();fields.setdefault(kind,[]).append((val,a,b,hashlib.sha256(text[a:b].encode()).hexdigest()))
 for kind,pattern in DATE_RE.items():
  expected=re.findall(rf"^{H}*{LABELS[kind]}{H}*[:—-]",text,re.I|re.M)
  matches=[(m,_date(m)) for m in pattern.finditer(text)]
  if len(expected)!=len(matches) or any(v is None for _,v in matches):continue
  for m,v in matches:add(kind,v,m)
 for m in OBJECT_RE.finditer(text):
  add("auction_lot_object_mentioned",OBJECT_TYPES[(m["type1"] or m["type2"]).casefold()]+":"+m["id"],m)
 for m in ROUND_RE.finditer(text):add("auction_round_mentioned",m["round"],m)
 # A field repeated with contradictory values is not recovered by choosing one.
 result={}
 for kind,rows in fields.items():
  if len({x[0] for x in rows})==1:
   value,a,b,h=rows[0];result[(kind,value)]=(a,b,h)
 return result
def paired(a,b):
 x,y=literals(a),literals(b)
 return ({k:x[k] for k in x.keys()&y.keys()},{k:y[k] for k in x.keys()&y.keys()})
def valid_time(value):
 if not isinstance(value,str) or not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}[+-][0-9]{2}:[0-9]{2}",value):return None
 try:return dt.datetime.fromisoformat(value)
 except ValueError:return None
def display(kind,value):
 if kind in LABELS:
  date=valid_time(value)
  if date is not None:return ("начало: " if kind=="auction_start_time_mentioned" else "окончание: ")+date.isoformat(timespec="minutes").replace("T"," ")+" (время указано источником)"
 if kind=="auction_lot_object_mentioned" and isinstance(value,str):
  m=re.fullmatch(r"(house|business|kiosk|hotel):([1-9][0-9]{0,8})",value)
  if m:return "игровой объект: "+{"house":"дом","business":"бизнес","kiosk":"киоск","hotel":"отель"}[m[1]]+" №"+m[2]
 if kind=="auction_round_mentioned" and isinstance(value,str) and re.fullmatch(r"[1-9][0-9]{0,2}",value):return "указан раунд №"+value
 return None
def coherent_terms(terms):
 # Multiple possible starts/ends or a reversed range cannot be a time window.
 times={k:[valid_time(x.get("value")) for x in terms if x.get("kind")==k] for k in LABELS}
 if any(len(x)>1 or any(v is None for v in x) for x in times.values()):return [x for x in terms if x.get("kind") not in LABELS]
 a,b=times.values()
 if a and b and a[0]>=b[0]:return [x for x in terms if x.get("kind") not in LABELS]
 return terms
