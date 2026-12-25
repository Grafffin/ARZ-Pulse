"""E1 rehearsal: unified read-only research cards over the existing ingest.

Caller supplies the trusted app module and a query-only current SQLite snapshot.
No HTTP endpoint, model, storage migration, publication or source discovery.
Do not call with a production connection until integration is separately approved.
"""
from __future__ import annotations
import datetime as dt
import hashlib
import json
import re
from collections import defaultdict

FORUM=re.compile(r"https://forum\.arizona-rp\.com/threads/([1-9][0-9]{0,19})/post-([1-9][0-9]{0,19})")
HELP=re.compile(r"https://chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/([0-9]{6,20})-[A-Za-z0-9_-]+")
TG=re.compile(r"https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}")
TOKEN=re.compile(r"[0-9a-f]{64}")
REF=re.compile(r"[0-9a-f]{24}")
MAX_AGE=7*86400

def _digest(x):
    return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def _require_snapshot(c,now):
    if type(now) is not int or not 0<now<4102444800:
        raise ValueError("invalid_time")
    if not c.in_transaction or c.execute("PRAGMA query_only").fetchone()[0]!=1:
        raise ValueError("read_only_transaction_required")

def _fact(ref,section,text,url,token,date,date_kind):
    public_reward=(section in ("notice_reward_observation","notice_reward_observation_pointer","notice_fix_test","notice_fix_test_pointer","notice_speed_report","notice_speed_report_pointer")
                   and isinstance(url,str) and re.fullmatch(r"https://t\.me/[a-z][a-z0-9_]{3,31}/[1-9][0-9]{0,9}",url))
    if not isinstance(url,str) or not (any(p.fullmatch(url) for p in (FORUM,HELP,TG)) or public_reward):
        raise ValueError("invalid_source")
    if not isinstance(token,str) or not TOKEN.fullmatch(token) or not isinstance(ref,str) or not REF.fullmatch(ref):
        raise ValueError("invalid_evidence")
    if not isinstance(text,str) or not 0<len(text)<=1200:
        raise ValueError("invalid_fact")
    return dict(ref=ref,section=section,attributed_text=text,source_url=url,
                source_token=token,source_date=date,date_kind=date_kind,
                status="source_statement_only")

def _chronology_key(entry):
    (url,token,date,kind),_=entry
    observed=dt.datetime.fromisoformat(date.replace("Z","+00:00"))
    # Unknown timezone/day-only dates are not sorted as if exact UTC.
    return (kind,observed.tzinfo is None,observed.timestamp() if observed.tzinfo else observed.date().toordinal(),url,token)

def _card(key,revision,kind,facts,missing,conflicts,now,scope=(),pointers=()):
    if len(facts)>100 or len({x["ref"] for x in facts})!=len(facts):
        raise ValueError("duplicate_or_oversize_facts")
    if not facts:return None
    chronological=defaultdict(list)
    for f in facts:
        chronological[(f["source_url"],f["source_token"],str(f["source_date"]),f["date_kind"])].append(f["ref"])
    timeline=[dict(source_url=u,source_token=t,source_date=d,date_kind=k,refs=sorted(refs))
              for (u,t,d,k),refs in sorted(chronological.items(),key=_chronology_key)]
    # Dates of effect and dates of statements are deliberately distinct.
    card=dict(schema="observed_research_card.v1",key=key,revision=revision,kind=kind,
              state="conflict_review" if conflicts else "research_only",facts=facts,video_pointers=list(pointers),
              timeline=timeline,missing=sorted(set(missing)),conflicts=conflicts,
              server_source_labels=sorted(set(scope)),server_verified=False,
              authority_verified=False,independent_confirmation=False,
              publication_ready=False,model_used=False,as_of=now)
    card["digest"]=_digest(card)
    return card

def _pointers(rows,source_urls):
    result=[]
    for row in rows[:20]:
        url=row.get("url")
        if not isinstance(url,str) or not re.fullmatch(r"https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}",url):continue
        if row.get("kind") not in ("same_thread_reference","same_known_post","official_source_pointer"):continue
        targets=[]
        if row["kind"]=="same_known_post":
            targets=[u for u in source_urls if FORUM.fullmatch(u) and FORUM.fullmatch(u)[2] in row.get("known_post_ids",[])]
            if not targets:continue
        if row["kind"]=="official_source_pointer":
            targets=sorted(set(row.get("targets",[]))&set(source_urls))
            if not targets:continue
        result.append(dict(url=url,source_revision=row["revision"],checked_at=row["checked"],
                           relationship=row["kind"],targets=sorted(targets),
                           content_verified=False,independent_confirmation=False,
                           merge_allowed=False,reason="source_scope_and_content_unverified"))
    return result

