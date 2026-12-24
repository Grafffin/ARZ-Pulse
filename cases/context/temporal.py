"""P23–P25 synthetic case-local temporal projections.

Use only K2-validated index candidates. No name search, actual source adapter,
person profile, or conversion of game assets into real money. All outputs are
fixture-only; absent evidence and truncated query are unknown.
"""
from __future__ import annotations
from collections import defaultdict
from .index import LocalContextIndex
from cases.brief.dependencies import digest

YEAR=366*86400


def _rows(index,anchor,kind,as_of):
    if not isinstance(index,LocalContextIndex) or type(as_of) is not int or not 1<=as_of<4102444800:
        raise ValueError("fixture_index_and_time_required")
    result=index.lookup(anchor,kind=kind,from_utc=max(0,as_of-YEAR+1),to_utc=as_of+1)
    if result["status"]=="identity_unresolved" or result.get("truncated"):
        return None
    return [r for r in result["candidates"] if r["candidate"]["occurred_at"]["utc"]<=as_of]


def _at(rows,key,when,positive,negative):
    """Explicit point/interval + latest incompatible observation; no open end."""
    applicable=[r for r in rows if r["candidate"]["occurred_at"]["utc"]<=when]
    if not applicable:return dict(state="unknown",refs=[])
    valid=[r for r in applicable if r["interval"][0]<=when<r["interval"][1]
           and key(r) in positive and r["candidate_claim_state"]=="verified"]
    # Later report may make a verified state disputed but cannot prove removal.
    blockers=[r for r in applicable if key(r) in negative and
              any(r["candidate"]["occurred_at"]["utc"]>=v["candidate"]["occurred_at"]["utc"] for v in valid)]
    if blockers:
        refs=sorted({r["claim_id"] for r in valid+blockers})
        verified=all(r["candidate_claim_state"]=="verified" for r in blockers)
        same_time=any(b["candidate"]["occurred_at"]["utc"]==v["candidate"]["occurred_at"]["utc"] for b in blockers for v in valid)
        return dict(state="ended" if verified and not same_time else "conflict_or_unverified",refs=refs)
    if valid:return dict(state="verified_at_date_fixture",refs=sorted({r["claim_id"] for r in valid}))
    return dict(state="unknown",refs=[])


def _latest(rows,at):
    rows=[r for r in rows if r["candidate"]["occurred_at"]["utc"]<=at]
    if not rows:return []
    latest=max(r["candidate"]["occurred_at"]["utc"] for r in rows)
    return [dict(claim_id=r["claim_id"],value=r["candidate"]["value"],
                 occurred_at=latest,interval=r["interval"],claim_state=r["candidate_claim_state"])
            for r in rows if r["candidate"]["occurred_at"]["utc"]==latest]


def roles_at(index,anchor,*,event_at,as_of):
    if not 0<event_at<=as_of or as_of-event_at>=YEAR:raise ValueError("bounded_event_date")
    roles=_rows(index,anchor,"role",as_of);achievements=_rows(index,anchor,"achievement",as_of)
    if roles is None or achievements is None:return dict(state="unknown",roles=[],achievements=[],publication_ready=False)
    groups=defaultdict(list)
    for r in roles:
        v=r["candidate"]["value"];groups[(v["organization"],v["role_game"])].append(r)
    result=[]
    for (org,role),rows in sorted(groups.items(),key=lambda x:str(x[0])):
        key=lambda r:r["candidate"]["value"]["state"]
        result.append(dict(organization=org,role=role,at_event=_at(rows,key,event_at,{"held","appointed"},{"left"}),
                           at_as_of=_at(rows,key,as_of,{"held","appointed"},{"left"}),latest_known=_latest(rows,as_of)))
    awards=[dict(claim_id=r["claim_id"],value=r["candidate"]["value"],
                 occurred_at=r["candidate"]["occurred_at"]["utc"],
                 state=r["candidate_claim_state"],before_event=r["candidate"]["occurred_at"]["utc"]<=event_at)
            for r in achievements]
    return dict(state="fixture_only",roles=result,achievements=awards,publication_ready=False)


