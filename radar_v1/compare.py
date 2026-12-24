"""P39 paired offline comparison. Explicit switch, no main-table writes."""
from __future__ import annotations
from itertools import combinations
from signals.early import early_triage
from radar_v1 import RadarSession

def compare_fixture(rows,links,*,now,mode="legacy"):
    if mode not in ("legacy","local_shadow") or not isinstance(rows,list) or len(rows)>100 or any(r["signal"]["source_id"].split(":")[0]!="fixture" for r in rows):
        raise ValueError("fixture_comparison_only")
    import radar
    lookup={(i+1,1):r for i,r in enumerate(rows)}
    accepted=[]
    for key,r in lookup.items():
        score,cats,_=radar.classify(r["text"],False)
        if score>=40 and len(r["text"])>=20:
            accepted.append((*key,r["signal"]["published_at"],r["text"],score,", ".join(cats) or "Другое"))
    groups=radar.group_candidates(accepted,{})
    old=[[lookup[tuple(r[:2])]["signal"]["source_id"] for r in g["rows"]] for g in groups]
    expected={r["signal"]["source_id"]:r["fixture_event"] for r in rows}
    def score(groups):
        present={m for g in groups for m in g};pairs={tuple(sorted(k)) for g in groups for k in combinations(g,2)}
        desired={tuple(sorted(k)) for k in combinations(expected,2) if expected[k[0]]==expected[k[1]]}
        return dict(visible=len(present),missed=len(expected)-len(present),false_merges=len(pairs-desired),missed_links=len(desired-pairs))
    result=dict(mode=mode,legacy=score(old),candidate=None,main_stream_writes=0,publication_ready=False)
    if mode=="local_shadow":
        state=RadarSession(mode="synthetic")
        x=state.advance(dict(now=now,signals=[r["signal"] for r in rows],links=links,engagement=[]))
        new=[[m["source_id"] for m in e["member_keys"]] for e in x["events"] if e["state"]!="withdrawn"]
        result["candidate"]=score(new)
        result["early"]=early_triage([r["signal"] for r in rows],[],now=now)["method"]
    return result
