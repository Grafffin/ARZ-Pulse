"""Local read-through inventory for editorial history: no live inserts.
Caller supplies already opened read-only connections and verified public peers.
No text bodies, model calls, network, or private data are returned.
"""
from collections import Counter
DAY=86400

def merged_inventory(live, history, verified_peers, start, end, cap=50000):
    peers=sorted(set(verified_peers))
    if not peers or len(peers)>512 or any(type(p) is not int or p>=-1000000000000 for p in peers):
        raise ValueError("explicit verified public peer set required")
    if not 0<end-start<=7*DAY or not 1<=cap<=50000:
        raise ValueError("bounded weekly inventory required")
    marks=",".join("?" for _ in peers)
    # Include deletions even outside the time window: no resurrection.
    dead=set(live.execute(f"SELECT chat,id FROM message_lifecycle WHERE deleted=1 AND chat IN ({marks}) LIMIT ?",(*peers,cap+1)))
    a=list(live.execute(f"SELECT chat,id,ts FROM messages WHERE chat IN ({marks}) AND ts BETWEEN ? AND ? ORDER BY ts DESC LIMIT ?",(*peers,start,end,cap+1)))
    b=list(history.execute(f"SELECT peer,mid,published_ts FROM post WHERE peer IN ({marks}) AND published_ts BETWEEN ? AND ? ORDER BY published_ts DESC LIMIT ?",(*peers,start,end,cap+1)))
    if len(a)>cap or len(b)>cap or len(dead)>cap:
        return dict(status="capped",live_rows=min(len(a),cap),historical_rows=min(len(b),cap),exact_union=None)
    hot={(peer,mid) for peer,mid,_ in a}-dead
    historic={(peer,mid) for peer,mid,_ in b}-dead
    all_ids=hot|historic
    per_peer=Counter(p for p,_ in all_ids)
    return dict(status="observed",window_start=start,window_end=end,live_unique=len(hot),historical_unique=len(historic),overlap=len(hot&historic),historical_extra=len(historic-hot),excluded_deleted=len(({(p,m) for p,m,_ in a}|{(p,m) for p,m,_ in b})&dead),exact_union=len(all_ids),public_channels_with_data=len(per_peer),public_channels_verified=len(peers))
