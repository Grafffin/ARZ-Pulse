"""Bounded editorial research shelf, deliberately outside ranked N/C/H top."""
import sqlite3
from cases.brief.official_notice import read_notice_card
from cases.brief.observed_drafts import observed_dependency_map
from .official_notice import read_official_notices


def read_notice_shelf(app,c,now,intake):
    if not c.in_transaction or c.execute("PRAGMA query_only").fetchone()[0]!=1:
        raise ValueError("read_only_snapshot")
    scan=read_official_notices(app,c,now,include_internal_candidates=True)
    result=dict(schema="official_notice_shelf.v1",available=scan["available"],
                reason=scan["reason"],rows=[],eligible_local_candidates=None,
                scan_limited=scan["scan_limited"],display_limited=False,displayed_current_cases=None,sample_complete=False,
                ranked_score_applied=False,publication_ready=False)
    if not scan["available"]:return result
    from .official_notice_corrections import NoticeCorrectionIndex
    notice_index=NoticeCorrectionIndex(app,c,now)
    pointers={}
    for r in notice_index.fresh_comparisons():
        pointers.setdefault((r["case_key"],r["old_revision"]),dict(reasons=["explicit_recent_correction"],candidate_date=r["current_source_date"],url=r["old_url"]))
    for r in notice_index.fresh_followups():
        k=(r["case_key"],r["old_revision"])
        if k in pointers:pointers[k]["reasons"].append("linked_recent_followup")
        else:pointers[k]=dict(reasons=["linked_recent_followup"],candidate_date=r["current_source_date"],url=r["old_url"])
    for r in notice_index.fresh_reward_reports():
        k=(r["case_key"],r["old_revision"])
        if k in pointers:
            if "reward_report_recent" not in pointers[k]["reasons"]:pointers[k]["reasons"].append("reward_report_recent")
        else:pointers[k]=dict(reasons=["reward_report_recent"],candidate_date=r["current_source_date"],url=r["old_url"])
    refs=intake.get("notice_reference_activity",{})
    if not intake.get("source_selection_cap"):
        for r in refs.get("representatives",[]):
            k=(r["case_key"],r["case_revision"])
            if k in pointers:
                if "exact_recent_pointer" not in pointers[k]["reasons"]:pointers[k]["reasons"].append("exact_recent_pointer")
            else:pointers[k]=dict(reasons=["exact_recent_pointer"],candidate_date=r["source_date"],url=r["target_url"])
    for r in scan.get("internal_candidate_pointers",[]):
        k=(r["case_key"],r["revision"])
        if k in pointers:pointers[k]["reasons"].append("direct_recent_statement")
        else:pointers[k]=dict(reasons=["direct_recent_statement"],candidate_date=None,url=r["url"])
    result["eligible_local_candidates"]=len(pointers)
    result["scan_limited"]=bool(scan["scan_limited"] or refs.get("scan_limited") or
                                any(p["reason"]=="correction_lookup_limited" for group in notice_index.unresolved.values() for p in group))
    result["display_limited"]=len(pointers)>8
    # Balance the shelf so a burst of old citations does not hide every
    # newly announced item. One current version appears once, even if it
    # has both admission reasons. No score or significance is inferred.
    cited=[k for k,m in pointers.items() if any(x in m["reasons"] for x in ("explicit_recent_correction","linked_recent_followup","exact_recent_pointer","reward_report_recent"))]
    direct=[k for k,m in pointers.items() if "direct_recent_statement" in m["reasons"]]
    selected=list(dict.fromkeys(cited[:4]+[k for k in direct if k not in cited[:4]][:4]))
    for k in pointers:
        if len(selected)>=8:break
        if k not in selected:selected.append(k)
    rejected=0
    for key,rev in selected:
        meta=pointers[key,rev]
        try:
            card=read_notice_card(app,c,key,rev,now,correction_index=notice_index)
            if not card or card["notice_source"]["url"]!=meta["url"]:rejected+=1;continue
            observed_dependency_map(card)
        except (sqlite3.Error,ValueError,TypeError,KeyError,AttributeError):rejected+=1;continue
        row=dict(case_key=key,revision=rev,source_url=meta["url"],label=card["notice_label"],
                 rule=card["notice_rule"],source_date=card["notice_source"]["source_date"],
                 scope_label=card["server_source_labels"][0] if card["server_source_labels"] else None,
                 reported_detail_count=len(card["notice_fields"]),
                 missing_field_count=sum(x.startswith("notice_missing_") for x in card["missing"]),
                 reasons=meta["reasons"],correction_review_state=card["notice_correction_review"]["state"],verified=False,independent_confirmation=False)
        result["rows"].append(row)
    result["displayed_current_cases"]=len(result["rows"])
    result["revalidation_skipped"]=rejected
    return result
