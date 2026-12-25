"""Explicit single-RPC forward catch-up bridge for verified public channels.
Request factory and response normalization are supplied by the actual Telethon
adapter; fake transport tests do not establish that runtime compatibility.
"""
from ops import tg_adaptive_policy as policy
PAGE=100

def history_request(factory, input_peer, peer, cursor, verify_peer, public_gate, limit=PAGE):
    if type(cursor) is not int or cursor<=0 or not 1<=limit<=PAGE:raise ValueError("established cursor required")
    if not public_gate(peer) or verify_peer(input_peer)!=peer:raise ValueError("unverified input peer")
    # Telegram documents offset_id + negative add_offset for newer messages.
    # min_id is strict; never jump cursor to newest or use offset count.
    return factory(peer=input_peer,offset_id=cursor,offset_date=None,add_offset=-limit,
                   limit=limit,max_id=0,min_id=cursor,hash=0)

async def apply_page(*,messages,peer,cursor,limit,verify_peer,public_gate,normalize,store,advance,metric,observed_at):
    """Validate whole descending response, then persist oldest-to-newest.
    store/metric/advance are local callbacks (no RPC). At each failure keep the
    cursor at the last confirmed committed message; idempotent replay is safe.
    """
    if type(cursor) is not int or cursor<=0 or not 1<=limit<=PAGE:raise ValueError("cursor or page")
    if not public_gate(peer):return {"state":"scope_changed","cursor":cursor,"processed":0}
    if len(messages)>limit:raise ValueError("oversized page")
    ids=[getattr(m,"id",None) for m in messages]
    if any(type(i) is not int or i<=cursor for i in ids) or ids!=sorted(set(ids),reverse=True):
        raise ValueError("invalid descending response/order")
    # Invalid/foreign placeholders cannot be silently skipped.
    if any(verify_peer(getattr(m,"peer_id",None))!=peer for m in messages):
        raise ValueError("foreign response")
    normalized=[normalize(m) for m in reversed(messages)]
    if [getattr(m,"id",None) for m in normalized]!=list(reversed(ids)):
        raise ValueError("normalizer changed identity")
    count=0
    for m in normalized:
        if not public_gate(peer):return {"state":"scope_changed","cursor":cursor,"processed":count}
        if not await store(peer,m):return {"state":"store_pending","cursor":cursor,"processed":count}
        if not await metric(peer,m.id,policy.measure(m,observed_at)):return {"state":"metric_pending","cursor":cursor,"processed":count}
        # The primary store is already durable. A failed compare-and-swap means
        # another actor advanced the source: stop and reload rather than regress.
        if not await advance(peer,cursor,m.id):return {"state":"cursor_changed","cursor":cursor,"processed":count}
        cursor=m.id;count+=1
    return {"state":"continuation" if len(messages)==limit else "complete","cursor":cursor,"processed":count}
