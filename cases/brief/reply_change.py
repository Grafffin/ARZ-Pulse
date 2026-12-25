"""Current exact selected-reply transition; no verdict or real-person linkage.

A source edit is not itself a correction. Only a new comparable, paired typed
statement can become a research scheduling hint. Observation timestamps are
collector timestamps, not the actual edit time or proof of a quiet period.
"""
import re
from .dependencies import TOKEN,REF

URL=re.compile(r"https://forum\.arizona-rp\.com/threads/([1-9][0-9]{0,19})/post-([1-9][0-9]{0,19})")
NOTICE_GAP=86400
PRIORITY_WINDOW=86400
OUTCOMES={"accepted_mentioned":"outcome_accepted","approved_mentioned":"outcome_accepted",
          "rejected_mentioned":"outcome_rejected","denied_mentioned":"outcome_rejected"}
ADMIN={"penalty_correct","penalty_removed","penalty_error","staff_action","review_closed","partial","procedural_review","review_no_violation"}
GROUPS=set(OUTCOMES.values())|ADMIN
INCOMPATIBLE=({"outcome_accepted","outcome_rejected"},{"penalty_correct","penalty_error"},{"penalty_correct","penalty_removed"},{"partial","outcome_rejected"})
STATES={"not_comparable","same_typed_statement","typed_statement_removed_only","typed_statement_changed"}
FIELDS={"kind","source_url","current_token","previous_token","history_only","authority_verified","publication_ready",
        "semantic_state","previous_observed_at","current_observed_at","observation_gap_seconds","long_observation_gap",
        "before_groups","after_groups","new_groups","current_evidence_refs","correction_verified","quiet_period_verified","actual_edit_time_verified"}

def _token(v):return isinstance(v,str) and TOKEN.fullmatch(v) is not None
def _int(v,a,b):return type(v) is int and a<=v<=b
def _group(kind,value):
    if kind=="outcome_phrase_mentioned":return OUTCOMES.get(value)
    if kind=="administrative_statement_mentioned" and value in ADMIN:return value
    return None

def _compatible(values):return not any(pair<=set(values) for pair in INCOMPATIBLE)

def _groups(c,token,comparison):
    rows=c.execute("""SELECT kind,value FROM knowledge_forum_facts WHERE token=?
        AND kind IN ('outcome_phrase_mentioned','administrative_statement_mentioned') ORDER BY kind,value LIMIT 33""",(token,)).fetchall()
    if len(rows)>32:return None
    groups=set()
    for kind,value in rows:
        if kind=="outcome_phrase_mentioned" and comparison!="same_label":continue
        group=_group(kind,value)
        if group:groups.add(group)
    return sorted(groups) if groups and _compatible(groups) else None

def _fact_refs(facts,token,new,source_url):
    return sorted({f["ref"] for f in facts if f.get("section")=="current_reply" and f.get("source_token")==token
                   and f.get("source_url")==source_url and isinstance(f.get("ref"),str) and REF.fullmatch(f["ref"])
                   and _group(f.get("typed_kind"),f.get("typed_value")) in new})

