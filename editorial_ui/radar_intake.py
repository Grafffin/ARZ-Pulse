"""Read-only early radar admission for current, already collected public posts.
No retrieval, no fuzzy merges, no raw body in output, no mutation or models.
Topic terms only produce research pointers. Scope unknown unless separately proven.
"""
import collections
import hashlib
import json
import re
from .radar_citations import CitationLookup
from .radar_reference_activity import activity,case_activity
from .radar_missing_refs import missing_refs
from .radar_topic_activity import topic_activity
from .radar_source_health import read_source_health
from .radar_topic_comparison import window_summary,compare_windows
PATTERNS={
 "moderation":re.compile(r"(?i)(?<!\w)(?:бан(?:а|ом|ы)?|забан[а-яё]*|заблокир[а-яё]*|блокиров[а-яё]*|блокнул[аи]?|разбан[а-яё]*|жалоб[а-яё]*|апелляци[а-яё]*)(?!\w)"),
 "outage":re.compile(r"(?i)(?<!\w)(?:сбой|откат|краш[а-яё]*|фриз[а-яё]*|дюп[а-яё]*|уязвим[а-яё]*|лаг(?:и|ает|ают|ал|ало|ать|ов)?|(?:сервер[ыа]?|серваки?)\s+(?:упал[аи]?|легл[аи]|лежит|лежат|не\s+работает|не\s+работают)|не\s+работает|техработ[а-яё]*)(?!\w)"),
 "auction":re.compile(r"(?i)(?<!\w)(?:аукцион[а-яё]*|аук(?:а|и|ов)?|переторж[а-яё]*|победител[а-яё]*\s+торгов)(?!\w)"),
 "update":re.compile(r"(?i)(?<!\w)(?:обновлен[а-яё]*|патч[а-яё]*|ивент[а-яё]*|промокод[а-яё]*|промик[а-яё]*|лихорадк[а-яё]*|релиз[а-яё]*|фикс(?:ы|а|ов)?|нерф[а-яё]*|баф[а-яё]*|апнул[аи]?|бонус[а-яё]*|(?:старт|начало|конец|окончание)\s+сезона|боев[а-яё]*\s+пропуск[а-яё]*)(?!\w)"),
 "economy":re.compile(r"(?i)(?<!\w)(?:цен[аыу]|рынок|инфляци[а-яё]*|крафт[а-яё]*)(?!\w)"),
 "community":re.compile(r"(?i)(?<!\w)(?:турнир[а-яё]*|RP[- ]суд[а-яё]*|выборы|(?:финал|итоги)\s+матча|территори[яию]\s+(?:перешла|захвачен[ао]))(?!\w)"),
}
ADS=re.compile(r"(?i)(?<!\w)(?:куплю|продам|скупаю|подпишись|вступай)(?!\w)")
PROMOTION_PREFIX=re.compile(r"(?i)^\s*(?:куплю|продам|скупаю|продаю|покупаю|обменяю|подпишись|вступай)(?!\w)")
ROUTINE_MARKET_PREFIX=re.compile(r"(?i)^\s*(?:скупка|продажа|покупка)(?!\w)")
GUIDE_PREFIX=re.compile(r"(?i)^\s*(?:шаблон|гайд|памятка|инструкция)(?:\s*[:—-]|\s+как\b)")
UNCERTAIN=re.compile(r"(?i)(?<!\w)(?:шутка|пранк|кто знает|правда ли|слух|не подтвержд[её]н[ао]?|возможно)(?!\w)")
ATTENTION_ORDER={"explicit_reference":0,"short_watch":1,"topic_watch":2,"question_or_uncertain":3}
HANDLE=re.compile(r"[A-Za-z][A-Za-z0-9_]{3,31}")
MAX_ROWS=1000
def _empty(now,reason,window):
 return dict(schema="observed_radar_intake.v1",as_of=now,available=False,reason=reason,eligible_sources=0,examined=0,short_leads=0,lead_count=0,legacy_current_groups=0,legacy_stale_groups=0,copy_count_sample=0,attention_counts={},reference_activity=activity([],now,window,limited=False),missing_exact_refs=missing_refs([],now,window,limited=False),topic_activity=topic_activity([],now,window,available=False,limited=False),case_reference_activity=case_activity([],now,window,available=False,limited=False),notice_reference_activity=dict(available=False,rows=[],representatives=[],exact_pointer_messages=None,distinct_current_notices=None,coverage_complete=False),rows=[],sample_complete=False,publication_ready=False,proof_count=None,main_stream_writes=0)
