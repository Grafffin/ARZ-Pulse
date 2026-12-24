"""P56/P58 explicit cohort aggregates; empty denominator is unknown."""
from collections import Counter
METRICS=("detected","evidence","draft","corrected")
def report(rows,*,mode,cohort):
    if mode not in ("synthetic","historical_aggregate") or not isinstance(rows,list) or len(rows)>500 or not isinstance(cohort,str) or not cohort:raise ValueError("bounded_cohort")
    # Historical rows must be anonymized aggregate and attested upstream;
    # there is no approved historical dataset here. Never infer proof from mode.
    if mode!="synthetic":raise ValueError("historical_cohort_not_attested")
    if len({r["event_id"] for r in rows})!=len(rows):raise ValueError("duplicate_event")
    total=len(rows);counts={k:sum(r.get(k) is True for r in rows) for k in METRICS}
    for r in rows:
        if r.get("draft") is True and r.get("evidence") is not True:raise ValueError("draft_without_evidence")
        if r.get("evidence") is True and r.get("detected") is not True:raise ValueError("evidence_without_detection")
    loss=Counter(r["first_loss"] for r in rows if r.get("draft") is not True and r.get("first_loss"))
    def ratio(n,d):return n/d if d else None
    return dict(schema="quality_cohort.v1",mode=mode,cohort=cohort,total=total,counts=counts,
                detected_ratio=ratio(counts["detected"],total),evidence_ratio=ratio(counts["evidence"],counts["detected"]),
                draft_ratio=ratio(counts["draft"],counts["evidence"]),critical_errors=sum(r.get("critical_error") is True for r in rows),
                first_losses=dict(loss),publication_ready=False)