def build_reply_change(c,event_id,case,sources,facts,now):
    """Call only from the actual current complaint DTO's query-only snapshot."""
    old=(case or {}).get("selected_reply_change")
    if not isinstance(old,dict) or old.get("kind") not in ("observed_source_edit","source_date_changed"):return None
    previous,current,url=old.get("previous_token"),old.get("current_token"),old.get("url")
    match=URL.fullmatch(url or "")
    if not match or event_id!="forum:"+match[1] or not _token(previous) or not _token(current) or previous==current:return None
    current_source=next((x for x in sources if x.get("source_token")==current and x.get("role")=="current_reply" and x.get("url")==url),None)
    if current_source is None:return None
    result=dict(kind=old["kind"],source_url=url,current_token=current,previous_token=previous,history_only=True,
                authority_verified=False,publication_ready=False,semantic_state="not_comparable",
                previous_observed_at=None,current_observed_at=None,observation_gap_seconds=None,long_observation_gap=None,
                before_groups=[],after_groups=[],new_groups=[],current_evidence_refs=[],
                correction_verified=False,quiet_period_verified=False,actual_edit_time_verified=False)
    if old["kind"]!="observed_source_edit" or case.get("phase")!="done" or current_source["representation"]!="both":return result
    # Compare only the actual two last immutable observations of the exact
    # selected post/role/source revision, not an earlier unrelated reply.
    rev=case.get("source_revision")
    if not _int(rev,1,2**31-1):return result
    rows=c.execute("""SELECT o.id,o.provider,o.token,o.source_date,o.observed,o.shape,o.text_hash,o.visible_hash,
        f.crosscheck,f.comparison,EXISTS(SELECT 1 FROM knowledge_forum_pair_conflicts p WHERE p.token=o.token AND p.kind='duration_conflict_v1')
        FROM knowledge_forum_observations o LEFT JOIN forum_case_reply_observation f ON f.token=o.token
        WHERE o.thread_id=? AND o.post_id=? AND o.source_revision=? AND o.role='reply_statement'
        AND o.provider IN ('forum_thread','forum_candidate') ORDER BY o.id DESC LIMIT 2""",(match[1],match[2],rev)).fetchall()
    if len(rows)!=2:return result
    a,b=rows    # current, previous
    if a[2]!=current or b[2]!=previous or a[1]!=b[1] or a[3]!=b[3] or a[3]!=current_source["source_date"] or a[6:8]==b[6:8]:return result
    if any(row[5]!="both" or not all(_token(row[i]) for i in (6,7)) or row[8]!="same" or row[9] not in ("same_label","no_recognized_signal") or row[10] for row in rows):return result
    if not _int(a[4],1,now) or not _int(b[4],1,a[4]):return result
    before=_groups(c,previous,b[9]);after=_groups(c,current,a[9])
    if before is None or after is None:return result
    new=sorted(set(after)-set(before));refs=_fact_refs(facts,current,new,url);gap=a[4]-b[4]
    # A new group must actually appear among accepted current typed fact refs,
    # not exclusively in a truncated or unbound extractor result.
    represented={_group(f.get("typed_kind"),f.get("typed_value")) for f in facts if f.get("ref") in refs}
    if set(new)!=represented:return result
    result.update(semantic_state="typed_statement_changed" if new else "same_typed_statement" if before==after else "typed_statement_removed_only",
                  previous_observed_at=b[4],current_observed_at=a[4],observation_gap_seconds=gap,long_observation_gap=gap>=NOTICE_GAP,
                  before_groups=before,after_groups=after,new_groups=new,current_evidence_refs=refs)
    return result

def valid_reply_change(change,card):
    """Read-side shape/attribution binding; no claim of independence."""
    try:
        if not isinstance(change,dict) or set(change)!=FIELDS or change["kind"] not in ("observed_source_edit","source_date_changed") or change["history_only"] is not True or any(change[k] is not False for k in ("authority_verified","publication_ready","correction_verified","quiet_period_verified","actual_edit_time_verified")):return False
        url=change["source_url"];match=URL.fullmatch(url)
        previous,current=change["previous_token"],change["current_token"]
        if not match or card["event_id"]!="forum:"+match[1] or not _token(previous) or not _token(current) or previous==current:return False
        if not any(s["role"]=="current_reply" and s["source_token"]==current and s["url"]==url for s in card["sources"]):return False
        state=change["semantic_state"];before=change["before_groups"];after=change["after_groups"];new=change["new_groups"];refs=change["current_evidence_refs"]
        if state not in STATES:return False
        if state=="not_comparable":return before==after==new==refs==[] and all(change[k] is None for k in ("previous_observed_at","current_observed_at","observation_gap_seconds","long_observation_gap"))
        if change["kind"]!="observed_source_edit" or not all(isinstance(x,list) and x==sorted(set(x)) and set(x)<=GROUPS for x in (before,after,new)) or not before or not after or not _compatible(before) or not _compatible(after) or new!=sorted(set(after)-set(before)):return False
        expected="typed_statement_changed" if new else "same_typed_statement" if before==after else "typed_statement_removed_only"
        if state!=expected:return False
        prev=change["previous_observed_at"];curr=change["current_observed_at"];gap=change["observation_gap_seconds"]
        if not _int(curr,1,card["as_of"]) or not _int(prev,1,curr) or type(gap) is not int or gap!=curr-prev or change["long_observation_gap"] is not (gap>=NOTICE_GAP):return False
        if refs!=_fact_refs(card["facts"],current,new,url):return False
        return {_group(f["typed_kind"],f["typed_value"]) for f in card["facts"] if f["ref"] in refs}==set(new)
    except (ValueError,TypeError,KeyError,AttributeError):return False
