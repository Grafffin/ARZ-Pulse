"""Conservative object-scoped editorial use of ARZDATA lookup observations.
A map is unofficial and may be stale/incomplete. Never infer sale, final price,
real identity or past ownership from a current snapshot.
"""
def evidence(claim,lookup):
    # Exact server, kind and game number; internal provider row ID is not interchangeable.
    keys=("server","kind","game_no")
    if any(claim.get(k)!=lookup.get(k) for k in keys):
        return {"status":"scope_mismatch","facts":[],"publication_ready":False}
    base=dict(source=lookup.get("source"),source_url=lookup.get("source_url"),
              observed_at=lookup.get("observed_at"),source_updated=lookup.get("source_updated"),
              authority_verified=False,independent_confirmation=False,publication_ready=False)
    if lookup.get("state")!="observed":
        return dict(base,status="unknown_or_not_listed",facts=[],absence_is_proof=False)
    r=lookup.get("object") or {}
    facts=[]
    for k in ("name","type_name","x","y","owner_nick"):
        if r.get(k) is not None:
            facts.append(dict(field=k,value=r[k],qualification="public_map_current_observation"))
    if r.get("raw_status")=="auction":
        facts.append(dict(field="auction_status",value="auction",qualification="public_map_current_observation"))
    # A nickname missing from the public projection is not proof of an unowned object;
    # a nickname alongside an auction does not prove the auction winner.
    auction_state="observed_on_auction" if r.get("raw_status")=="auction" else "not_established"
    owner_field_status="nickname_displayed" if r.get("owner_nick") is not None else "no_accepted_nickname"
    # A present-day owner can support a contemporaneous game claim; not a historical sale.
    event_time=claim.get("event_time"); observed=lookup.get("observed_at")
    comparison="unknown"
    if type(event_time) is int and type(observed) is int:
        comparison="after_event" if observed>event_time else "at_event_observation" if observed==event_time else "before_event"
    return dict(base,status="observed_game_object",facts=facts,relation_to_event=comparison,
                owner_is_game_nickname=True,auction_state=auction_state,
                owner_field_status=owner_field_status,unowned_verified=False,
                auction_winner_verified=False,sale_verified=False,final_price_verified=False,
                past_owner_verified=False)

def static_business_reference(game_no,observations):
    """Same business geometry/type across independently fetched game servers.
    Never copy owner/name that may be customized, never generalize houses.
    """
    rows=[x for x in observations if x.get("kind")=="business" and x.get("game_no")==game_no and x.get("state")=="observed"]
    unique={}
    for x in rows:
        if type(x.get("server")) is int:unique[x["server"]]=x
    if len(unique)<2:return {"state":"insufficient","game_no":game_no}
    signatures=[(r.get("object",{}).get("type_code"),r.get("object",{}).get("x"),r.get("object",{}).get("y")) for r in unique.values()]
    if any(None in s for s in signatures) or len({s[0] for s in signatures})!=1:
        return {"state":"conflict_or_unknown","game_no":game_no}
    # Public map coordinates are rounded; tolerate <=2 map units maximum distance.
    delta=max(((a[1]-b[1])**2+(a[2]-b[2])**2)**0.5 for a in signatures for b in signatures)
    if delta>2:return {"state":"conflict_or_unknown","game_no":game_no,"max_coordinate_difference":delta}
    sig=signatures[0];names={r.get("object",{}).get("type_name") for r in unique.values()}
    return {"state":"cross_server_static_candidate","game_no":game_no,"servers":sorted(unique),
            "type_code":sig[0],"type_name":next(iter(names)) if len(names)==1 else None,
            "x":sig[1],"y":sig[2],"max_coordinate_difference":delta,"approximate_coordinates":delta>0,"owner_inferred":False,"custom_name_inferred":False,"authority_verified":False,"publication_ready":False}
