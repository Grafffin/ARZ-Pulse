"""P55 sealed synthetic two-stream comparison. No competitor ingestion."""
from collections import Counter,defaultdict
from statistics import median
REASONS={"source_absent","poll_late","body_unread","extractor_miss","false_merge","filter","budget","enrichment_late","out_of_scope","unknown"}
OWN={"event_key","stage","source_ref","origin","observed","evidence","draft","exact","first_loss","mode"}
CONTROL={"event_key","stage","source_ref","published","exact","excluded","mode"}
def ratio(n,d):return n/d if d else None

def compare(own,control,*,own_input_refs):
    if not isinstance(own,list) or not isinstance(control,list) or len(own)>500 or len(control)>500 or not isinstance(own_input_refs,set):raise ValueError("bounded_fixture_comparison")
    a=defaultdict(list);b=defaultdict(list)
    for r in control:
        if not isinstance(r,dict) or set(r)!=CONTROL or r["mode"]!="synthetic" or not r["source_ref"].startswith("fixture:control:"):raise ValueError("separate_control_required")
        b[(r["event_key"],r["stage"])].append(r)
    control_refs={r["source_ref"] for r in control}
    if own_input_refs&control_refs or any(not x.startswith("fixture:own:") for x in own_input_refs):raise ValueError("control_leakage")
    for r in own:
        if not isinstance(r,dict) or set(r)!=OWN or r["mode"]!="synthetic" or r["first_loss"] not in REASONS or r["origin"] not in ("independent","control_only"):raise ValueError("own_fixture_required")
        if r["origin"]=="independent" and r["source_ref"] not in own_input_refs:raise ValueError("unbound_own_input")
        a[(r["event_key"],r["stage"])].append(r)
    out={}
    for stage in sorted({k[1] for k in set(a)|set(b)}):
        keys={k for k in set(a)|set(b) if k[1]==stage}
        found=0;exclusive=0;control_only=0;covered=0;excluded=0;loss=Counter();evidence_leads=[];draft_leads=[]
        for key in sorted(keys):
            c=[r for r in b[key] if not r["excluded"]]
            if b[key] and not c:excluded+=1;continue
            own_ind=[r for r in a[key] if r["origin"]=="independent"]
            only=bool(a[key] and not own_ind)
            if only:control_only+=1
            if own_ind:found+=1
            if c:covered+=1
            if own_ind and not c:exclusive+=1
            if c and not own_ind:loss[a[key][0]["first_loss"] if a[key] else "unknown"]+=1
            c_times=[r["published"] for r in c if r["exact"] is True and type(r["published"]) is int]
            if not c_times:continue
            ct=min(c_times)
            first=lambda field:min((r[field] for r in own_ind if r["exact"] is True and type(r[field]) is int),default=None)
            ev,dr=first("evidence"),first("draft")
            if ev is not None:evidence_leads.append(ct-ev)
            if dr is not None:draft_leads.append(ct-dr)
            if own_ind and (ev is None or dr is None or ct-dr<0):loss[own_ind[0]["first_loss"]]+=1
        out[stage]=dict(independent_found=found,exclusive=exclusive,control_only=control_only,control_events=covered,excluded=excluded,
            evidence_pairs=len(evidence_leads),draft_pairs=len(draft_leads),median_evidence_lead_sec=median(evidence_leads) if evidence_leads else None,
            median_draft_lead_sec=median(draft_leads) if draft_leads else None,first_losses=dict(loss))
    return dict(method="competition_blind_fixture_v1",synthetic=True,stages=out,publication_ready=False)