def read_event_card(app,c,event_id,revision,now):
    """Build a case-local card only from current typed source observations."""
    _require_snapshot(c,now)
    if not isinstance(event_id,str) or not re.fullmatch(r"(?:forum:[1-9][0-9]{0,19}|official:[0-9]{6,20})",event_id):
        return None
    if type(revision) is not int or revision<1:raise ValueError("invalid_revision")
    row=c.execute("SELECT kind,revision,verification FROM editorial_events WHERE event_id=?",(event_id,)).fetchone()
    if not row or row[1]!=revision or row[2] in ("unavailable","conflict"):return None
    if c.execute("SELECT 1 FROM editorial_dirty WHERE event_id=?",(event_id,)).fetchone():return None
    if c.execute("SELECT 1 FROM editorial_review WHERE event_id=? AND state='dismissed'",(event_id,)).fetchone():return None
    kind=row[0]
    brief=dict(kind=kind,verification=row[2])
    scopes=[]
    if event_id.startswith("forum:"):
        tid=event_id.split(":")[1]
        if c.execute("SELECT 1 FROM forum_listing_versions WHERE thread_id=? AND pending_since>0",(tid,)).fetchone():return None
        # Only source-config labels, not an attribution of a player's identity.
        for (sid,) in c.execute("""SELECT DISTINCT r.source_id FROM external_refs r
          JOIN external_sources s ON s.id=r.source_id AND s.enabled=1
          WHERE ((r.provider='forum_thread' OR r.provider='forum_candidate') AND r.remote_id=?) OR
          (r.provider='forum_result' AND EXISTS(SELECT 1 FROM auction_checks a WHERE a.post_id=r.remote_id AND a.thread_id=? AND a.source_id=r.source_id))""",(tid,tid)):
            label=app.EXT_FORUM_CONFIG.get(sid,{}).get("server")
            if isinstance(label,str) and 0<len(label)<=64:scopes.append(label)
        if kind=="complaint":
            case=app.forum_case_timeline(c,event_id,now)
            brief["forum_editorial_packet"]=app.forum_case_editorial_packet(case,now)
        elif kind=="auction":
            brief["auction_editorial_packet"]=app.auction_editorial_packet(c,event_id,now)
        else:return None
    elif kind=="official_update":
        brief["official_help_packet"]=app.official_help_packet(c,event_id,now)
    else:return None
    outline=app.editorial_source_draft(brief,now)
    if not outline:return None
    facts=[]
    for x in outline["facts"]:
        date=x["source_date"]
        if not isinstance(date,str) or not app.editorial_packet_date(date,now):
            return None
        url=x["source_url"]
        if event_id.startswith("forum:") and (not FORUM.fullmatch(url) or FORUM.fullmatch(url)[1]!=tid):
            return None
        if kind=="official_update" and (not HELP.fullmatch(url) or HELP.fullmatch(url)[1]!=event_id.split(":")[1]):
            return None
        facts.append(_fact(x["ref"],x["section"],x["attributed_text"],url,x["source_token"],date,x["date_kind"]))
    missing=list(outline["missing"])+["bounded_outline_not_exhaustive"]
    if event_id.startswith("forum:"):missing.append("server_scope_not_independently_verified")
    pointers=[]
    if "yt" in {r[1] for r in c.execute("PRAGMA database_list")}:
        records=[dict(url=x["source_url"]) for x in facts] if event_id.startswith("forum:") else [dict(url=brief["official_help_packet"]["url"],provider="official_help",revision=brief["official_help_packet"]["source_revision"])]
        pointers=_pointers(app.editorial_video_exact_references(c,dict(event_id=event_id,source_records=records),now),[x["source_url"] for x in facts])
    else:missing.append("video_cache_not_attached")
    patch_review=None;fix_review=None
    if kind=="official_update":
        from .patch_change_review import build_review
        try:
            patch_review,extra=build_review(brief["official_help_packet"],facts)
            facts+=extra
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
            # Legacy attributed outline remains available, but no unsupported
            # prioritization is inferred from malformed stored claim metadata.
            missing.append("patch_selection_unavailable")
        if patch_review is not None:
            from .patch_fix_review import build_review as build_fix_review
            try:
                fix_review,fix_facts=build_fix_review(brief["official_help_packet"],patch_review)
                facts+=fix_facts
            except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
                missing.append("patch_fix_review_unavailable")
    card=_card(event_id,revision,kind,facts,missing,[],now,scopes,pointers)
    if card and patch_review is not None:
        card["patch_change_review"]=patch_review
        if fix_review is not None:card["patch_fix_review"]=fix_review
        card["digest"]=_digest({k:v for k,v in card.items() if k!="digest"})
    if card and kind=="auction":
        opening=(brief.get("auction_editorial_packet") or {}).get("opening") or {}
        state=opening.get("thread_state")
        # A current observed thread state is distinct from verified auction
        # status; carry it for time-sensitive review selection only.
        card["auction_thread_state_observed"]=state if state in ("open","closed") else None
        card["digest"]=_digest({k:v for k,v in card.items() if k!="digest"})
    return card

