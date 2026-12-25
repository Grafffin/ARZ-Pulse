"""Case-local current public citation pointers from already retained messages.
Exact native source URLs only. Thread-only pointers are not source evidence.
No profile matching, external reads, independent confirmation or event merge.
"""
from collections import Counter
import re
from .observed import (_require_snapshot,read_complaint_dto,read_event_card,read_story_card,FORUM,HELP,TG)
from .dependencies import dependency_map
from .observed_drafts import observed_dependency_map
from editorial_ui.radar_intake import public_peer_selection
SOURCE=re.compile(r"https://t\.me/[A-Za-z][A-Za-z0-9_]{3,31}/[1-9][0-9]{0,9}")
WINDOW=86400
MAX_SCAN=4000
MAX_ROWS=20

def _fresh(app,c,card,deps,now,notice_index=None):
    if card.get("schema")=="complaint_research_dto.v1":
        if deps!=dependency_map(card):raise ValueError("case_reference_projection")
        key,rev=card["event_id"],card["revision"]
        fresh=read_complaint_dto(app,c,key,rev,now)
        return key,rev,bool(fresh and dependency_map(fresh)==deps)
    if deps!=observed_dependency_map(card):raise ValueError("case_reference_projection")
    key,rev=card["key"],card["revision"]
    if card["kind"]=="official_story":
        fresh=read_story_card(app,c,key,rev,now);key="story:"+key
    elif card["kind"]=="official_notice":
        from .official_notice import read_notice_card
        fresh=read_notice_card(app,c,key,rev,now,correction_index=notice_index)
    else:fresh=read_event_card(app,c,key,rev,now)
    return key,rev,bool(fresh and observed_dependency_map(fresh)==deps)

def _targets(card,key):
    if card.get("schema")=="complaint_research_dto.v1":
        urls={x["url"] for x in card["sources"]};thread=key.split(":",1)[1]
    else:
        urls={x["source_url"] for x in card["timeline"]};thread=key.split(":",1)[1] if key.startswith("forum:") else None
    known={FORUM.fullmatch(u)[2]:u for u in urls if FORUM.fullmatch(u) and FORUM.fullmatch(u)[1]==thread}
    official={u for u in urls if HELP.fullmatch(u) or TG.fullmatch(u)}
    if key.startswith("notice:"):
        # Corrections join the review, not the native case identity. Exclude
        # them from self-citations but keep historical pointer targets scoped
        # to the original native message, never arbitrary correction URLs.
        official={u for u in official if TG.fullmatch(u) and u.rsplit("/",1)[1]==key.rsplit(":",1)[1]}
    return urls,thread,known,official

def _matches(app,body,thread,known,official):
    exact=set();thread_only=False;bounded=False
    if thread:
        found=app.editorial_forum_references(body)
        bounded=len(found)>=20
        for tid,pid in found:
            if tid is None:
                if pid in known:exact.add(known[pid])
                continue
            if tid!=thread:continue
            if pid in known:exact.add(known[pid])
            else:thread_only=True
    if official:
        found=app.official_direct_reference(body)
        bounded=bounded or len(found)>=20
        for provider,url in found:
            # Exact published URL, including slug; no article-ID-only merge.
            if url in official and (provider=="official_help" and HELP.fullmatch(url) or provider=="official_tg" and TG.fullmatch(url)):exact.add(url)
    return sorted(exact),thread_only,bounded

def read_case_public_references(app,c,card,deps,now,*,limit=MAX_SCAN,notice_index=None):
    _require_snapshot(c,now)
    if type(limit) is not int or not 1<=limit<=MAX_SCAN:raise ValueError("case_reference_bounds")
    key,revision,current=_fresh(app,c,card,deps,now,notice_index)
    result=dict(schema="case_public_reference_context.v1",case_key=key,case_revision=revision,projection_token=deps["projection_token"],
                state="case_unavailable" if not current else "available",as_of=now,window_seconds=WINDOW,scan_budget=limit,eligible_channels=0,
                inspected_rows=0,within_window_rows=0,matching_messages=None,exact_source_messages=None,thread_only_messages=None,channels_with_pointers=None,
                per_peer_cap_reached=0,source_selection_limited=False,parse_limited=False,display_limited=False,rows=[],sample_complete=False,
                independent_confirmation=False,revision_of_cited_source_at_post_date_verified=False,event_merge_allowed=False,external_calls=0,publication_ready=False)
    if not current:return result
    urls,thread,known,official=_targets(card,key)
    if not thread and not official:result["state"]="no_exact_source_targets";return result
    peers,capped,ambiguous=public_peer_selection(app,c)
    result["source_selection_limited"]=bool(capped or ambiguous)
    result["eligible_channels"]=len(peers)
    if capped:result["state"]="source_selection_capped";return result
    if not peers:result["state"]="no_current_public_sources";return result
    per,extra=divmod(limit,len(peers));items=[];skips=Counter();matched=exact_count=0;channels=set()
    for i,(peer,handle) in enumerate(sorted(peers.items())):
        budget=per+int(i<extra)
        if not budget:result["per_peer_cap_reached"]+=1;continue
        # The primary key (chat,id) bounds DB scan per peer before time/text filtering.
        batch=c.execute("""SELECT m.id,m.ts,substr(coalesce(m.text,''),1,16001),l.revision,l.deleted,l.edit_ts
            FROM (SELECT id,chat,ts,text FROM messages WHERE chat=? ORDER BY id DESC LIMIT ?) m
            LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
            ORDER BY m.id DESC""",(peer,budget+1))
        for index,(mid,ts,body,rev,deleted,edit) in enumerate(batch):
            if index>=budget:result["per_peer_cap_reached"]+=1;break
            result["inspected_rows"]+=1
            if type(ts) is not int or not now-WINDOW<ts<=now:continue
            result["within_window_rows"]+=1
            if deleted==1:skips["withdrawn"]+=1;continue
            if type(mid) is not int or not 1<=mid<=2**31-1 or type(rev) is not int or not 1<=rev<=2**31-1 or deleted!=0 or type(edit) is not int or not 0<=edit<=now or rev>1 and (edit==0 or edit<ts):
                skips["revision_unavailable"]+=1;continue
            if not isinstance(body,str) or not 1<=len(body)<=16000:skips["text_unavailable"]+=1;continue
            if "https://" not in body:continue
            cite_url=f"https://t.me/{handle}/{mid}"
            try:
                if app.editorial_tg_url(cite_url)!=(handle.casefold(),mid):raise ValueError("url")
            except ValueError:skips["invalid_public_url"]+=1;continue
            if cite_url in urls:continue
            found,weak,parse_limited=_matches(app,body,thread,known,official)
            result["parse_limited"]|=parse_limited
            if not found and not weak:continue
            matched+=1;exact_count+=bool(found);channels.add(peer)
            items.append(dict(url=cite_url,revision=rev,source_date=ts,relationship="exact_current_source_url" if found else "thread_only_pointer",
                              target_urls=found[:8],target_urls_limited=len(found)>8,thread_reference=weak,independent_confirmation=False,
                              content_or_revision_agreement_verified=False))
            items.sort(key=lambda x:(x["relationship"]!="exact_current_source_url",-x["source_date"],x["url"]))
            if len(items)>MAX_ROWS:items.pop()
        batch.close()
    result.update(matching_messages=matched,exact_source_messages=exact_count,
                  thread_only_messages=matched-exact_count,
                  channels_with_pointers=len(channels),display_limited=matched>MAX_ROWS,rows=items,
                  skipped=dict(sorted(skips.items())))
    return result
