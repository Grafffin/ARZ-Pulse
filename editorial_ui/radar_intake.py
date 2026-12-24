"""Read-only early radar admission for current, already collected public posts.
No retrieval, no fuzzy merges, no raw body in output, no mutation or models.
Topic terms only produce research pointers. Scope unknown unless separately proven.
"""
import collections
import hashlib
import json
import re
from .radar_citations import CitationLookup
PATTERNS={
 "moderation":re.compile(r"(?i)(?<!\w)(?:бан(?:а|ом)?|забан[а-яё]*|блокиров[а-яё]*|разбан[а-яё]*|жалоб[а-яё]*|апелляци[а-яё]*)(?!\w)"),
 "outage":re.compile(r"(?i)(?<!\w)(?:сбой|откат|краш[а-яё]*|фриз[а-яё]*|сервер\s+(?:упал|не\s+работает)|не\s+работает|техработ[а-яё]*)(?!\w)"),
 "auction":re.compile(r"(?i)(?<!\w)(?:аукцион[а-яё]*|переторж[а-яё]*|победител[а-яё]*\s+торгов)(?!\w)"),
 "update":re.compile(r"(?i)(?<!\w)(?:обновлен[а-яё]*|патч[а-яё]*|ивент[а-яё]*|промокод[а-яё]*|лихорадк[а-яё]*|релиз[а-яё]*)(?!\w)"),
 "economy":re.compile(r"(?i)(?<!\w)(?:цен[аыу]|рынок|инфляци[а-яё]*|крафт[а-яё]*)(?!\w)"),
}
ADS=re.compile(r"(?i)(?<!\w)(?:куплю|продам|скупаю|подпишись|вступай)(?!\w)")
HANDLE=re.compile(r"[A-Za-z][A-Za-z0-9_]{3,31}")
MAX_ROWS=1000
def _empty(now,reason):
 return dict(schema="observed_radar_intake.v1",as_of=now,available=False,reason=reason,eligible_sources=0,examined=0,short_leads=0,lead_count=0,legacy_current_groups=0,legacy_stale_groups=0,copy_count_sample=0,rows=[],sample_complete=False,publication_ready=False,proof_count=None,main_stream_writes=0)
