"""Cross-revision selected-reply history in the SAME exact forum thread.

Different de-duplicated selected post, not a proven correction, appeal,
identity join or administrative decision. The old selection must be known
from the actual immediately preceding retained detail revision.
"""
from datetime import datetime
import re
from .reply_change import URL,NOTICE_GAP,PRIORITY_WINDOW,_int,_token,_groups,_fact_refs,_group,_compatible,GROUPS

FIELDS={"schema","previous_url","current_url","previous_token","current_token","previous_source_revision","current_source_revision",
        "original_url","previous_post_date","current_post_date","previous_observed_at","current_observed_at","history_recorded_at",
        "observation_gap_seconds","long_observation_gap","before_groups","after_groups","new_groups","current_evidence_refs",
        "historical_previous_only","same_thread_only","authority_verified","correction_verified","quiet_period_verified","publication_ready"}

def _stamp(value):
    try:
        if not isinstance(value,str):return None
        dt=datetime.fromisoformat(value.replace("Z","+00:00"))
        return int(dt.timestamp()) if dt.tzinfo is not None else None
    except (ValueError,TypeError,OverflowError,OSError):return None

def _observed(c,provider,tid,pid,rev):
    return c.execute("""SELECT o.token,o.source_date,o.observed,o.shape,o.text_hash,o.visible_hash,f.crosscheck,f.comparison,
        EXISTS(SELECT 1 FROM knowledge_forum_pair_conflicts p WHERE p.token=o.token AND p.kind='duration_conflict_v1')
        FROM knowledge_forum_observations o LEFT JOIN forum_case_reply_observation f ON f.token=o.token
        WHERE o.provider=? AND o.thread_id=? AND o.post_id=? AND o.source_revision=? AND o.role='reply_statement'
        ORDER BY o.id DESC LIMIT 1""",(provider,tid,pid,rev)).fetchone()

def _paired(row,now):
    return bool(row and _token(row[0]) and _int(row[2],1,now) and row[3]=="both" and _token(row[4]) and _token(row[5])
                and row[6]=="same" and row[7] in ("same_label","no_recognized_signal") and not row[8])

def build_selected_reply_followup(c,event_id,case,sources,facts,now):
    if not case or case.get("phase")!="done" or case.get("thread_closed") is not True:return None
    tid=event_id.removeprefix("forum:")
    current=[s for s in sources if s.get("role")=="current_reply" and s.get("representation")=="both"]
    original=[s for s in sources if s.get("role")=="original"]
    if len(current)!=1 or len(original)!=1:return None
    current=current[0];original=original[0];cu=URL.fullmatch(current["url"]);ou=URL.fullmatch(original["url"])
    if not cu or not ou or cu[1]!=tid or ou[1]!=tid or cu[2]==ou[2]:return None
    rev=case.get("source_revision")
    if not _int(rev,2,2**31-1):return None
    detail=c.execute("""SELECT provider,revision,original_id,post_id,reply_url,reply_date,updated,status
         FROM forum_details WHERE thread_id=? AND phase='done'""",(tid,)).fetchone()
    if not detail or detail[1]!=rev or detail[2]!=ou[2] or detail[3]!=cu[2] or detail[4]!=current["url"] or detail[5]!=current["source_date"]:return None
    provider=detail[0]
    if provider not in ("forum_thread","forum_candidate") or not _int(detail[6],1,now):return None
    # Require the immediately preceding detail snapshot, same original and
    # exact different selected reply. A missing intermediate is unknown.
    old=c.execute("""SELECT source_token,recorded,observed,phase,original_id,post_id,status,reply_date,reply_url
        FROM forum_detail_history WHERE provider=? AND thread_id=? AND source_token<?
        ORDER BY source_token DESC LIMIT 1""",(provider,tid,rev)).fetchone()
    if not old or old[0]!=rev-1 or old[3]!="done" or old[4]!=ou[2] or not isinstance(old[6],str) or not (old[6]=="Закрыта" or old[6].startswith("Закрыта · ")):return None
    pu=URL.fullmatch(old[8] or "")
    if not pu or pu[1]!=tid or pu[2]!=old[5] or pu[2] in (cu[2],ou[2]):return None
    prev=_observed(c,provider,tid,pu[2],old[0]);curr=_observed(c,provider,tid,cu[2],rev)
    # Current source has to remain the actual selected token and old exact
    # version has to match the historical detail locator/date. No old fact
    # is transplanted to the current source revision.
    if not _paired(prev,now) or not _paired(curr,now) or curr[0]!=current["source_token"] or prev[0]==curr[0] or prev[1]!=old[7] or curr[1]!=current["source_date"]:return None
    pdate,cdate=_stamp(prev[1]),_stamp(curr[1])
    if not _int(pdate,1,prev[2]) or not _int(cdate,pdate+1,curr[2]) or not _int(old[2],prev[2],now) or not _int(old[1],old[2],curr[2]) or not _int(detail[6],curr[2],now):return None
    before=_groups(c,prev[0],prev[7]);after=_groups(c,curr[0],curr[7])
    if before is None or after is None:return None
    new=sorted(set(after)-set(before));refs=_fact_refs(facts,curr[0],new,current["url"])
    represented={_group(f.get("typed_kind"),f.get("typed_value")) for f in facts if f.get("ref") in refs}
    if not new or represented!=set(new):return None
    gap=curr[2]-prev[2]
    return dict(schema="selected_reply_followup.v1",previous_url=old[8],current_url=current["url"],previous_token=prev[0],current_token=curr[0],
        previous_source_revision=old[0],current_source_revision=rev,original_url=original["url"],previous_post_date=prev[1],current_post_date=curr[1],
        previous_observed_at=prev[2],current_observed_at=curr[2],history_recorded_at=old[1],observation_gap_seconds=gap,long_observation_gap=gap>=NOTICE_GAP,
        before_groups=before,after_groups=after,new_groups=new,current_evidence_refs=refs,historical_previous_only=True,same_thread_only=True,
        authority_verified=False,correction_verified=False,quiet_period_verified=False,publication_ready=False)

