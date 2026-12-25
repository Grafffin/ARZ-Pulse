"""Conservative exact correction statements from a current local official post.

No authority inference, automatic overwrite, cross-provider merge or network.
"""
import re
HEADER=re.compile(r"(?:Исправление к сообщению|Уточнение к публикации): https://t\.me/arizona_rpcom/([1-9][0-9]{0,9})")


def inspect_correction(app,c,now,peer,mid,ts,rev,body,servers):
    from .official_notice import parse_notice,notice_key
    from cases.brief.official_notice import _read_notice_observation
    if not isinstance(body,str) or len(body)>16000:return None,"not_correction"
    lines=body.strip(" \t\r\n").splitlines()
    m=HEADER.fullmatch(lines[0]) if lines else None
    if not m:return None,"not_correction"
    old_mid=int(m[1])
    if old_mid>2**31-1 or old_mid==mid:return None,"invalid_target"
    new=parse_notice("\n".join(lines[1:]),servers)
    if not new:return None,"current_wording_unsupported"
    old=_read_notice_observation(app,c,notice_key(peer,old_mid),None,now,peer)
    if not old:return None,"target_unavailable"
    if old["source_date"]>=ts:return None,"target_not_earlier"
    if old["edit_date"] is not None and old["edit_date"]>=ts:return None,"target_edited_after_correction"
    p=old["parsed"]
    if (p["rule_id"],p["label"],p["server"])!=(new["rule_id"],new["label"],new["server"]):
        return None,"different_or_unestablished_subject"
    def equivalent(field,a,b):
        if field=="deadline":return a["utc"]==b["utc"]
        return a==b
    fields=[]
    for field in sorted(set(p["reported_fields"])&set(new["reported_fields"])):
        a=p["reported_fields"][field];b=new["reported_fields"][field]
        if equivalent(field,a["value"],b["value"]):continue
        fields.append(dict(field=field,previous_value=a["value"],current_value=b["value"],
                           previous_line=a["line"],current_line=b["line"]+1))
    if not fields:return None,"no_comparable_changed_field"
    return dict(case_key=notice_key(peer,old_mid),rule_id=p["rule_id"],old_url=old["url"],
                old_revision=old["revision"],old_source_date=old["source_date"],
                current_url=f"https://t.me/arizona_rpcom/{mid}",current_revision=rev,current_source_date=ts,
                changed_fields=fields,authority_verified=False,correction_verified=False,
                independent_confirmation=False,publication_ready=False,
                old_case_projection_changed=False),"explicit_comparable_correction_statement"