def public_peer_selection(app,c):
 """One current exact public handle per peer; expose a sentinel for source cap."""
 by_peer=collections.defaultdict(list)
 handles=app.editorial_observed_tg_handles(c,513)
 for handle in handles[:512]:
  if not isinstance(handle,str) or not HANDLE.fullmatch(handle):continue
  p=app.editorial_tg_public_peer(c,handle)
  if type(p) is int:by_peer[p].append(handle)
 peers={p:sorted(set(h))[0] for p,h in by_peer.items() if len(set(h))==1}
 return peers,len(handles)>512,sum(len(set(h))>1 for h in by_peer.values())
def unique_public_peers(app,c):
 peers,capped,_=public_peer_selection(app,c)
 return {} if capped else peers

def _scan_window(app,c,peers,now,window,limit):
 marks=",".join("?" for _ in peers)
 rows=c.execute(f"""SELECT m.chat,m.id,m.ts,substr(coalesce(m.text,''),1,16001),m.media,l.revision,l.deleted,l.edit_ts
 FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
 WHERE m.chat IN ({marks}) AND m.ts>? AND m.ts<=?
 ORDER BY m.ts DESC,m.chat,m.id LIMIT ?""",(*sorted(peers),now-window,now,limit+1)).fetchall()
 bounded=len(rows)>limit;rows=rows[:limit];counts=collections.Counter();records=[];lookup=CitationLookup(app,c,now);temporal=collections.Counter();content_gaps=0;valid_texts=0
 diagnostics=collections.Counter()
 for peer,mid,ts,body,media,rev,deleted,edit in rows:
  if type(mid) is not int or not 1<=mid<=2**31-1 or type(ts) is not int or not now-window<ts<=now:diagnostics["invalid_message"]+=1;content_gaps+=1;continue
  if deleted==1:diagnostics["withdrawn"]+=1;temporal["withdrawn_current"]+=1;continue
  if type(rev) is not int or not 1<=rev<=2**31-1 or deleted!=0 or type(edit) is not int or edit<0:diagnostics["no_current_revision"]+=1;temporal["revision_unknown"]+=1;continue
  if edit>now:diagnostics["no_current_revision"]+=1;temporal["edit_after_window"]+=1;continue
  if not isinstance(body,str) or not body.strip() or len(body)>16000:diagnostics["unsupported_or_truncated_text"]+=1;content_gaps+=1;continue
  exclusion="edit_timestamp_unknown" if rev>1 and (edit==0 or edit<ts) else None
  if exclusion:temporal[exclusion]+=1
  else:valid_texts+=1
  normalized=" ".join(body.casefold().split())
  categories=sorted(k for k,pat in PATTERNS.items() if pat.search(normalized))
  citations=lookup.extract(body) if "https://" in body else []
  if citations and not categories:categories=["source_reference"]
  if not categories:continue
  if not citations and (PROMOTION_PREFIX.search(normalized) or categories==["economy"] and (ADS.search(normalized) or ROUTINE_MARKET_PREFIX.search(normalized))):diagnostics["routine_trade"]+=1;continue
  if not citations and GUIDE_PREFIX.search(normalized):diagnostics["informational_guide_not_event"]+=1;continue
  # Treat a direct citation as an actionable pointer, a short term as an
  # early watch, and a question/uncertain statement as low-context research.
  # These labels are not confidence, authority or verified news.
  attention="explicit_reference" if citations else "question_or_uncertain" if "?" in normalized or UNCERTAIN.search(normalized) else "short_watch" if len(normalized)<20 else "topic_watch"
  digest=hashlib.sha256(normalized.encode()).hexdigest()
  url=f"https://t.me/{peers[peer]}/{mid}"
  try:
   if app.editorial_tg_url(url)!=(peers[peer].lower(),mid):raise ValueError("url")
  except ValueError:diagnostics["invalid_url"]+=1;content_gaps+=1;continue
  counts[digest]+=1
  # Scope remains unknown; identical phrases are propagation only. No raw text,
  # no channel title/person inference, no claim of independent witnesses.
  records.append(dict(url=url,revision=rev,source_date=ts,categories=categories,short=len(normalized)<20,media_present=bool(media),citations=citations,attention=attention,hash=digest,comparison_exclusion=exclusion))
 return records,counts,diagnostics,dict(inspected=len(rows),limited=bounded or lookup.truncated,examined_limit_reached=bounded,citation_scan_truncated=lookup.truncated,valid_texts=valid_texts,temporal_exclusions=dict(temporal),content_gaps=content_gaps)

