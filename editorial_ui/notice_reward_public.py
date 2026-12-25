"""G04 report evidence from already retained verified public channels.

Lazy, snapshot-scoped, bounded; no joining, API retrieval, account or real
identity inference. Explicit game result IDs are deduplicated across sources
but independent receipt is never established by publication count.
"""
import collections,hashlib
from .notice_reward_observations import header_target,parse_report,relation,RETENTION,MAX_REPORT_LOOKUPS
from .radar_intake import public_peer_selection
MAX_PUBLIC_ROWS=1024

def public_scope(peer):
    return hashlib.sha256(("reward_public_peer.v1:"+str(peer)).encode()).hexdigest()[:32]

def collect_public_reports(app,c,now,anchor_peer):
    from cases.brief.observed import _require_snapshot
    from cases.brief.official_notice import _read_notice_observation
    from .official_notice import notice_key
    from .official_notice_corrections import source_token
    _require_snapshot(c,now)
    peers,capped,ambiguous=public_peer_selection(app,c)
    if capped:return {},True
    peers={p:h for p,h in peers.items() if p!=anchor_peer}
    if not peers:return {},bool(ambiguous)
    per,extra=divmod(MAX_PUBLIC_ROWS,len(peers));limited=bool(ambiguous)
    targets=collections.defaultdict(list)
    for i,(peer,handle) in enumerate(sorted(peers.items())):
        budget=per+int(i<extra)
        if not budget:limited=True;continue
        batch=c.execute("""SELECT m.id,m.ts,substr(coalesce(m.text,''),1,16001),l.revision,l.deleted,l.edit_ts
            FROM (SELECT id,chat,ts,text FROM messages WHERE chat=? ORDER BY id DESC LIMIT ?) m
            LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id ORDER BY m.id DESC""",(peer,budget+1))
        for j,(mid,ts,body,rev,deleted,edit) in enumerate(batch):
            if j>=budget:limited=True;break
            if (type(mid) is not int or not 1<=mid<=2**31-1 or type(ts) is not int or not now-RETENTION<ts<=now
                or type(rev) is not int or not 1<=rev<=2**31-1 or type(deleted) is not int or deleted!=0
                or type(edit) is not int or not 0<=edit<=now or edit and edit<ts or rev>1 and not edit):continue
            target=header_target(body)
            if target is None:continue
            url=f"https://t.me/{handle.casefold()}/{mid}"
            if app.editorial_tg_url(url)!=(handle.casefold(),mid):continue
            key=notice_key(anchor_peer,target)
            # Native IDs are local to peer; do NOT compare mid to target.
            meta=dict(url=url,revision=rev,source_token=source_token(peer,mid,ts,rev,edit,body),source_date=ts,
                      edit_date=edit or None,source_class="public_channel_report",source_scope=public_scope(peer))
            targets[key].append((meta,body))
        batch.close()
    if not targets:return {},limited
    queues=[(key,collections.deque(sorted(values,key=lambda x:(-x[0]["source_date"],x[0]["url"]))))
        for key,values in sorted(targets.items(),key=lambda x:(-max(r[0]["source_date"] for r in x[1]),x[0]))]
    by={};old={};attempts=0
    servers={r["server"] for r in app.EXT_FORUM_CONFIG.values() if isinstance(r,dict) and isinstance(r.get("server"),str)}
    while queues and attempts<MAX_REPORT_LOOKUPS:
        later=[]
        for key,q in queues:
            if attempts>=MAX_REPORT_LOOKUPS:later.append((key,q));continue
            meta,body=q.popleft()
            if q:later.append((key,q))
            attempts+=1
            if key not in old:old[key]=_read_notice_observation(app,c,key,None,now,anchor_peer)
            a=old[key]
            if not a or a["parsed"]["rule_id"]!="G04" or a["source_date"]>=meta["source_date"]:continue
            p=a["parsed"];f={k:x["value"] for k,x in p["reported_fields"].items()}
            report=parse_report(body,servers);why=None
            if report and (report["server"],report["label"],report["reward_kind"])!=(p["server"],p["label"],p["reward_kind"]):continue
            if a["edit_date"] is not None and a["edit_date"]>=meta["source_date"]:why="prior_list_revision_unknown"
            elif not report:why="report_wording_unsupported"
            elif not {"reward_container_id","reward_version"}<=set(f):why="container_identity_unverified"
            elif any(report[k]!=f[k] for k in ("reward_container_id","reward_version")):continue
            val=by.setdefault(key,dict(rows=[],unresolved=[],lookup_limited=False))
            s=dict(meta,target_revision=a["revision"],target_source_token=a["source_token"])
            if why:val["unresolved"].append(dict(s,reason=why))
            else:val["rows"].append(dict(s,**report,list_relation=relation(f["reward_list"],report["reward"])))
        queues=later
    # Max one deferred public pointer per target. No extra target reads.
    for key,q in queues:
        val=by.setdefault(key,dict(rows=[],unresolved=[],lookup_limited=False))
        val["lookup_limited"]=True;val["uninspected"]=q[0][0]
    return by,limited

def for_case(by,key,observation,limited):
    x=by.get(key,{})
    rows=[r for r in x.get("rows",[]) if r["target_source_token"]==observation["source_token"]]
    pointers=[r for r in x.get("unresolved",[]) if r["target_source_token"]==observation["source_token"]]
    u=x.get("uninspected")
    if u and observation["source_date"]<u["source_date"]:
        pointers.append(dict(u,target_revision=observation["revision"],target_source_token=observation["source_token"],reason="report_lookup_limited"))
    return rows,pointers,bool(limited or x.get("lookup_limited",False))