def read_radar_intake(app,c,now,*,window=900,limit=MAX_ROWS):
 if not c.in_transaction or c.execute("PRAGMA query_only").fetchone()[0]!=1:raise ValueError("read_only_snapshot")
 if type(now) is not int or not 1<=now<=4102444800 or window not in (900,3600,86400) or type(limit) is not int or not 1<=limit<=MAX_ROWS:raise ValueError("bounded_radar_intake")
 by_peer=collections.defaultdict(list)
 for handle in app.editorial_observed_tg_handles(c,512):
  if not isinstance(handle,str) or not HANDLE.fullmatch(handle):continue
  p=app.editorial_tg_public_peer(c,handle)
  if type(p) is int:by_peer[p].append(handle)
 # In an ambiguous alias case don't generate a potentially wrong public URL.
 peers={p:sorted(set(h))[0] for p,h in by_peer.items() if len(set(h))==1}
 if not peers:return _empty(now,"no_current_public_sources")
 marks=",".join("?" for _ in peers)
 rows=c.execute(f"""SELECT m.chat,m.id,m.ts,substr(coalesce(m.text,''),1,16001),m.media,l.revision,l.deleted,l.edit_ts
 FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
 WHERE m.chat IN ({marks}) AND m.ts>? AND m.ts<=?
 ORDER BY m.ts DESC,m.chat,m.id LIMIT ?""",(*sorted(peers),now-window,now,limit+1)).fetchall()
 bounded=len(rows)>limit;rows=rows[:limit];counts=collections.Counter();records=[];lookup=CitationLookup(app,c)
 diagnostics=collections.Counter()
 for peer,mid,ts,body,media,rev,deleted,edit in rows:
  if type(mid) is not int or not 1<=mid<=2**31-1 or type(ts) is not int or not now-window<ts<=now:diagnostics["invalid_message"]+=1;continue
  if deleted==1:diagnostics["withdrawn"]+=1;continue
  if type(rev) is not int or rev<1 or type(edit) is not int or edit>now or edit<0:diagnostics["no_current_revision"]+=1;continue
  if not isinstance(body,str) or not body.strip() or len(body)>16000:diagnostics["unsupported_or_truncated_text"]+=1;continue
  normalized=" ".join(body.casefold().split())
  categories=sorted(k for k,pat in PATTERNS.items() if pat.search(normalized))
  citations=lookup.extract(body) if "https://" in body else []
  if citations and not categories:categories=["source_reference"]
  if not categories:continue
  if not citations and ADS.search(normalized) and categories==["economy"]:diagnostics["routine_trade"]+=1;continue
  digest=hashlib.sha256(normalized.encode()).hexdigest()
  url=f"https://t.me/{peers[peer]}/{mid}"
  try:
   if app.editorial_tg_url(url)!=(peers[peer].lower(),mid):raise ValueError("url")
  except ValueError:diagnostics["invalid_url"]+=1;continue
  counts[digest]+=1
  # Scope remains unknown; identical phrases are propagation only. No raw text,
  # no channel title/person inference, no claim of independent witnesses.
  records.append(dict(url=url,revision=rev,source_date=ts,categories=categories,short=len(normalized)<20,media_present=bool(media),citations=citations,hash=digest))
 # Recheck legacy group membership against current revision/all members, not cached summaries.
 groups_current=groups_stale=0;group_truncated=False
 if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='radar_events'").fetchone():
  gs=c.execute("SELECT members,updated FROM radar_events WHERE updated>? AND updated<=? ORDER BY updated DESC,key LIMIT 51",(now-86400,now)).fetchall()
  group_truncated=len(gs)>50;membership_checks=0
  for raw,updated in gs[:50]:
   try:members=json.loads(raw)
   except (ValueError,TypeError):groups_stale+=1;continue
   if not isinstance(members,list) or not 1<=len(members)<=800 or not all(isinstance(x,list) and len(x)==2 and type(x[0]) is int and type(x[1]) is int and x[0] in peers for x in members) or len({tuple(x) for x in members})!=len(members):groups_stale+=1;continue
   if membership_checks+len(members)>2000:group_truncated=True;break
   membership_checks+=len(members)
   valid=True
   for peer,mid in members:
    current=c.execute("SELECT l.revision,l.edit_ts,l.deleted,m.ts FROM messages m JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id WHERE m.chat=? AND m.id=?",(peer,mid)).fetchone()
    if not current or type(current[0]) is not int or current[0]<1 or type(current[1]) is not int or current[1]>updated or (current[0]>1 and current[1]==0) or current[2]!=0 or current[3]>updated:valid=False;break
   if valid:groups_current+=1
   else:groups_stale+=1
 for x in records:
  x["same_text_sample_count"]=counts[x.pop("hash")]
  x.update(scope=None,claim_verified=False,independent_confirmation=False)
 # 15m activity and short leads first, then recency; no fake importance score.
 records.sort(key=lambda x:(not x["short"],-x["source_date"],x["url"]))
 return dict(schema="observed_radar_intake.v1",as_of=now,available=True,reason=None,window_seconds=window,eligible_sources=len(peers),examined=len(rows),short_leads=sum(x["short"] for x in records),lead_count=len(records),legacy_current_groups=groups_current,legacy_stale_groups=groups_stale,legacy_group_scan_truncated=group_truncated,copy_count_sample=sum(max(0,n-1) for n in counts.values()),rows=records[:100],citation_scan_truncated=lookup.truncated,sample_complete=False,examined_limit_reached=bounded,diagnostics=dict(diagnostics),publication_ready=False,proof_count=None,main_stream_writes=0)
