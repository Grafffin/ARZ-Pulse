"""P17 dependency map for private current complaint projections.

Do not persist/cache a verdict independently of its active evidence. The
stable token excludes only display clock, not source membership, missing
fields, conflict, labels, or the exact observed current tokens.
"""
from __future__ import annotations

import hashlib
import json
import re

TOKEN=re.compile(r"[0-9a-f]{64}")
REF=re.compile(r"[0-9a-f]{24}")


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def dependency_map(card):
    if (not isinstance(card,dict) or card.get("schema")!="complaint_research_dto.v1" or
            card.get("publication_ready") is not False or
            card.get("digest")!=digest({k:v for k,v in card.items() if k!="digest"})):
        raise ValueError("invalid_dto")
    sources={}
    for s in card["sources"]:
        token=s.get("source_token")
        if not isinstance(token,str) or not TOKEN.fullmatch(token) or token in sources:
            raise ValueError("invalid_source_token")
        sources[token]=s["url"]
    facts={}
    for fact in card["facts"]:
        token,ref=fact["source_token"],fact["ref"]
        if token not in sources or fact["source_url"]!=sources[token] or not isinstance(ref,str) or not REF.fullmatch(ref) or ref in facts:
            raise ValueError("unbound_fact")
        facts[ref]=[token]
    for check in card["review_checks"]:
        if not set(check["source_tokens"])<=set(sources):
            raise ValueError("unbound_review_check")
    change=card["change"]
    if change:
        from .reply_change import valid_reply_change
        if not valid_reply_change(change,card):raise ValueError("unbound_change")
    if card.get("followup") is not None:
        from .selected_reply_followup import valid_followup
        if not valid_followup(card["followup"],card):raise ValueError("unbound_followup")
    # 'All' is a conservative dependency: even an empty original/answer can
    # change after a newly observed response. The whole source membership and
    # current revision are bound by the token, so absence is not a permanent fact.
    all_tokens=sorted(sources)
    payload={k:v for k,v in card.items() if k not in ("digest","as_of")}
    return dict(schema="complaint_projection_dependencies.v1",event_id=card["event_id"],revision=card["revision"],
                projection_token=digest(payload),source_tokens=all_tokens,
                fields={"headline":all_tokens,"why_interesting":all_tokens,"next_check":all_tokens,
                        "missing":all_tokens,"review_checks":all_tokens,"change":[] if change is None else [change["current_token"]]},
                fact_dependencies=facts,authority_verified=False,publication_ready=False)


def still_current(app,c,previous,now):
    """Requery the current evidence snapshot; no stale payload on late result."""
    if not isinstance(previous,dict) or previous.get("schema")!="complaint_projection_dependencies.v1":return False
    from .observed import read_complaint_dto
    try:
        current=read_complaint_dto(app,c,previous["event_id"],previous["revision"],now)
        return bool(current and dependency_map(current)==previous)
    except (ValueError,KeyError,TypeError):
        return False
