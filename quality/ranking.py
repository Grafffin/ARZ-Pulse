"""P50/P51 deterministic local rubric; no confidence or synthetic promotion."""
from collections import defaultdict
N_LEVELS={"impact":(0,12,25),"novelty":(0,10,20),"utility":(0,10,20),"rarity":(0,10,20),"context":(0,7,15)}
C_WEIGHTS={"exact_current_fragment":25,"source_role":25,"subject_scope":20,"time_rule":15,"independent_same_content":15}
H_WEIGHTS={"origins":45,"views":30,"engagement":15,"platforms":10}
PRIORITY={"correction","appeal","changed_decision","deadline","mass_event","sanction"}

def score_candidate(x,current_refs):
    if not isinstance(x,dict) or x.get("mode")!="synthetic" or not isinstance(current_refs,set):raise ValueError("fixture_scoring_only")
    refs=set(current_refs)
    n={};notes=[]
    for k,levels in N_LEVELS.items():
        feature=x.get("n",{}).get(k)
        if feature is None:n[k]=0;notes.append(k+":unknown");continue
        value=feature.get("points");proof=feature.get("refs")
        if type(value) is not int or value not in levels or not isinstance(proof,list) or value and (not proof or not set(proof)<=refs):raise ValueError("unbound_news_feature")
        n[k]=value
    claims=[]
    for c in x.get("claims",[]):
        if not isinstance(c,dict) or set(c)!={"id","significant","features"} or type(c["significant"]) is not bool:raise ValueError("claim_feature_shape")
        values={}
        for k,w in C_WEIGHTS.items():
            f=c["features"].get(k)
            if f is None:values[k]=None;continue
            if type(f.get("present")) is not bool or not isinstance(f.get("refs"),list) or f["present"] and (not f["refs"] or not set(f["refs"])<=refs):raise ValueError("claim_feature_unbound")
            values[k]=w if f["present"] else 0
        claims.append(dict(id=c["id"],significant=c["significant"],points=sum(v or 0 for v in values.values()),features=values,incomplete=any(v is None for v in values.values())))
    sig=[c for c in claims if c["significant"]]
    confidence=min((c["points"] for c in sig),default=None)
    h={}
    for k,w in H_WEIGHTS.items():
        f=x.get("h",{}).get(k)
        if f is None or type(f.get("baseline_n")) is not int or f["baseline_n"]<20 or f.get("percentile") is None:continue
        v=f["percentile"]
        if type(v) not in (int,float) or not 0<=v<=100:raise ValueError("hype_percentile")
        h[k]=v
    weight=sum(H_WEIGHTS[k] for k in h);hype=round(sum(H_WEIGHTS[k]*v for k,v in h.items())/weight,3) if weight else None
    blocked=x.get("conflict") is True or x.get("dirty") is True or x.get("available") is not True
    priority=x.get("priority") in PRIORITY
    total=sum(n.values())
    if x.get("withdrawn") is True:lane="skip";reason="withdrawn"
    elif blocked:lane="research" if x.get("direct_evidence") else "watch";reason="critical_gate"
    elif priority or total>=40:lane="research";reason="priority" if priority else "news_value"
    else:lane="watch";reason="insufficient_value"
    if lane=="research" and not blocked and x.get("type_gates_passed") is True and total>=55 and confidence is not None and confidence>=80 and not any(c["incomplete"] for c in sig):
        lane="draft";reason="private_draft_gate"
    return dict(method="editorial_rubric_local_v1",N=total,N_features=n,N_unknown=notes,C=confidence,C_claims=claims,H=hype,H_features=h,H_coverage=weight,
                lane=lane,reason=reason,priority=priority,publication_ready=False)

def rank(rows,limit=10):
    if not isinstance(rows,list) or len(rows)>500 or type(limit) is not int or not 1<=limit<=50:raise ValueError("rank_bounds")
    unique={}
    def key(r):
        score=r["score"]
        return (0 if r["priority"]=="correction" else 1 if r["priority"]=="deadline" else 2 if score["priority"] else 3,
                -score["N"],-r["observed_at"],-(score["H"] if score["H"] is not None else -1),r["event_id"],-r["revision"])
    versions=defaultdict(list)
    for r in rows:versions[r["event_id"]].append(r)
    for eid,items in versions.items():
        revision=max(r["revision"] for r in items)
        latest=[r for r in items if r["revision"]==revision]
        # Never resurface an older good score after withdrawal or choose
        # between contradictory payloads for the same current revision.
        if any(r!=latest[0] for r in latest) or latest[0]["score"]["lane"]=="skip":continue
        unique[eid]=latest[0]
    ordered=sorted(unique.values(),key=key)
    chosen=[];deferred=[];counts=defaultdict(int)
    for r in ordered:
        if r["priority"]=="correction" or counts[r["kind"]]<3:
            chosen.append(r);counts[r["kind"]]+=1
        else:deferred.append(r)
    return (chosen+deferred)[:limit]
