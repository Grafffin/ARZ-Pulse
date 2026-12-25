"""G04 exact linked reports of game reward occurrence, not game telemetry.

Only current already-retained public text in the verified official peer.
No player/account identity, no counting openings from messages, no odds.
"""
import collections,re
from . import notice_rewards as reward
from .notice_item_change import VERSION,ITEM_ID

HEADER=re.compile(r"Наблюдение к публикации: https://t\.me/arizona_rpcom/([1-9][0-9]{0,9})")
MAX_REPORT_LOOKUPS=12
RETENTION=3*86400
RELATIONS={"listed_id_and_name","same_name_id_unknown","listed_id_name_differs","not_in_retained_list"}
POINTER_REASONS={"report_wording_unsupported","container_identity_unverified","prior_list_revision_unknown","report_lookup_limited"}

def header_target(body):
    if not isinstance(body,str) or not 1<=len(body)<=16000:return None
    lines=body.strip(" \t\r\n").splitlines()
    m=HEADER.fullmatch(lines[0]) if lines else None
    return int(m[1]) if m and int(m[1])<=2**31-1 else None

def parse_report(body,servers):
    from .official_notice import LABEL
    if not isinstance(body,str) or not 1<=len(body)<=16000:return None
    lines=body.strip(" \t\r\n").splitlines()
    if len(lines)!=6 or header_target(body) is None or any(len(x)>180 or not x for x in lines):return None
    m=re.fullmatch(rf"На сервере ([A-Za-z][A-Za-z -]{{0,39}}) (?:заявлено выпадение из кейса «({LABEL})»|сообщено о награде события «({LABEL})»)\.?",lines[1])
    if not m or m[1] not in servers:return None
    label=m[2] or m[3]
    if not reward._label_ok(label):return None
    kind="case" if m[2] else "event";fields={}
    for line in lines[2:]:
        if (p:=reward.parse_field(line,kind)) and p[0] in ("reward_container_id","reward_version"):k,v=p
        elif (p:=re.fullmatch(r"ID игрового результата: ([1-9][0-9]{0,9})",line)) and int(p[1])<=2**31-1:k,v="result_id",int(p[1])
        elif line.startswith("Награда: ") and (v:=reward.parse_reward(line[9:])) and v["item_id"] is not None:k="reward"
        else:return None
        if k in fields:return None
        fields[k]=v
    if set(fields)!={"reward_container_id","reward_version","result_id","reward"}:return None
    return dict(server=m[1],label=label,reward_kind=kind,**fields)

def relation(listed,observed):
    if not reward.valid_rewards(listed) or not reward.valid_rewards([observed]) or observed["item_id"] is None:raise ValueError("invalid_reward_report_item")
    by_id=next((x for x in listed if x["item_id"]==observed["item_id"]),None)
    if by_id:return "listed_id_and_name" if by_id["label"]==observed["label"] else "listed_id_name_differs"
    by_label=next((x for x in listed if x["label"]==observed["label"]),None)
    return "same_name_id_unknown" if by_label and by_label["item_id"] is None else "not_in_retained_list"

def groups(rows):
    by=collections.defaultdict(list)
    for r in rows:by[r["result_id"]].append(r)
    result=[]
    for rid,items in sorted(by.items()):
        values={(x["reward"]["label"],x["reward"]["item_id"]) for x in items}
        result.append(dict(result_id=rid,report_count=len(items),source_urls=sorted(x["url"] for x in items),
                           state="conflicting_reports" if len(values)>1 else "single_reported_result",
                           actual_receipt_verified=False))
    return result

def state_of(rows,pointers,limited):
    if any(x["state"]=="conflicting_reports" for x in groups(rows)):return "conflicting_reports"
    if pointers or any(x["list_relation"]!="listed_id_and_name" for x in rows):return "review_required"
    if limited:return "bounded_coverage"
    return "reported_observations" if rows else "no_exact_reports"

def result(rows,pointers,limited):
    return dict(schema="reward_report_review.v1",rows=rows,unresolved=pointers,groups=groups(rows),
                state=state_of(rows,pointers,limited),scan_limited=bool(limited),
                reported_result_id_count=len(groups(rows)),public_report_count=sum(r.get("source_class")=="public_channel_report" for r in rows),
                public_channel_count=len({r["source_scope"] for r in rows if r.get("source_class")=="public_channel_report"}),actual_receipt_verified=False,
                denominator=None,probability=None,independent_confirmation=False,publication_ready=False)

