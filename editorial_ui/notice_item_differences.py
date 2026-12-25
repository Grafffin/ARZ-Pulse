"""F06 same-version textual differences, bounded native snapshot only.

No claim of a hidden nerf, unannounced status, independent measurements or
implementation. Exact same game item and conditions; repeated same value
does not create another transition.
"""
import collections,json
from .notice_item_descriptions import parse_description

FIELDS=["activation","item_id","property","restriction","version"]
MISSING=["item_same_version_independent_observations_missing","item_practical_result_unverified","item_official_comment_missing","item_unannounced_status_unknown"]

def identity(row):
    return (row["server"],row["label"],row["item_id"],row["version"],row["property"]["kind"],row["activation"],
            json.dumps(row["restriction"],sort_keys=True,separators=(",",":")))

def find_differences(app,peer,now,rows,*,limited):
    from .official_notice import notice_key,HANDLE
    from .official_notice_corrections import source_token,header_target
    # Existing notice traffic usually contains no exact item descriptions.
    # Avoid a second parse of every retained correction in that common path.
    if sum(isinstance(row[2],str) and "описание предмета" in row[2] for row in rows)<2:return {}
    groups=collections.defaultdict(list);targeted=set()
    servers={r["server"] for r in app.EXT_FORUM_CONFIG.values() if isinstance(r,dict) and isinstance(r.get("server"),str)}
    for mid,ts,body,rev,deleted,edit in rows:
        if (type(mid) is not int or not 1<=mid<=2**31-1 or type(ts) is not int or not now-3*86400<ts<=now
            or type(rev) is not int or not 1<=rev<=2**31-1 or type(deleted) is not int or deleted!=0
            or type(edit) is not int or not 0<=edit<=now or edit and edit<ts or rev>1 and not edit):continue
        if (target:=header_target(body)) is not None and target<mid:targeted.add(target);continue
        if not isinstance(body,str) or "описание предмета" not in body:continue
        p=parse_description(body,servers)
        if not p or p["activation"] is None or p["restriction"] is None:continue
        url=f"https://t.me/{HANDLE}/{mid}"
        if app.editorial_tg_url(url)!=(HANDLE,mid):continue
        row=dict(p,url=url,revision=rev,source_token=source_token(peer,mid,ts,rev,edit,body),source_date=ts,edit_date=edit or None)
        groups[identity(row)].append((mid,row))
    results={}
    for values in groups.values():
        values.sort(key=lambda x:x[0])
        stamps=collections.defaultdict(set)
        for _,r in values:stamps[r["source_date"]].add(r["property"]["value"])
        ambiguous={ts for ts,val in stamps.items() if len(val)>1}
        for (old_mid,old),(new_mid,new) in zip(values,values[1:]):
            if old_mid in targeted or new_mid in targeted:continue
            if old["property"]["value"]==new["property"]["value"]:continue
            if old["source_date"]>=new["source_date"] or old["source_date"] in ambiguous or new["source_date"] in ambiguous:continue
            if old["edit_date"] is not None and old["edit_date"]>=new["source_date"]:continue
            results[notice_key(peer,new_mid)]=dict(schema="item_same_version_difference.v1",
                observations=[dict(old,role="before"),dict(new,role="after")],scan_limited=bool(limited),
                independent_confirmation=False,implementation_verified=False,unannounced_status_verified=False,publication_ready=False)
    return results

def fresh_representatives(differences,now):
    # One latest distinct transition per exact identity, not a fresh case
    # for repeated same-valued copies. Older exact current pairs stay readable.
    rows=sorted(differences.items(),key=lambda x:(-x[1]["observations"][1]["source_date"],x[0]))
    seen=set();out=[]
    for key,review in rows:
        old,new=review["observations"]
        if not now-86400<new["source_date"]<=now:continue
        ident=identity(new)
        if ident in seen:continue
        seen.add(ident);out.append((key,review))
    return out
