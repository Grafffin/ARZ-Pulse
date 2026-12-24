"""P22 separate local discovery: bounded candidate pointers even without
existing asset/role mentions. Never transfers a candidate to a verified fact.
"""
from cases.context.index import LocalContextIndex

CATEGORIES=("role","achievement","asset_relation","list_entry")

def discover(index,anchor,*,from_utc,to_utc,per_kind=5):
    if not isinstance(index,LocalContextIndex) or type(per_kind) is not int or not 1<=per_kind<=5:
        raise ValueError("local_fixture_index_only")
    groups={}
    for kind in CATEGORIES:
        result=index.lookup(anchor,kind=kind,from_utc=from_utc,to_utc=to_utc,limit=per_kind)
        # Only exact source pointers, typed category, time and revision tokens.
        # Full evidence remains in the index for a separate validated check.
        groups[kind]=dict(status=result["status"],truncated=result.get("truncated",False),
                          pointers=[{k:r[k] for k in ("claim_id","kind","interval","source_tokens","pointers","identity_proof","state")} for r in result["candidates"]])
    return dict(schema="case_discovery.v1",source="synthetic_local_index",categories=groups,
                model_used=False,publication_ready=False,verified_facts=[])