def collect_reports(app,c,now,peer,rows,*,limited):
    """Bounded fair lookup of explicit headers in the same held snapshot."""
    from .official_notice import notice_key,HANDLE
    from .official_notice_corrections import source_token
    from cases.brief.official_notice import _read_notice_observation
    if not any(isinstance(x[2],str) and x[2].lstrip(" \t\r\n").startswith("Наблюдение к публикации:") for x in rows):
        return {}
    targets=collections.defaultdict(collections.deque)
    servers={r["server"] for r in app.EXT_FORUM_CONFIG.values() if isinstance(r,dict) and isinstance(r.get("server"),str)}
    for mid,ts,body,rev,deleted,edit in rows:
        if (type(mid) is not int or not 1<=mid<=2**31-1 or type(ts) is not int or not now-RETENTION<ts<=now
            or type(rev) is not int or not 1<=rev<=2**31-1 or type(deleted) is not int or deleted!=0
            or type(edit) is not int or not 0<=edit<=now or edit and edit<ts or rev>1 and not edit):continue
        target=header_target(body)
        if target is None or target>=mid:continue
        url=f"https://t.me/{HANDLE}/{mid}"
        if app.editorial_tg_url(url)!=(HANDLE,mid):continue
        targets[notice_key(peer,target)].append((mid,ts,body,rev,edit))
    by={};old={};attempts=0
    def target_observation(key):
        if key not in old:old[key]=_read_notice_observation(app,c,key,None,now,peer)
        a=old[key]
        return a if a and a["parsed"]["rule_id"]=="G04" else None
    def source(row,a):
        mid,ts,body,rev,edit=row
        return dict(url=f"https://t.me/{HANDLE}/{mid}",revision=rev,source_token=source_token(peer,mid,ts,rev,edit,body),
                    source_date=ts,edit_date=edit or None,target_revision=a["revision"],target_source_token=a["source_token"],
                    source_class="official_peer",source_scope=notice_key(peer,mid).split(":")[1])
    pending=list(targets.items())
    while pending and attempts<MAX_REPORT_LOOKUPS:
        later=[]
        for key,q in pending:
            if attempts>=MAX_REPORT_LOOKUPS:later.append((key,q));continue
            row=q.popleft()
            if q:later.append((key,q))
            attempts+=1;a=target_observation(key)
            if not a or a["source_date"]>=row[1]:continue
            val=by.setdefault(key,dict(rows=[],unresolved=[],lookup_limited=False))
            p=a["parsed"];f={k:x["value"] for k,x in p["reported_fields"].items()}
            report=parse_report(row[2],servers);why=None
            if report and (report["server"],report["label"],report["reward_kind"])!=(p["server"],p["label"],p["reward_kind"]):continue
            if a["edit_date"] is not None and a["edit_date"]>=row[1]:why="prior_list_revision_unknown"
            elif not report:why="report_wording_unsupported"
            elif not {"reward_container_id","reward_version"}<=set(f):why="container_identity_unverified"
            elif any(report[k]!=f[k] for k in ("reward_container_id","reward_version")):continue
            s=source(row,a)
            if why:val["unresolved"].append(dict(s,reason=why))
            else:val["rows"].append(dict(s,**report,list_relation=relation(f["reward_list"],report["reward"])))
        pending=later
    # Do not perform extra target lookups beyond budget. A local case can
    # see its own uninspected exact pointer by native ID, bound on read.
    for key,q in pending:
        val=by.setdefault(key,dict(rows=[],unresolved=[],lookup_limited=False))
        val["lookup_limited"]=True
        val["uninspected"]=q[0]
    return by

def for_case(by,key,observation,peer,*,coverage_limited):
    from .official_notice_corrections import source_token
    x=by.get(key,{})
    rows=[r for r in x.get("rows",[]) if r["target_source_token"]==observation["source_token"]]
    pointers=[r for r in x.get("unresolved",[]) if r["target_source_token"]==observation["source_token"]]
    u=x.get("uninspected")
    if u and u[1]>observation["source_date"]:
        mid,ts,body,rev,edit=u
        pointers.append(dict(url=f"https://t.me/arizona_rpcom/{mid}",revision=rev,source_token=source_token(peer,mid,ts,rev,edit,body),
                              source_date=ts,edit_date=edit or None,target_revision=observation["revision"],target_source_token=observation["source_token"],
                              reason="report_lookup_limited",source_class="official_peer",source_scope=key.split(":")[1]))
    rows.sort(key=lambda r:(r["source_date"],r["url"]));pointers.sort(key=lambda r:(r["source_date"],r["url"]))
    return result(rows,pointers,coverage_limited or x.get("lookup_limited",False))

def fresh_reports(by,now):
    rows=[]
    for key,x in by.items():
        for r in x["rows"]:
            if now-86400<r["source_date"]<=now:rows.append(dict(r,case_key=key))
    return sorted(rows,key=lambda r:(-r["source_date"],r["url"]))
