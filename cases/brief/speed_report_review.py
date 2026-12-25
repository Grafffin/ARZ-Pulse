"""Canonical G02 repeat report facts; source assertions, not measurements."""
from .reward_report_review import SOURCE_KEYS
from .linked_report_source import LinkedReportFacts
from editorial_ui import notice_speed as speed
from editorial_ui.notice_speed_reports import result,POINTER_REASONS

ROW_KEYS=SOURCE_KEYS|{"server","label","relation","speed_runs",*speed.CONDITIONS}
POINTER_KEYS=SOURCE_KEYS|{"reason"}
REVIEW_KEYS=set(result([],[],False,1))
BASE_MISSING={"speed_actual_record_unverified","speed_independent_repeats_missing"}

def components(source,label,server,original_facts,review,now):
    if not isinstance(review,dict) or set(review)!=REVIEW_KEYS or review["schema"]!="speed_report_review.v1" or type(review["scan_limited"]) is not bool or type(review["public_channel_count"]) is not int:
        raise ValueError("invalid_speed_report_review")
    rows,pointers=review["rows"],review["unresolved"]
    if not isinstance(rows,list) or not isinstance(pointers,list) or len(rows)+len(pointers)>13:raise ValueError("speed_report_bound")
    fields=speed.card_values({"facts":original_facts});claim=fields["speed_claim"]
    linked=LinkedReportFacts(source,now)
    for r in rows:
        if (not isinstance(r,dict) or set(r)!=ROW_KEYS or (r["server"],r["label"])!=(server,label)
            or speed.compare_report(fields,r) is not None or not speed.valid_values({"speed_claim":claim,**{k:r[k] for k in (*speed.CONDITIONS,"speed_runs")}})
            or source["edit_date"] is not None and source["edit_date"]>=r["source_date"]
            or r["relation"]!=speed.report_relation(claim,r["speed_runs"])):raise ValueError("unbound_speed_report_conditions")
        text="В связанном отчёте указаны повторные замеры при заявленных сопоставимых условиях: "+speed.field_value("speed_runs",r["speed_runs"])+"."
        linked.add(r,"notice_speed_report",text)
    for r in pointers:
        if not isinstance(r,dict) or set(r)!=POINTER_KEYS or r["reason"] not in POINTER_REASONS:raise ValueError("invalid_speed_report_pointer")
        if r["reason"]=="prior_speed_revision_unknown" and (source["edit_date"] is None or source["edit_date"]<r["source_date"]):raise ValueError("invalid_speed_pointer_time")
        if r["reason"]=="speed_conditions_missing" and all(k in fields for k in speed.CONDITIONS):raise ValueError("invalid_speed_pointer_scope")
        linked.add(r,"notice_speed_report_pointer","Есть точная ссылка на сообщение о замерах; сопоставимость не установлена.")
    if rows!=sorted(rows,key=lambda r:(r["source_date"],r["url"])) or pointers!=sorted(pointers,key=lambda r:(r["source_date"],r["url"])) or review!=result(rows,pointers,review["scan_limited"],claim) or any(review[k] is not False for k in ("record_verified","independent_confirmation","publication_ready")):raise ValueError("unbound_speed_report_summary")
    missing=list(BASE_MISSING)
    if not rows:missing.append("speed_comparable_reports_missing")
    if pointers:missing.append("speed_report_scope_unresolved")
    if review["scan_limited"]:missing.append("speed_report_scan_limited")
    if any(r["relation"]=="reported_above_claim" for r in rows):missing.append("speed_higher_report_requires_review")
    return linked.facts,sorted(missing)