def _story_text(f):
    k=f["kind"];v=f["value"]
    if k in ("announced_start_date","announced_end_date") and f["qualifier"]=="explicit_year":
        try:date=dt.date.fromisoformat(v)
        except (ValueError,TypeError):return None
        if not 2000<=date.year<=2100:return None
        return ("В официальном посте указана дата начала: " if k=="announced_start_date" else "В официальном посте указана дата окончания: ")+date.isoformat()
    if k=="bonus_rule" and f["qualifier"]=="same_bullet_source_statement":
        try:p=json.loads(v)
        except (ValueError,TypeError):return None
        if not isinstance(p,dict) or set(p)!={"multiplier","conditions"} or type(p["multiplier"]) is not int or not 1<=p["multiplier"]<=100:return None
        conditions=p["conditions"]
        labels={"account_older_than_days":"возраст аккаунта больше дней: ","level_at_least":"уровень от: ","inactive_days_mentioned":"упомянутый срок неактивности, дней: "}
        if not isinstance(conditions,dict) or not conditions or not set(conditions)<=set(labels):return None
        if any(type(n) is not int or not 0<=n<=10000 for n in conditions.values()):return None
        # Preserve qualifier; do not assign a multiplier to a resource not stated.
        return "В официальном посте указан множитель ×"+str(p["multiplier"])+"; условия: "+", ".join(labels[k]+str(n) for k,n in sorted(conditions.items()))
    if k=="reward_vehicle_mentioned" and f["qualifier"]=="announced_reward_not_received" and isinstance(v,str) and len(v)<=80 and re.fullmatch(r"[A-Za-z0-9]+(?:[ -][A-Za-z0-9]+){1,4}",v):
        return "В официальном посте упомянута награда: "+v+"; получение не подтверждено."
    if k=="channel_promo_teaser_level" and f["qualifier"]=="announced_not_issued" and isinstance(v,str) and re.fullmatch(r"[1-9][0-9]{0,5}",v):
        return "В официальном посте обещан промокод за уровень канала: "+v+"; выдача не подтверждена."
    if k=="promo_code_issued" and f["qualifier"]=="source_reports_issued_validity_unknown" and isinstance(v,str) and re.fullmatch(r"[A-Za-z0-9_-]{3,32}",v):
        return "Официальный пост сообщает о выдаче промокода "+v+"; актуальность кода не подтверждена."
    return None

def read_story_card(app,c,story_id,review_token,now):
    _require_snapshot(c,now)
    if not isinstance(story_id,str) or not 1<=len(story_id)<=120 or not isinstance(review_token,str):
        return None
    p=app.editorial_story_packet(c,story_id,now)
    if not p or p["review_token"]!=review_token:return None
    # Keep current-only claim refs, never implicitly carry a historical claim.
    facts=[];current=set(p["current_refs"]);known={}
    for x in p["claims"]:
        if x["ref"] not in current or x["current"] is not True:continue
        text=_story_text(x)
        if text is None:continue
        stamp=x["source_date"]
        if type(stamp) is not int or not now-MAX_AGE<=stamp<=now:continue
        date=dt.datetime.fromtimestamp(stamp,dt.timezone.utc).isoformat()
        fact=_fact(x["ref"],x["kind"],text,x["source_url"],x["source_token"],date,"source_post_date")
        known[x["ref"]]=fact;facts.append(fact)
    conflicts=[]
    for item in p["conflicts"]:
        # Even a conflict we cannot format remains a blocker.
        conflicts.append(dict(kind=item["kind"],refs=sorted(set(item["refs"])&set(known))))
    cache="yt" in {r[1] for r in c.execute("PRAGMA database_list")}
    missing=list(p["missing"])+["event_execution_not_verified"]
    if not cache:missing.append("video_cache_not_attached")
    return _card(story_id,review_token,"official_story",facts,missing,conflicts,now,pointers=_pointers(p["video_pointers"],[x["source_url"] for x in facts]) if cache else [])