def valid_followup(x,card):
    try:
        if not isinstance(x,dict) or set(x)!=FIELDS or x["schema"]!="selected_reply_followup.v1" or x["historical_previous_only"] is not True or x["same_thread_only"] is not True or any(x[k] is not False for k in ("authority_verified","correction_verified","quiet_period_verified","publication_ready")):return False
        pu=URL.fullmatch(x["previous_url"]);cu=URL.fullmatch(x["current_url"]);ou=URL.fullmatch(x["original_url"])
        tid=card["event_id"].removeprefix("forum:")
        if not all((pu,cu,ou)) or any(u[1]!=tid for u in (pu,cu,ou)) or len({pu[2],cu[2],ou[2]})!=3:return False
        if not _token(x["previous_token"]) or not _token(x["current_token"]) or x["previous_token"]==x["current_token"]:return False
        if not _int(x["previous_source_revision"],1,2**31-2) or type(x["current_source_revision"]) is not int or x["current_source_revision"]!=x["previous_source_revision"]+1:return False
        if not any(s["role"]=="original" and s["url"]==x["original_url"] for s in card["sources"]) or not any(s["role"]=="current_reply" and s["url"]==x["current_url"] and s["source_token"]==x["current_token"] and s["source_date"]==x["current_post_date"] and s["representation"]=="both" for s in card["sources"]):return False
        prev=x["previous_observed_at"];curr=x["current_observed_at"];gap=x["observation_gap_seconds"]
        pd,cd=_stamp(x["previous_post_date"]),_stamp(x["current_post_date"])
        if not _int(curr,1,card["as_of"]) or not _int(prev,1,curr) or not _int(x["history_recorded_at"],prev,curr) or not _int(pd,1,prev) or not _int(cd,pd+1,curr) or type(gap) is not int or gap!=curr-prev or x["long_observation_gap"] is not (gap>=NOTICE_GAP):return False
        before=x["before_groups"];after=x["after_groups"];new=x["new_groups"];refs=x["current_evidence_refs"]
        if not all(isinstance(v,list) and v==sorted(set(v)) and set(v)<=GROUPS and v for v in (before,after,new)) or not _compatible(before) or not _compatible(after) or new!=sorted(set(after)-set(before)):return False
        if refs!=_fact_refs(card["facts"],x["current_token"],new,x["current_url"]):return False
        return {_group(f["typed_kind"],f["typed_value"]) for f in card["facts"] if f["ref"] in refs}==set(new)
    except (ValueError,TypeError,KeyError,AttributeError):return False