def read_radar_intake(app,c,now,*,window=900,limit=MAX_ROWS,compare=False):
 if not c.in_transaction or c.execute("PRAGMA query_only").fetchone()[0]!=1:raise ValueError("read_only_snapshot")
 if type(now) is not int or not 1<=now<=4102444800 or window not in (900,3600,86400) or type(limit) is not int or not 1<=limit<=MAX_ROWS or type(compare) is not bool:raise ValueError("bounded_radar_intake")
 peers,capped,ambiguous=public_peer_selection(app,c)
 selection_limited=capped or ambiguous>0
 if not peers:
  out=_empty(now,"no_current_public_sources",window)
  out["source_selection_limited"]=selection_limited;out["source_selection_cap"]=capped;out["ambiguous_peer_count"]=ambiguous
  if compare:
   out["collector_health"]=read_source_health(c,peers,now,selection_limited=selection_limited)
   out["topic_comparison"]=compare_windows(None,None,out["collector_health"],available=False,window=window,now=now,selection_limited=selection_limited)
  return out
 records,counts,diagnostics,meta=_scan_window(app,c,peers,now,window,limit)
 bounded=meta["examined_limit_reached"];citation_truncated=meta["citation_scan_truncated"]
 comp=None;health=None
 if compare:
  health=read_source_health(c,peers,now,selection_limited=selection_limited)
  previous,_,_,prev_meta=_scan_window(app,c,peers,now-window,window,limit)
  comp=compare_windows(window_summary(records,now,window,meta),window_summary(previous,now-window,window,prev_meta),
                       health,available=True,window=window,now=now,selection_limited=selection_limited)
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
 topics=topic_activity(records,now,window,available=True,limited=bounded or citation_truncated or selection_limited)
 case_refs=case_activity(records,now,window,available=True,limited=bounded or citation_truncated or selection_limited)
 # Separate notice pointers from legacy rank/H metrics. Count distinct
 # source posts and exact case versions, not distinct witnesses or events.
 notice_rows=[];notice_versions=set();notice_messages=set()
 for x in records:
  if x.get("comparison_exclusion") is not None:continue
  for ref in x["citations"]:
   if ref["relationship"]!="exact_official_notice_reference" or ref["target_url"]==x["url"]:continue
   key,rev=ref["case_key"],ref["case_revision"]
   notice_messages.add(x["url"]);notice_versions.add((key,rev))
   notice_rows.append(dict(source_url=x["url"],source_revision=x["revision"],source_date=x["source_date"],target_url=ref["target_url"],case_key=key,case_revision=rev,independent_confirmation=False))
 # Most recent exact pointers, not independent confirmations.
 notice_rows.sort(key=lambda r:(-r["source_date"],r["source_url"],r["target_url"]))
 representatives={}
 for row in notice_rows:representatives.setdefault((row["case_key"],row["case_revision"]),row)
 notice_activity=dict(available=True,rows=notice_rows[:40],representatives=list(representatives.values())[:12],exact_pointer_messages=len(notice_messages),distinct_current_notices=len(notice_versions),display_limited=len(notice_rows)>40,scan_limited=bounded or citation_truncated or selection_limited,coverage_complete=False,independent_confirmation=False)
 for x in records:
  x["same_text_sample_count"]=counts[x.pop("hash")]
  x.pop("comparison_exclusion",None)
  x.update(scope=None,claim_verified=False,independent_confirmation=False)
 # Exact pointers first, short early watches next, uncertainty last.
 # Do not present this as editorial importance or probability.
 records.sort(key=lambda x:(ATTENTION_ORDER[x["attention"]],-x["source_date"],x["url"]))
 reference_activity=activity(records,now,window,limited=bounded or citation_truncated or selection_limited)
 return dict(schema="observed_radar_intake.v1",as_of=now,available=True,reason=None,window_seconds=window,eligible_sources=len(peers),examined=meta["inspected"],short_leads=sum(x["short"] for x in records),lead_count=len(records),legacy_current_groups=groups_current,legacy_stale_groups=groups_stale,legacy_group_scan_truncated=group_truncated,copy_count_sample=sum(max(0,n-1) for n in counts.values()),attention_counts=dict(sorted(collections.Counter(x["attention"] for x in records).items())),reference_activity=reference_activity,missing_exact_refs=missing_refs(records,now,window,limited=bounded or citation_truncated or selection_limited),topic_activity=topics,case_reference_activity=case_refs,notice_reference_activity=notice_activity,rows=records[:100],citation_scan_truncated=citation_truncated,source_selection_limited=selection_limited,source_selection_cap=capped,ambiguous_peer_count=ambiguous,collector_health=health,topic_comparison=comp,sample_complete=False,examined_limit_reached=bounded,diagnostics=dict(diagnostics),publication_ready=False,proof_count=None,main_stream_writes=0)
