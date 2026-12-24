"""P28 local orchestration of the case's exact current fixture dependencies.

This is a private synthetic projection, not a real-data adapter. Candidate
pointers remain separate from supported statements and confirmed game context.
"""
from __future__ import annotations
from copy import deepcopy
from cases.brief import validate_packet,digest
from cases.context.index import LocalContextIndex,binding
from cases.context.temporal import roles_at,assets_at,lists_at
from cases.context.valuation import estimate
from cases.research.discovery import discover

def _current(snapshot,tokens,as_of):
    s=deepcopy(snapshot)
    if s.get("mode")!="synthetic" or s["as_of"]>as_of:raise ValueError("fixture_snapshot_time")
    for e in s["evidence"]:
        if e["state"]=="current" and tokens.get(e["doc_key"])!=e["revision_token"]:e["state"]="withdrawn"
    return s

def project_context(packet,current_tokens,anchor,snapshots,*,event_at,as_of,list_metadata=(),targets=(),trades=()):
    if packet.get("mode")!="synthetic" or not isinstance(snapshots,list) or len(snapshots)>64:
        raise ValueError("synthetic_context_only")
    validate_packet(packet,current_tokens)
    if packet["input_digest"]!=digest({k:v for k,v in packet.items() if k not in ("as_of","revision","input_digest")}):
        raise ValueError("packet_digest_mismatch")
    if type(event_at) is not int or type(as_of) is not int or not 0<event_at<=as_of or as_of-event_at>=366*86400:raise ValueError("bounded_event_date")
    char=packet.get("character_ref") or {};server=packet.get("server") or {}
    a=_current(anchor,current_tokens,as_of)
    proof,_=binding(a)
    expected=(packet["trigger"]["anchor"],server.get("key"),char.get("ref"),char.get("game_id"))
    # Anchor also has to match the packet evidence, not just its subject fields.
    packet_ev={e["id"]:e for e in packet["evidence"] if e["state"]=="current"}
    anchor_tokens={packet_ev[r]["revision_token"] for r in char.get("evidence_refs",[]) if r in packet_ev}
    matched=proof and proof["key"]==expected and char.get("method")=="stable_game_id" and set(proof["proof_tokens"])==anchor_tokens
    idx=LocalContextIndex([_current(s,current_tokens,as_of) for s in snapshots] if matched else [])
    if not matched:
        # Force explicit missing identity; never run category discovery from a
        # different case or reused alias.
        a["subject"]["method"]="unresolved"
    candidates=discover(idx,a,from_utc=max(0,as_of-366*86400+1,event_at-365*86400),to_utc=as_of+1)
    roles=roles_at(idx,a,event_at=event_at,as_of=as_of)
    assets=assets_at(idx,a,event_at=event_at,as_of=as_of)
    lists=lists_at(idx,a,list(list_metadata),event_at=event_at,as_of=as_of)
    values=estimate(idx,a,list(targets),[t for t in trades if isinstance(t,dict) and t.get("source_token") in set(current_tokens.values())],date=event_at,as_of=as_of)
    missing=[]
    for category,row in candidates["categories"].items():
        if not row["pointers"]:missing.append(dict(field=category,reason=row["status"]))
        elif row["truncated"]:missing.append(dict(field=category,reason="bounded_candidates_truncated"))
    if not matched:missing.append(dict(field="game_identity",reason="identity_unresolved"))
    if lists.get("missing_metadata"):missing.append(dict(field="list_row_metadata",reason="not_attested"))
    if values.get("known_owned",0)>values.get("estimated",0):missing.append(dict(field="asset_valuation",reason="ownership_or_sample_incomplete"))
    # Conservative reverse dependency set: exact current local tokens. An
    # update to even an absent candidate category can stale this projection.
    out=dict(schema="case_context_projection.v1",case_id=packet["case_id"],revision=packet["revision"],input_digest=packet["input_digest"],token_digest=digest(current_tokens),
             source_tokens=sorted(set(current_tokens.values())),candidates=candidates,role_context=roles,asset_context=assets,list_context=lists,valuation=values,
             missing=missing,publication_ready=False,model_used=False,scope="synthetic_only")
    out["projection_digest"]=digest(out)
    return out

def execute_local(queue,job,packet,current_tokens,anchor,snapshots,*,now,event_at,as_of,**context):
    if not isinstance(job,dict) or job.get("kind")!="search_local_case_index" or job.get("state")!="running":raise ValueError("unsupported_local_job")
    if (job["case_id"],job["revision"],job["input_digest"],job["token_digest"])!=(packet["case_id"],packet["revision"],packet["input_digest"],digest(current_tokens)):
        return None
    projection=project_context(packet,current_tokens,anchor,snapshots,event_at=event_at,as_of=as_of,**context)
    categories=projection["candidates"]["categories"]
    counts={k:len(v["pointers"]) for k,v in categories.items()}
    status="candidates_found" if any(counts.values()) else "identity_unresolved" if any(v["status"]=="identity_unresolved" for v in categories.values()) else "unknown"
    if not queue.finish(job["id"],job["lease"],now,result=dict(projection_digest=projection["projection_digest"],status=status,counts=counts)):
        return None
    return projection
