"""P30 local early triage on already supplied synthetic SignalV1 observations.

No length/score threshold before retaining a direct lead. Origin counts
represent supplied source provenance, never proof or identity of a person.
"""
from collections import Counter,defaultdict
from .aggregate import choose_revisions,choose_engagement,window_summary,scope_key,aggregate_signals,valid_signal

def early_triage(signals,engagement,*,now,complete=False):
    if not isinstance(signals,(list,tuple)) or any(not isinstance(s,dict) or not str(s.get("source_id","")).startswith("fixture:") for s in signals):
        raise ValueError("synthetic_signals_only")
    if not isinstance(engagement,(list,tuple)) or any(not isinstance(s,dict) or not str(s.get("member",{}).get("source_id","")).startswith("fixture:") for s in engagement):
        raise ValueError("synthetic_engagement_only")
    base=aggregate_signals(signals,engagement,now=now,sample_complete=complete)
    diagnostics=Counter()
    current=choose_revisions(signals,now,diagnostics)
    snapshots=choose_engagement(engagement,current,now,diagnostics)
    groups=defaultdict(list)
    for r in current:groups[scope_key(r["server"])].append(r)
    for s in base["scopes"]:
        rows=groups[scope_key(s["server"])]
        visible=[r for r in rows if r["published_at"] is not None and now-900<r["published_at"]<=now]
        prior=[r for r in rows if r["published_at"] is not None and now-1800<r["published_at"]<=now-900]
        s["windows"]["15m"]=window_summary(visible,prior,snapshots,now,900)
        s["single_leads"]=[dict(source_id=r["source_id"],message_id=r["message_id"],revision=r["revision"],modality=r["modality"],
                                reason="direct_source_statement_candidate",claim_verified=False) for r in rows if r["evidence_refs"] and r["modality"] in ("announcement","correction","reported","allegation")]
    base["method"]="early_signal_triage.v1";base["confirmation_count"]=None
    return base
