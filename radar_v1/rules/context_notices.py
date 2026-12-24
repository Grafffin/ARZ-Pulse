"""G01/I01/K01/K08 bounded typed fixture rules; no open-ended discovery."""
from cases.brief.dependencies import digest
FIELDS={"mode","rule","scope","object_ref","source_ref","date","previous_ref","details","digest"}
NEEDED={
 "G01":{"model","availability","how_to_get"},
 "I01":{"deadline","responsible_role","application_ref"},
 "K01":{"prior_date","new_fact","exact_relation"},
 "K08":{"prior_date","changed_fact","exact_correction"},
}
def evaluate(row,*,now):
    if not isinstance(row,dict) or set(row)!=FIELDS or row["mode"]!="synthetic" or row["digest"]!=digest({k:v for k,v in row.items() if k!="digest"}):return dict(state="blocked",reason="unbound_observation",publication_ready=False)
    rule=row["rule"];d=row["details"]
    if rule not in NEEDED or not isinstance(d,dict) or set(d)!=NEEDED[rule] or not all(isinstance(row[k],str) and 0<len(row[k])<=100 for k in ("scope","object_ref","source_ref")) or type(row["date"]) is not int or not 0<row["date"]<=now:return dict(state="watch",reason="missing_required_scope_or_fields",publication_ready=False)
    if rule in ("K01","K08"):
        if not isinstance(row["previous_ref"],str) or not row["previous_ref"] or row["previous_ref"]==row["source_ref"] or type(d["prior_date"]) is not int or not 0<d["prior_date"]<row["date"] or d.get("exact_relation",d.get("exact_correction"))!=row["previous_ref"]:return dict(state="watch",reason="unbound_previous_version",publication_ready=False)
        text=d.get("new_fact",d.get("changed_fact"))
        if not isinstance(text,str) or not text:return dict(state="watch",reason="missing_changed_fact",publication_ready=False)
    if rule=="I01" and (type(d["deadline"]) is not int or d["deadline"]<=now):return dict(state="watch",reason="deadline_unknown_or_expired",publication_ready=False)
    if any(v is None or v=="" for v in d.values()):return dict(state="watch",reason="incomplete_context",publication_ready=False)
    return dict(state="research",reason="typed_fixture_notice",rule=rule,scope=row["scope"],object_ref=row["object_ref"],
                source_ref=row["source_ref"],correction_priority=rule=="K08",previous_ref=row["previous_ref"],details=d,publication_ready=False)
