"""G02 comparable cited text reports. No verified measurements or record claim."""
from .notice_speed import report_relation
POINTER_REASONS={"speed_wording_unsupported","speed_conditions_missing","speed_conditions_mismatch","prior_speed_revision_unknown","speed_lookup_limited"}

def result(rows,pointers,limited,claim):
    state=("reported_higher_maximum" if any(r["relation"]=="reported_above_claim" for r in rows) else
           "review_required" if pointers else "bounded_coverage" if limited else "reported_repeats" if rows else "no_comparable_reports")
    return dict(schema="speed_report_review.v1",rows=rows,unresolved=pointers,scan_limited=bool(limited),state=state,
                public_channel_count=len({r["source_scope"] for r in rows if r["source_class"]=="public_channel_report"}),
                record_verified=False,independent_confirmation=False,publication_ready=False)

def for_case(by,key,observation,limited):
    x=by.get(key,{})
    rows=[r for r in x.get("rows",[]) if r["target_source_token"]==observation["source_token"]]
    pointers=[r for r in x.get("unresolved",[]) if r["target_source_token"]==observation["source_token"]]
    u=x.get("uninspected")
    if u and observation["source_date"]<u["source_date"]:
        pointers.append(dict(u,target_revision=observation["revision"],target_source_token=observation["source_token"],reason="speed_lookup_limited"))
    rows.sort(key=lambda r:(r["source_date"],r["url"]));pointers.sort(key=lambda r:(r["source_date"],r["url"]))
    return result(rows,pointers,bool(limited or x.get("lookup_limited",False)),observation["parsed"]["reported_fields"]["speed_claim"]["value"])
