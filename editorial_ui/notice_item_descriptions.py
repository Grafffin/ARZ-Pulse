"""Read two exact current item descriptions, only from the held local peer.

A matching pair supports the *reported wording* of a change, not actual game
state, independent corroboration, availability, entitlement or an inferred
identity. A different condition / version / item is not a comparable pair.
"""
import re
from . import notice_item_change as item

MEASUREMENT=re.compile(rf"({'|'.join(re.escape(x) for x in item.PROPERTY)}): ({item.NUMBER})(%| с| ед\.?)",re.I)
ROW_KEYS={"role","url","revision","source_token","source_date","edit_date",
          "server","label","item_id","version","property","activation","restriction"}
STATES={"missing_exact_id_or_links","missing_comparison_conditions","description_not_retained",
        "description_unavailable_or_stale","description_shape_unsupported",
        "description_chronology_unestablished","description_scope_mismatch",
        "description_version_mismatch","description_property_mismatch",
        "description_conditions_mismatch","paired_statements_agree","description_values_disagree"}
PAIR_STATES={"paired_statements_agree","description_values_disagree"}

def measurement_value(v):
    if not isinstance(v,dict) or set(v)!={"kind","value"} or not isinstance(v["kind"],str) or v["kind"] not in item.PROPERTY_BY_ID:raise ValueError("invalid_description_property")
    label,unit,limit=item.PROPERTY_BY_ID[v["kind"]]
    if type(v["value"]) is not int or not 0<=v["value"]<=limit:raise ValueError("invalid_description_value")
    return label+" — "+str(v["value"])+unit

def parse_measurement(line):
    if not isinstance(line,str):return None
    if line.startswith("Свойство: "):line=line.removeprefix("Свойство: ")
    m=MEASUREMENT.fullmatch(line)
    if not m:return None
    kind,unit,limit=item.PROPERTY[m[1].lower()]
    v=int(m[2])
    if m[3].rstrip(".")!=unit or v>limit:return None
    return {"kind":kind,"value":v}

def parse_description(body,servers):
    from .official_notice import LABEL,BAD_LABEL
    if not isinstance(body,str) or not 1<=len(body)<=16000:return None
    lines=body.strip(" \t\r\n").splitlines()
    if not 4<=len(lines)<=6 or any(not 1<=len(x)<=180 for x in lines):return None
    m=re.fullmatch(rf"На сервере ([A-Za-z][A-Za-z -]{{0,39}}) описание предмета «({LABEL})»\.?",lines[0])
    if not m or m[1] not in servers or BAD_LABEL.search(m[2]) or not any(ch.isalpha() for ch in m[2]):return None
    fields={}
    for line in lines[1:]:
        if (v:=parse_measurement(line)) is not None:k="property"
        elif (p:=re.fullmatch(rf"Версия: ({item.VERSION})",line)):k,v="version",p[1]
        elif (p:=item.parse_field(line)) and p[0] in ("item_id","activation","restriction"):k,v=p
        else:return None
        if k in fields:return None
        fields[k]=v
    if not {"item_id","version","property"}<=set(fields):return None
    return dict(server=m[1],label=m[2],item_id=fields["item_id"],version=fields["version"],
                property=fields["property"],activation=fields.get("activation"),restriction=fields.get("restriction"))

def parsed_values(parsed):
    return {k:x["value"] for k,x in parsed["reported_fields"].items()}

def precondition(fields):
    if not {"item_id","description_links"}<=set(fields):return "missing_exact_id_or_links"
    if not {"version_pair","property_change","activation","restriction"}<=set(fields):return "missing_comparison_conditions"
    return None

def result(state,rows=()):
    if state not in STATES:raise ValueError("description_review_state")
    return dict(schema="item_description_review.v1",state=state,observations=list(rows),
                independent_confirmation=False,implementation_verified=False,publication_ready=False)

