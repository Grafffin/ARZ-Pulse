"""Exact citations from already present public post body to current local cases.
No fetch, merge, automatic write, name comparison or authority inference.
"""
import json,re,sqlite3
from urllib.parse import urlsplit
THREAD=re.compile(r"[1-9][0-9]{0,19}")
HELP=re.compile(r"https://chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/([0-9]{6,20})-[A-Za-z0-9_-]+")
class CitationLookup:
 def __init__(self,app,c,now=None):
  self.app=app;self.c=c;self.now=now;self.cache={};self.states={};self.post_cache={};self.post_states={};self.notice_cache={};self.notice_source=None;self.notice_differences=None;self.truncated=False
 def _current(self,eid):
  if eid in self.cache:return self.cache[eid]
  if len(self.cache)>=80:self.truncated=True;return None
  c=self.c;row=c.execute("SELECT revision,kind,verification FROM editorial_events WHERE event_id=?",(eid,)).fetchone();data=None
  state="local_case_absent" if row is None else "current_case_unavailable"
  if row and row[1] in ("complaint","auction","official_update") and row[2]!="unavailable" and not c.execute("SELECT 1 FROM editorial_review WHERE event_id=? AND state='dismissed'",(eid,)).fetchone():
   try:
    _,_,_,_,raw=self.app.editorial_current_for_relation(c,eid,row[0]);evidence=json.loads(raw)
    if not isinstance(evidence,list) or not 1<=len(evidence)<=30:raise ValueError("bounded_case_sources")
    urls=set()
    for x in evidence:
     if not c.execute("""SELECT 1 FROM external_entries e JOIN external_refs r ON r.provider=e.provider AND r.remote_id=e.remote_id
       JOIN external_sources s ON s.id=r.source_id AND s.enabled=1 AND s.provider=e.provider
       WHERE e.provider=? AND e.remote_id=? AND e.url=? AND e.revision=? LIMIT 1""",(x["provider"],x["id"],x["url"],x["revision"])).fetchone():raise ValueError("not_current_source")
     for q in (x.get("url"),x.get("reply_url")):
      if isinstance(q,str):urls.add(q)
    data=dict(revision=row[0],kind=row[1],verification=row[2],urls=urls,listing_revisions={x["revision"] for x in evidence if x["provider"] in ("forum_thread","forum_candidate")});state="current_case_available"
   except (ValueError,TypeError,KeyError,sqlite3.Error):pass
  self.cache[eid]=data;self.states[eid]=state
  return data
 def _current_complaint_post(self,eid,url,data):
  # A current typed original/reply in the exact current listing revision is
  # stronger than a thread-only pointer. Do not recover a post by fuzzy match.
  if type(self.now) is not int or data["kind"]!="complaint":return False
  if eid not in self.post_cache:
   if len(self.post_cache)>=12:self.truncated=True;self.post_states[eid]="lookup_limit";return False
   seen=set();state="post_lookup_unavailable"
   try:
    case=self.app.forum_case_timeline(self.c,eid,self.now)
    tid=eid[6:]
    if case and case.get("source_revision") in data["listing_revisions"]:
     state="lookup_limit" if case.get("truncated") or len(case.get("posts",[]))>50 else "post_not_in_current_evidence"
     if state=="lookup_limit":self.truncated=True
     for p in case.get("posts",[])[:50]:
      u=p.get("url");token=p.get("source_token");date=p.get("source_date")
      if isinstance(u,str) and re.fullmatch(r"https://forum\.arizona-rp\.com/threads/"+tid+r"/post-[1-9][0-9]{0,19}",u) and p.get("observed_current_revision") is True and p.get("role") in ("original_statement","reply_statement") and isinstance(token,str) and re.fullmatch(r"[a-f0-9]{64}",token) and isinstance(date,str) and self.app.editorial_packet_date(date,self.now):seen.add(u)
   except (ValueError,TypeError,KeyError,AttributeError,sqlite3.Error):pass
   self.post_cache[eid]=seen;self.post_states[eid]=state
  return url in self.post_cache[eid]
 def _current_notice(self,url):
  if url in self.notice_cache:return self.notice_cache[url]
  if len(self.notice_cache)>=12:self.truncated=True;return None
  # The exact native ID resolves only through the current official source
  # identity and lifecycle. No lookup by title, matching wording or server.
  data=None
  if type(self.now) is int and hasattr(self.app,"_model_official_peer"):
   try:
    from cases.brief.official_notice import _read_notice_observation
    from editorial_ui.official_notice import current_source,notice_key
    # The lookup instance lives only inside one query-only snapshot/window.
    # Resolve peer proof once, then exact native IDs; do not rebuild each
    # detail card or look up unrelated forms while scanning citations.
    if self.notice_source is None:self.notice_source=current_source(self.app,self.c,self.now)
    peer,proof,reason=self.notice_source
    key=notice_key(peer,int(url.rsplit("/",1)[1])) if not reason else None
    observation=_read_notice_observation(self.app,self.c,key,None,self.now,peer) if key else None
    if observation and observation["url"]==url:
     data=dict(case_key=key,case_revision=observation["revision"])
    elif key:
     # F06 is an observed pair, not a direct announcement. Only an exact
     # native description pointer can justify the extra bounded scan, shared
     # by all citations on this held snapshot. No pre-description link is
     # promoted just because it is one member of a pair.
     if self.notice_differences is None:
      mid=int(url.rsplit("/",1)[1])
      probe=self.c.execute("SELECT substr(coalesce(text,''),1,16001) FROM messages WHERE chat=? AND id=?",(peer,mid)).fetchone()
      if probe and isinstance(probe[0],str) and "описание предмета" in probe[0]:
       from editorial_ui.official_notice import MAX_SCAN
       from editorial_ui.notice_item_differences import find_differences
       rows=self.c.execute("""WITH recent AS MATERIALIZED (
           SELECT chat,id,ts,substr(coalesce(text,''),1,16001) AS body
           FROM messages WHERE chat=? ORDER BY id DESC LIMIT ?
         ) SELECT m.id,m.ts,m.body,l.revision,l.deleted,l.edit_ts
           FROM recent m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
           ORDER BY m.id DESC""",(peer,MAX_SCAN+1)).fetchall()
       self.notice_differences=find_differences(self.app,peer,self.now,rows[:MAX_SCAN],limited=len(rows)>MAX_SCAN)
       self.truncated=self.truncated or len(rows)>MAX_SCAN
     if self.notice_differences is not None:
      pair=self.notice_differences.get(key)
      if pair and pair["observations"][1]["url"]==url:
       data=dict(case_key=key,case_revision=pair["observations"][1]["revision"])
   except (sqlite3.Error,ValueError,TypeError,KeyError,AttributeError):pass
  self.notice_cache[url]=data
  return data
 def extract(self,body):
  if not isinstance(body,str) or len(body)>16000:return []
  results=[]
  for tid,pid in sorted(self.app.editorial_forum_references(body),key=lambda q:(q[0] or "",q[1] or "")):
   if tid is None:
    if isinstance(pid,str) and THREAD.fullmatch(pid):results.append(dict(target_url="https://forum.arizona-rp.com/posts/"+pid+"/",relationship="unresolved_post",resolution="post_thread_unknown",case_key=None,case_revision=None,independent_confirmation=False))
    continue
   if not isinstance(tid,str) or not THREAD.fullmatch(tid) or pid is not None and (not isinstance(pid,str) or not THREAD.fullmatch(pid)):continue
   root="https://forum.arizona-rp.com/threads/"+tid+"/";url=root+"post-"+pid if pid else root
   eid="forum:"+tid;data=self._current(eid)
   rel="same_known_post" if data and pid and (url in data["urls"] or self._current_complaint_post(eid,url,data)) else "same_thread_reference" if data else "current_case_missing"
   resolution=("exact_current" if rel=="same_known_post" else "known_thread_only" if data and not pid else self.post_states.get(eid,"post_not_in_current_evidence") if data else self.states.get(eid,"lookup_limit"))
   results.append(dict(target_url=url,relationship=rel,resolution=resolution,case_key=eid if data else None,case_revision=data["revision"] if data else None,case_conflict=data["verification"]=="conflict" if data else None,independent_confirmation=False))
  for provider,url in self.app.official_direct_reference(body):
   m=HELP.fullmatch(url)
   if provider=="official_help" and m:
    eid="official:"+m[1];data=self._current(eid)
    known=data and url in data["urls"]
    results.append(dict(target_url=url,relationship="exact_official_card_reference" if known else "current_case_missing",resolution="exact_current" if known else "article_url_not_in_current_evidence" if data else self.states.get(eid,"lookup_limit"),case_key=eid if known else None,case_revision=data["revision"] if known else None,case_conflict=data["verification"]=="conflict" if known else None,independent_confirmation=False))
   elif provider=="official_tg" and re.fullmatch(r"https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}",url):
    # An exact current notice is an actionable pointer, but never a
    # confirmation, event merge or identity match. Unsupported posts remain
    # ordinary source links, not a missing or invented notice case.
    notice=self._current_notice(url)
    if notice:results.append(dict(target_url=url,relationship="exact_official_notice_reference",resolution="exact_current_notice",case_conflict=False,independent_confirmation=False,**notice))
    else:results.append(dict(target_url=url,relationship="official_post_pointer",resolution="official_post_body_unchecked",case_key=None,case_revision=None,independent_confirmation=False))
  order={"same_known_post":0,"exact_official_card_reference":0,"exact_official_notice_reference":0,"same_thread_reference":1,"official_post_pointer":2,"current_case_missing":3,"unresolved_post":4}
  found={}
  for r in results:
   key=r["target_url"]
   if key not in found or order[r["relationship"]]<order[found[key]["relationship"]]:found[key]=r
  if len(found)>3:self.truncated=True
  return sorted(found.values(),key=lambda x:(order[x["relationship"]],x["target_url"]))[:3]
