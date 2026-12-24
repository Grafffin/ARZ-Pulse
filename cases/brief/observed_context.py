"""Case-local context over already observed official game mechanic changes.
No person lookup, no asset/profile enrichment, no external retrieval. A shared
mechanic is only historical context and never a cause or corroboration.
"""
from datetime import datetime,timezone,date
import re
from .dependencies import digest,dependency_map,TOKEN,REF
from .observed import HELP,_require_snapshot,read_complaint_dto
ACTION={"added":"добавление","fixed":"исправление","improved":"улучшение","increased":"повышение","decreased":"снижение","changed":"изменение"}
LABELS={"sim_auction":"SIM-аукцион","item_market":"Item Market","interserver":"межсерверные перелёты","anticheat":"античит","battle_pass":"боевой пропуск","mining":"майнинг","family":"семьи","auction":"аукционы","transport":"транспорт","inventory":"предметы","market":"рынок","performance":"производительность","premium":"премиум","bonus":"бонусы","quest":"задания","snow":"снег","skin":"скины","bundle":"наборы","penalty":"наказания"}

def read_observed_context(app,c,card,dependencies,now):
    _require_snapshot(c,now)
    if not isinstance(card,dict) or card.get("schema")!="complaint_research_dto.v1" or dependency_map(card)!=dependencies:raise ValueError("context_projection_not_current")
    current=read_complaint_dto(app,c,card["event_id"],card["revision"],now)
    if current is None or dependency_map(current)!=dependencies:raise ValueError("stale_context_projection")
    # Identity remains unknown. No lookup by a title, nickname or outside
    # account is attempted, even if a complaint names a game character.
    result=dict(schema="observed_case_context.v1",case_key=card["event_id"],revision=card["revision"],projection_token=dependencies["projection_token"],
                state="unknown",mechanic_context=[],identity_state="unresolved",role_state="unknown",asset_state="unknown",list_state="unknown",
                causal_relation_verified=False,independent_confirmation=False,publication_ready=False,model_used=False)
    if card["state"]!="research_only" or card["review_checks"]:
        result["state"]="blocked_conflict";result["digest"]=digest(result);return result
    case=app.forum_case_timeline(c,card["event_id"],now)
    sources={s["source_token"]:s for s in card["sources"]}
    mentions={}
    for post in (case or {}).get("posts",[])[:50]:
        token=post.get("source_token");source=sources.get(token)
        if not source or post.get("observed_current_revision") is not True or post.get("shape")!="both" or post.get("url")!=source["url"] or not isinstance(post.get("source_time"),int) or not 1<=post["source_time"]<=now:continue
        if post["role"]=="reply_statement" and post.get("status_crosscheck")!="same":continue
        for f in post.get("facts",[]):
            if f.get("kind")!="game_mechanic_mentioned" or not isinstance(f.get("ref"),str) or not REF.fullmatch(f["ref"]) or f.get("value") not in LABELS:continue
            mentions[(post["url"],f["ref"],f["value"])]=(token,post["source_time"])
    if not mentions:
        result["reason"]="no_current_paired_mechanic_ref";result["digest"]=digest(result);return result
    candidates=app.forum_official_mechanic_context(c,card["event_id"],now)
    seen=set()
    for x in candidates[:3]:
        if not isinstance(x,dict) or x.get("relation")!="earlier_common_game_mechanic_context_only" or x.get("causation_proven") is not False or x.get("publication_ready") is not False:continue
        match=mentions.get((x.get("forum_url"),x.get("forum_ref"),x.get("mechanic")))
        u=x.get("official_url");m=HELP.fullmatch(u or "")
        if not match or not m:continue
        token,ts=match
        packet=app.official_help_packet(c,"official:"+m[1],now)
        if not packet or packet.get("url")!=u or not isinstance(packet.get("source_token"),str) or not TOKEN.fullmatch(packet["source_token"]) or type(packet.get("source_revision")) is not int or packet["source_revision"]<1 or packet.get("effective_date")!=x.get("effective_date"):continue
        try:effective=date.fromisoformat(packet["effective_date"]);forum_day=datetime.fromtimestamp(ts,timezone.utc).date()
        except (ValueError,TypeError,OverflowError,OSError):continue
        if not 0<(forum_day-effective).days<=90:continue
        claim=x.get("claim")
        if not isinstance(claim,dict) or not isinstance(claim.get("source_hash"),str) or not TOKEN.fullmatch(claim["source_hash"]) or claim.get("action") not in ACTION or not isinstance(claim.get("subjects"),list) or x["mechanic"] not in claim["subjects"] or not all(q in LABELS for q in claim["subjects"]):continue
        # Same exact typed claim must remain in the current official card.
        if not any(all(q.get(k)==claim.get(k) for k in ("action","subjects","numerics","offset","source_hash")) for q in packet.get("claims",[])):continue
        ref=digest([packet["source_token"],packet["source_revision"],claim["source_hash"],u,packet["effective_date"],x["mechanic"]])[:24]
        if ref in seen:continue
        seen.add(ref);nums=[]
        for n in claim.get("numerics",[])[:2]:
            if isinstance(n,dict) and type(n.get("value")) is int and 0<n["value"]<=10**19 and n.get("unit") in ("SA$","VC$","AZ","%") and n.get("qualifier") in ("mentioned","upper_bound_mentioned"):
                nums.append(dict(value=n["value"],unit=n["unit"],qualifier=n["qualifier"],assigned_to_mechanic=False))
        result["mechanic_context"].append(dict(mechanic=x["mechanic"],mechanic_label=LABELS[x["mechanic"]],action=ACTION[claim["action"]],
                subject_labels=[LABELS[q] for q in claim["subjects"]],effective_date=packet["effective_date"],numeric_mentions=nums,
                forum_evidence=dict(ref=x["forum_ref"],url=x["forum_url"],source_token=token),
                official_evidence=dict(ref=ref,url=u,source_token=packet["source_token"],revision=packet["source_revision"]),
                relation="earlier_common_game_mechanic_context_only",causal_relation_verified=False,independent_confirmation=False,publication_ready=False))
    result["state"]="context_found" if result["mechanic_context"] else "unknown"
    if not result["mechanic_context"]:result["reason"]="no_current_comparable_official_card"
    result["digest"]=digest(result);return result

def still_valid(app,c,previous,card,dependencies,now):
    try:return previous==read_observed_context(app,c,card,dependencies,now)
    except (ValueError,TypeError,KeyError,AttributeError):return False