def compare_rows(anchor,fields,rows,now):
    """Pure bound-state validation; rows are typed current source observations.

    An anchor may refer to a subsequently created post only after a recorded
    edit of the anchor; no earlier wording can be recovered after target edit.
    """
    from .official_notice import LABEL,BAD_LABEL
    from cases.brief.dependencies import TOKEN
    if precondition(fields) or not isinstance(rows,list) or len(rows)!=2:raise ValueError("invalid_description_pair")
    old,new=rows
    effective=anchor["edit_date"] or anchor["source_date"]
    urls=fields["description_links"]
    for row,role in ((old,"before"),(new,"after")):
        if not isinstance(row,dict) or set(row)!=ROW_KEYS or row["role"]!=role or row["url"]!=urls[role] or row["url"]==anchor["url"]:
            raise ValueError("unbound_description_source")
        if not item.DESCRIPTION_URL.fullmatch(row["url"]) or not isinstance(row["source_token"],str) or not TOKEN.fullmatch(row["source_token"]) or row["source_token"]==anchor["source_token"]:
            raise ValueError("invalid_description_source")
        ts,edit,rev=row["source_date"],row["edit_date"],row["revision"]
        if type(ts) is not int or not 0<ts<=now or type(rev) is not int or not 1<=rev<=2**31-1 or (edit is not None and (type(edit) is not int or not ts<=edit<=now)) or rev>1 and edit is None:
            raise ValueError("invalid_description_lifecycle")
        if not isinstance(row["label"],str) or not re.fullmatch(LABEL,row["label"]) or BAD_LABEL.search(row["label"]) or not isinstance(row["server"],str) or not re.fullmatch(r"[A-Za-z][A-Za-z -]{0,39}",row["server"]):
            raise ValueError("invalid_description_scope")
        item.field_value("item_id",row["item_id"]);measurement_value(row["property"])
        if not isinstance(row["version"],str) or not re.fullmatch(item.VERSION,row["version"]):raise ValueError("invalid_description_version")
        for f in ("activation","restriction"):
            if row[f] is not None:item.field_value(f,row[f])
        if not now-3*86400<ts<=effective or edit is not None and edit>=effective:
            return "description_chronology_unestablished"
        if int(row["url"].rsplit("/",1)[1])>=int(anchor["url"].rsplit("/",1)[1]) and (anchor["edit_date"] is None or ts>=effective):
            return "description_chronology_unestablished"
    if old["source_token"]==new["source_token"]:raise ValueError("duplicate_description_token")
    if old["source_date"]>=new["source_date"]:return "description_chronology_unestablished"
    if any((r["server"],r["label"],r["item_id"])!=(anchor["server"],anchor["label"],fields["item_id"]) for r in rows):
        return "description_scope_mismatch"
    versions=fields["version_pair"]
    if (old["version"],new["version"])!=(versions["before"],versions["after"]):return "description_version_mismatch"
    prop=fields["property_change"]
    if any(r["property"]["kind"]!=prop["kind"] for r in rows):return "description_property_mismatch"
    if any(r["activation"]!=fields["activation"] or r["restriction"]!=fields["restriction"] for r in rows):
        return "description_conditions_mismatch"
    return "paired_statements_agree" if (old["property"]["value"],new["property"]["value"])==(prop["before"],prop["after"]) else "description_values_disagree"

def read_item_descriptions(app,c,now,peer,observation):
    """Two PK lookups at most. No scan by name, no remote access."""
    from cases.brief.observed import _require_snapshot
    from .official_notice import HANDLE
    from .official_notice_corrections import source_token
    _require_snapshot(c,now)
    p=observation["parsed"];fields=parsed_values(p)
    anchor=dict(observation,server=p["server"],label=p["label"])
    state=precondition(fields)
    if state:return result(state)
    servers={r["server"] for r in app.EXT_FORUM_CONFIG.values() if isinstance(r,dict) and isinstance(r.get("server"),str)}
    rows=[]
    for role in ("before","after"):
        url=fields["description_links"][role];mid=int(url.rsplit("/",1)[1])
        if url==anchor["url"] or app.editorial_tg_url(url)!=(HANDLE,mid):return result("description_chronology_unestablished")
        row=c.execute("""SELECT m.ts,substr(coalesce(m.text,''),1,16001),l.revision,l.deleted,l.edit_ts
             FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
             WHERE m.chat=? AND m.id=?""",(peer,mid)).fetchone()
        if not row:return result("description_not_retained")
        ts,body,rev,deleted,edit=row
        if (type(ts) is not int or not now-3*86400<ts<=now or type(rev) is not int or not 1<=rev<=2**31-1
            or type(deleted) is not int or deleted!=0 or type(edit) is not int or not 0<=edit<=now or edit and edit<ts or rev>1 and not edit):
            return result("description_unavailable_or_stale")
        parsed=parse_description(body,servers)
        if not parsed:return result("description_shape_unsupported")
        rows.append(dict(parsed,role=role,url=url,revision=rev,source_token=source_token(peer,mid,ts,rev,edit,body),source_date=ts,edit_date=edit or None))
    state=compare_rows(anchor,fields,rows,now)
    return result(state,rows if state in PAIR_STATES else [])