def validate_selection(card,selection):
    """Conservative local/model selection: reorder refs, never supply prose."""
    if not isinstance(card,dict) or not isinstance(selection,dict) or set(selection)!={"refs","missing"}:
        return False
    if card.get("state")!="research_only" or card.get("conflicts") or card.get("digest")!=_digest({k:v for k,v in card.items() if k!="digest"}):return False
    refs=selection["refs"];missing=selection["missing"]
    if not isinstance(refs,list) or not 1<=len(refs)<=12 or not all(isinstance(r,str) for r in refs) or len(set(refs))!=len(refs):return False
    if not isinstance(missing,list) or not all(isinstance(x,str) for x in missing) or sorted(missing)!=card["missing"]:return False
    facts={f["ref"]:f for f in card["facts"]}
    if not set(refs)<=set(facts):return False
    # A selected narrative must include every available section, not erase
    # an original claim while retaining its reply, or the opening of an auction.
    return {facts[r]["section"] for r in refs}=={f["section"] for f in facts.values()}


def read_complaint_dto(app,c,event_id,revision,now):
    """P16: current, private complaint research DTO including incomplete cases.

    Bounded actual-ingest metadata and typed facts only, never raw bodies.
    Unknown context is not silently filled by the synthetic CaseV1 adapters.
    This is distinct from the old stricter research outline and does not
    alter existing HTTP routes or enable production access.
    """
    _require_snapshot(c,now)
    if not isinstance(event_id,str) or not re.fullmatch(r"forum:[1-9][0-9]{0,19}",event_id):
        return None
    if type(revision) is not int or revision<1:return None
    row=c.execute("SELECT kind,revision,verification FROM editorial_events WHERE event_id=?",(event_id,)).fetchone()
    if not row or row[0]!="complaint" or row[1]!=revision or row[2]=="unavailable":return None
    tid=event_id.split(":")[1]
    if c.execute("SELECT 1 FROM editorial_dirty WHERE event_id=?",(event_id,)).fetchone() or c.execute("SELECT 1 FROM forum_listing_versions WHERE thread_id=? AND pending_since>0",(tid,)).fetchone():
        return None
    if c.execute("SELECT 1 FROM editorial_review WHERE event_id=? AND state='dismissed'",(event_id,)).fetchone():return None
    # Bind the card to at least one current enabled source listing for this
    # exact native topic, never merely an arbitrary editorial member.
    records=c.execute("""SELECT DISTINCT x.provider,x.revision,x.url,r.source_id
      FROM editorial_members m JOIN external_entries x ON x.provider=m.provider AND x.remote_id=m.remote_id
      JOIN external_refs r ON r.provider=x.provider AND r.remote_id=x.remote_id
      JOIN external_sources s ON s.id=r.source_id AND s.enabled=1
      WHERE m.event_id=? AND x.remote_id=? AND x.provider IN ('forum_thread','forum_candidate')""",(event_id,tid)).fetchall()
    root=f"https://forum.arizona-rp.com/threads/{tid}/"
    if not records or any(x[2]!=root for x in records):return None
    scopes=sorted({app.EXT_FORUM_CONFIG.get(x[3],{}).get("server") for x in records
                   if isinstance(app.EXT_FORUM_CONFIG.get(x[3],{}).get("server"),str)})
    case=app.forum_case_timeline(c,event_id,now)
    missing={"authority_at_decision_date","game_character_identity","rule_version_at_event","appeal_link","asset_or_list_context"}
    facts=[];sources=[];checks=[];change=None;followup=None
    seen=set()
    if case:
        if case.get("source_revision") not in {x[1] for x in records}:return None
        for p in case.get("posts",[])[:50]:
            url,token,date=p.get("url"),p.get("source_token"),p.get("source_date")
            match=FORUM.fullmatch(url or "")
            if not match or match[1]!=tid or not isinstance(token,str) or not TOKEN.fullmatch(token) or token in seen or p.get("observed_current_revision") is not True:
                return None
            if not isinstance(date,str) or not app.editorial_packet_date(date,now):
                continue
            seen.add(token)
            role=p.get("role")
            if role not in ("original_statement","reply_statement"):return None
            section="original" if role=="original_statement" else "current_reply" if p.get("selected_reply") else "other_reply"
            sources.append(dict(url=url,source_token=token,source_date=date,role=section,representation=p.get("shape"),
                                authority_verified=False,source_state="observed_current"))
            # Current paired claims only; earlier reply decisions cannot be
            # used as the present disposition. Other contextual facts stay
            # attributed to their own post.
            for f in p.get("facts",[]):
                kind,value=f.get("kind"),f.get("value")
                if kind not in ("penalty_duration_mentioned","rule_reference_mentioned","outcome_phrase_mentioned","administrative_statement_mentioned"):
                    continue
                if p.get("shape")!="both" or section=="other_reply" and kind in ("outcome_phrase_mentioned","administrative_statement_mentioned"):
                    continue
                if section=="original" and kind in ("outcome_phrase_mentioned","administrative_statement_mentioned"):continue
                if section=="current_reply" and kind=="outcome_phrase_mentioned" and (p.get("status_crosscheck")!="same" or p.get("comparison")!="same_label"):continue
                if section=="current_reply" and kind=="administrative_statement_mentioned" and p.get("status_crosscheck")!="same":continue
                text=app.editorial_draft_fact_text(kind,value)
                if text and len(facts)<100:
                    prefix={"original":"В исходном заявлении ","current_reply":"В выбранном ответе ","other_reply":"В другом ответе "}[section]
                    fact=_fact(f["ref"],section,prefix+text.removeprefix("в ответе "),url,token,date,"source_post_date")
                    fact.update(typed_kind=kind,typed_value=value)
                    facts.append(fact)
        for check in case.get("review_checks",[]):
            refs=[x for x in check.get("source_tokens",[]) if x in seen]
            checks.append(dict(reason=check["reason"],source_tokens=refs,
                               source_urls=[s["url"] for s in sources if s["source_token"] in refs]))
        # Exact historical transition, not every text/date edit is a correction.
        from .reply_change import build_reply_change
        change=build_reply_change(c,event_id,case,sources,facts,now)
        from .selected_reply_followup import build_selected_reply_followup
        followup=build_selected_reply_followup(c,event_id,case,sources,facts,now)
    original=any(x["role"]=="original" for x in sources)
    selected=any(x["role"]=="current_reply" for x in sources)
    current_outcome=any(x["section"]=="current_reply" and (x["typed_kind"]=="outcome_phrase_mentioned" or
        x["typed_kind"]=="administrative_statement_mentioned" and x["typed_value"] in app.FORUM_SUBSTANTIVE_ADMIN) for x in facts)
    if not original:missing.add("original_observation")
    if not selected:missing.add("current_reply_observation")
    if selected and not current_outcome:missing.add("current_reply_typed_statement")
    conflict=bool(checks or row[2]=="conflict")
    if conflict:
        action="resolve_conflict";headline="Сведения по жалобе расходятся"
    elif not original:
        action="obtain_original";headline="Жалоба требует исходного сообщения"
    elif not selected:
        action="obtain_reply";headline="Есть исходное заявление, нужен ответ"
    elif not current_outcome:
        action="extract_current_reply";headline="Ответ есть, итог требует проверки"
    else:
        action="verify_authority";headline="В жалобе наблюдался ответ"
    card=dict(schema="complaint_research_dto.v1",event_id=event_id,revision=revision,source_url=root,
              headline=headline,state="conflict_review" if conflict else "research_only",
              why_interesting="observed_reply_with_context" if original and selected and current_outcome else None,
              next_check=action,sources=sources,facts=facts,review_checks=checks,change=change,missing=sorted(missing),
              source_server_labels=scopes,server_verified=False,authority_verified=False,
              sanction_verified=False,publication_ready=False,model_used=False,as_of=now)
    if followup is not None:card["followup"]=followup
    card["digest"]=_digest(card)
    return card