def assets_at(index,anchor,*,event_at,as_of):
    if not 0<event_at<=as_of or as_of-event_at>=YEAR:raise ValueError("bounded_event_date")
    rows=_rows(index,anchor,"asset_relation",as_of)
    if rows is None:return dict(state="unknown",assets=[],publication_ready=False)
    groups=defaultdict(list)
    for r in rows:
        v=r["candidate"]["value"];groups[(v["asset_type"],v["asset_game_id"])].append(r)
    output=[]
    for (kind,asset_id),group in sorted(groups.items()):
        key=lambda r:r["candidate"]["value"]["relation"]
        # Bid, listing, auction win are events, never acquisition. A rental
        # conflicts with a possible holding; no later transition is inferred.
        def state(when):
            return _at(group,key,when,{"owned"},{"rented","transferred"})
        output.append(dict(asset_type=kind,asset_game_id=asset_id,at_event=state(event_at),
                           at_as_of=state(as_of),latest_known=_latest(group,as_of),
                           events=[dict(claim_id=r["claim_id"],relation=key(r),occurred_at=r["candidate"]["occurred_at"]["utc"],
                                        claim_state=r["candidate_claim_state"],source_tokens=r["source_tokens"]) for r in group]))
    return dict(state="fixture_only",assets=output,publication_ready=False)


LIST_META={"claim_id","list_id","row_id","edition","list_kind","scope","organization","source_tokens","restriction","observed_at","proof"}
def list_metadata_digest(meta):
    return digest({k:v for k,v in meta.items() if k!="proof"})

def lists_at(index,anchor,metadata,*,event_at,as_of):
    """Exact fixture row/edition metadata, never infer exclusion from absence.

    Metadata is a separate synthetic typed observation; its proof digest binds
    the exact row and K2 source tokens. No real list adapter is installed.
    """
    if not 0<event_at<=as_of or as_of-event_at>=YEAR or not isinstance(metadata,list) or len(metadata)>80:raise ValueError("bounded_list_fixture")
    rows=_rows(index,anchor,"list_entry",as_of)
    if rows is None:return dict(state="unknown",entries=[],publication_ready=False)
    by_claim=defaultdict(list)
    for m in metadata:
        if not isinstance(m,dict) or set(m)!=LIST_META or m["proof"]!=list_metadata_digest(m):continue
        if not all(isinstance(m[k],str) and 0<len(m[k])<=100 for k in ("claim_id","list_id","row_id","edition","list_kind","scope","restriction")):continue
        if type(m["observed_at"]) is not int or not 0<m["observed_at"]<=as_of:continue
        by_claim[m["claim_id"]].append(m)
    groups=defaultdict(list);missing=0
    for r in rows:
        v=r["candidate"]["value"]
        links=by_claim[r["claim_id"]]
        links=[m for m in links if m["scope"]==v["scope"] and m["organization"]==v["organization"] and m["list_kind"]==v["list_label"] and m["source_tokens"]==r["source_tokens"] and m["observed_at"]>=r["candidate"]["occurred_at"]["utc"]]
        if len(links)!=1:missing+=1;continue
        m=links[0];groups[(m["list_id"],m["row_id"],m["list_kind"],m["scope"],m["organization"])].append((r,m))
    entries=[]
    for (list_id,row_id,kind,scope,org),items in sorted(groups.items(),key=lambda x:str(x[0])):
        group=[r for r,_ in items]
        key=lambda r:r["candidate"]["value"]["state"]
        def state(when):
            return _at(group,key,when,{"included"},{"excluded","expired"})
        entries.append(dict(list_id=list_id,row_id=row_id,list_kind=kind,scope=scope,organization=org,
                            at_event=state(event_at),at_as_of=state(as_of),latest_known=_latest(group,as_of),
                            editions=sorted({m["edition"] for _,m in items}),restrictions=sorted({m["restriction"] for _,m in items})))
    return dict(state="fixture_only",entries=entries,missing_metadata=missing,publication_ready=False)
