"""F11 exact same-version/scenario test reports from retained public text."""
import collections
from dataclasses import dataclass
from .notice_patch_fix import header_target,parse_test
from .notice_reward_public import public_scope
from .radar_intake import public_peer_selection
MAX_SCAN=1024
MAX_LOOKUPS=12
RETENTION=3*86400
POINTER_REASONS={"test_wording_unsupported","fix_version_unverified","test_conditions_mismatch","prior_fix_revision_unknown","test_lookup_limited"}

@dataclass(frozen=True)
class LinkedReportPool:
    app: object
    connection: object
    now: int
    anchor_peer: int
    targets: dict
    limited: bool

def scan_public_linked_posts(app,c,now,anchor_peer):
    from cases.brief.observed import _require_snapshot
    from cases.brief.official_notice import _read_notice_observation
    from .official_notice import notice_key,HANDLE
    from .official_notice_corrections import source_token
    from .notice_speed import header_target as speed_header
    _require_snapshot(c,now)
    peers,capped,ambiguous=public_peer_selection(app,c)
    limited=bool(capped or ambiguous)
    if capped:peers={anchor_peer:HANDLE}
    if not peers:return LinkedReportPool(app,c,now,anchor_peer,{"F11":{},"G02":{}},limited)
    per,extra=divmod(MAX_SCAN,len(peers));targets={"F11":collections.defaultdict(list),"G02":collections.defaultdict(list)}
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
            kind="F11";target=header_target(body)
            if target is None:kind="G02";target=speed_header(body)
            if target is None or peer==anchor_peer and target>=mid:continue
            url=f"https://t.me/{handle.casefold()}/{mid}"
            if app.editorial_tg_url(url)!=(handle.casefold(),mid):continue
            key=notice_key(anchor_peer,target)
            meta=dict(url=url,revision=rev,source_token=source_token(peer,mid,ts,rev,edit,body),source_date=ts,edit_date=edit or None,
                      source_class="official_peer" if peer==anchor_peer else "public_channel_report",
                      source_scope=key.split(":")[1] if peer==anchor_peer else public_scope(peer))
            targets[kind][key].append((meta,body))
        batch.close()
    return LinkedReportPool(app,c,now,anchor_peer,targets,limited)

def collect(app,c,now,anchor_peer,*,kind="F11",snapshot=None):
    from cases.brief.observed import _require_snapshot
    from cases.brief.official_notice import _read_notice_observation
    from . import notice_speed as speed
    _require_snapshot(c,now)
    if kind not in ("F11","G02"):raise ValueError("invalid_linked_report_kind")
    pool=scan_public_linked_posts(app,c,now,anchor_peer) if snapshot is None else snapshot
    if not isinstance(pool,LinkedReportPool) or pool.app is not app or pool.connection is not c or pool.now!=now or pool.anchor_peer!=anchor_peer:raise ValueError("unbound_linked_report_pool")
    targets=pool.targets[kind];limited=pool.limited
    queues=[(key,collections.deque(sorted(values,key=lambda x:(-x[0]["source_date"],x[0]["url"]))))
        for key,values in sorted(targets.items(),key=lambda x:(-max(r[0]["source_date"] for r in x[1]),x[0]))]
    by={};old={};attempts=0
    servers={r["server"] for r in app.EXT_FORUM_CONFIG.values() if isinstance(r,dict) and isinstance(r.get("server"),str)}
    while queues and attempts<MAX_LOOKUPS:
        later=[]
        for key,q in queues:
            if attempts>=MAX_LOOKUPS:later.append((key,q));continue
            meta,body=q.popleft()
            if q:later.append((key,q))
            attempts+=1
            if key not in old:old[key]=_read_notice_observation(app,c,key,None,now,anchor_peer)
            a=old[key]
            if not a or a["parsed"]["rule_id"]!=kind or a["source_date"]>=meta["source_date"]:continue
            p=a["parsed"];f={k:x["value"] for k,x in p["reported_fields"].items()};report=(parse_test(body,servers) if kind=="F11" else speed.parse_report(body,servers));why=None
            if report and (report["server"],report["label"])!=(p["server"],p["label"]):continue
            if kind=="F11":
                if a["edit_date"] is not None and a["edit_date"]>=meta["source_date"]:why="prior_fix_revision_unknown"
                elif not report:why="test_wording_unsupported"
                elif "fix_versions" not in f:why="fix_version_unverified"
                elif report["version"]!=f["fix_versions"]["after"] or any(report[k]!=f[k] for k in ("fix_scenario","fix_problem")):why="test_conditions_mismatch"
            elif a["edit_date"] is not None and a["edit_date"]>=meta["source_date"]:why="prior_speed_revision_unknown"
            elif not report:why="speed_wording_unsupported"
            else:why=speed.compare_report(f,report)
            val=by.setdefault(key,dict(rows=[],unresolved=[],lookup_limited=False))
            s=dict(meta,target_revision=a["revision"],target_source_token=a["source_token"])
            if why:val["unresolved"].append(dict(s,reason=why))
            elif kind=="F11":val["rows"].append(dict(s,**report,outcome="reported_reproduction" if report["failures"] else "reported_no_reproduction"))
            else:val["rows"].append(dict(s,**report,relation=speed.report_relation(f["speed_claim"],report["speed_runs"])))
        queues=later
    for key,q in queues:
        val=by.setdefault(key,dict(rows=[],unresolved=[],lookup_limited=False))
        val["lookup_limited"]=True;val["uninspected"]=q[0][0]
    return by,limited

def result(rows,pointers,limited,fix_state):
    state=("reported_reproduction_after_fix_claim" if fix_state=="claimed_fixed" and any(r["failures"]>0 for r in rows) else
           "review_required" if pointers else "bounded_coverage" if limited else "reported_tests" if rows else "no_comparable_reports")
    return dict(schema="fix_test_review.v1",rows=rows,unresolved=pointers,scan_limited=bool(limited),state=state,
                public_channel_count=len({r["source_scope"] for r in rows if r["source_class"]=="public_channel_report"}),
                implementation_verified=False,independent_confirmation=False,publication_ready=False)

def for_case(by,key,observation,limited):
    x=by.get(key,{})
    rows=[r for r in x.get("rows",[]) if r["target_source_token"]==observation["source_token"]]
    pointers=[r for r in x.get("unresolved",[]) if r["target_source_token"]==observation["source_token"]]
    u=x.get("uninspected")
    if u and observation["source_date"]<u["source_date"]:
        pointers.append(dict(u,target_revision=observation["revision"],target_source_token=observation["source_token"],reason="test_lookup_limited"))
    rows.sort(key=lambda r:(r["source_date"],r["url"]));pointers.sort(key=lambda r:(r["source_date"],r["url"]))
    return result(rows,pointers,bool(limited or x.get("lookup_limited",False)),observation["parsed"]["fix_state"])
