"""Bind explicit notice corrections to their source facts, never to verified truth."""
import datetime as dt
import re
from .observed import _fact,_digest,TOKEN,TG
from editorial_ui import notice_item_change as item
from editorial_ui import notice_rewards as reward

CORRECTION_PREFIX="notice_correction_"
POINTER_SECTION="notice_correction_pointer"
POINTER_REASONS={"current_wording_unsupported","target_edited_after_correction","correction_lookup_limited"}
LINKED_REASONS={"linked_followup_review","linked_followup_prior_version_unknown","linked_followup_wording_unsupported","linked_followup_lookup_limited"}
FLAGS={"authority_verified","correction_verified","independent_confirmation","publication_ready"}
ROW_KEYS={"case_key","rule_id","old_url","old_revision","old_source_date","old_source_token",
          "current_url","current_revision","current_source_date","current_edit_date","current_source_token",
          "changed_fields"}|FLAGS
POINTER_KEYS={"current_url","current_revision","current_source_date","current_edit_date","current_source_token","reason"}
FIELD_KEYS={"field","previous_value","current_value","previous_line","current_line"}
ALLOWED={"G01":{"specification","availability","acquisition","scope"},
         "I01":{"responsible_authority","deadline","eligibility","application_form"}, "G03":set(item.NEEDED_FIELDS),"G04":{"reward_list"},"F11":set(),"F12":set(),"G02":set(),"G05":set()}

def _stamp(t):
    return dt.datetime.fromtimestamp(t,dt.timezone.utc).isoformat()

def _value(field,value):
    from .official_notice import VALUES,field_value
    if field in item.FIELDS:return item.field_value(field,value)
    if field in reward.FIELDS:return reward.field_value(field,value)
    families={"specification":{"base","sport","premium"},"availability":{"available_stated","announced","upcoming_stated"},
              "acquisition":{"dealership","auction","game_shop","event_reward"},"responsible_authority":{"server_staff_stated"}}
    if field in families:
        ok=isinstance(value,str) and value in families[field]
    elif field=="scope":
        ok=isinstance(value,str) and bool(re.fullmatch(r"[A-Za-z][A-Za-z -]{0,39}",value))
    elif field=="application_form":
        ok=isinstance(value,str) and bool(re.fullmatch(r"https://forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/",value))
    elif field=="deadline":
        ok=(isinstance(value,dict) and set(value)=={"utc","offset_minutes"} and type(value["utc"]) is int
            and 946684800<=value["utc"]<4102444800 and value["utc"]%60==0 and type(value["offset_minutes"]) is int
            and -840<=value["offset_minutes"]<=840)
    elif field=="eligibility":
        ok=(isinstance(value,dict) and (value=={"kind":"all_players_stated"} or
            set(value)=={"kind","level"} and value["kind"]=="minimum_level_stated" and type(value["level"]) is int and 1<=value["level"]<=9999))
    else:ok=False
    if not ok:raise ValueError("invalid_notice_correction_value")
    return field_value(field,value)

def _source(row,original,as_of):
    url,token,rev,ts,edit=(row[k] for k in ("current_url","current_source_token","current_revision","current_source_date","current_edit_date"))
    if (not isinstance(url,str) or not TG.fullmatch(url) or url==original["url"] or int(url.rsplit("/",1)[1])>2**31-1
        or not isinstance(token,str) or not TOKEN.fullmatch(token) or token==original["source_token"]
        or type(rev) is not int or not 1<=rev<=2**31-1 or type(ts) is not int or not original["source_date"]<ts<=as_of
        or edit is not None and (type(edit) is not int or not ts<=edit<=as_of) or rev>1 and edit is None):
        raise ValueError("invalid_notice_correction_source")
    return url,token,_stamp(ts)

def make_review(index_rows):
    """State is intentionally determined by evidence, not the latest date."""
    rows=[{k:v for k,v in r.items() if k!="old_case_projection_changed"} for r in index_rows["rows"]]
    unresolved=index_rows["unresolved"]
    return dict(schema="notice_correction_review.v1",rows=rows,unresolved=unresolved,
                scan_limited=index_rows["scan_limited"],
                state="review_required" if rows or unresolved else "bounded_coverage" if index_rows["scan_limited"] else "no_comparable_correction_observed",
                publication_ready=False,authority_verified=False,independent_confirmation=False)

def correction_components(key,rule,original,original_facts,review,as_of):
    """Internal canonical facts/conflicts; used both to project and to validate.

    Exact old/source tokens and both revisions survive into the basis digest.
    Original statements stay literal, not silently replaced or adjudicated.
    """
    from .official_notice import FIELD_NAMES
    if (not isinstance(review,dict) or set(review)!={"schema","rows","unresolved","scan_limited","state","publication_ready","authority_verified","independent_confirmation"}
        or review["schema"]!="notice_correction_review.v1"
        or any(review[k] is not False for k in ("publication_ready","authority_verified","independent_confirmation"))
        or type(review["scan_limited"]) is not bool):raise ValueError("invalid_notice_correction_review")
    rows,pointers=review["rows"],review["unresolved"]
    if not isinstance(rows,list) or not isinstance(pointers,list) or len(rows)+len(pointers)>13:raise ValueError("notice_correction_bound")
    expected="review_required" if rows or pointers else "bounded_coverage" if review["scan_limited"] else "no_comparable_correction_observed"
    if review["state"]!=expected:raise ValueError("invalid_notice_correction_state")
    old={f["section"]:f for f in original_facts}
    if any(f["source_token"]!=original["source_token"] or f["source_url"]!=original["url"] for f in original_facts):raise ValueError("unbound_notice_correction_original")
    seen_urls=set();seen_tokens=set();new_facts=[];by_field={};new_values={};unresolved_refs=[]
    def unique(row):
        url,token,date=_source(row,original,as_of)
        if url in seen_urls or token in seen_tokens:raise ValueError("duplicate_notice_correction_source")
        seen_urls.add(url);seen_tokens.add(token)
        return url,token,date
    for row in rows:
        if (not isinstance(row,dict) or set(row)!=ROW_KEYS or row["case_key"]!=key or row["rule_id"]!=rule
            or row["old_url"]!=original["url"] or row["old_source_token"]!=original["source_token"]
            or row["old_revision"]!=original["revision"] or type(row["old_revision"]) is not int
            or row["old_source_date"]!=original["source_date"] or type(row["old_source_date"]) is not int
            or any(row[k] is not False for k in FLAGS)):
            raise ValueError("unbound_notice_correction_target")
        url,token,date=unique(row)
        if original["edit_date"] is not None and original["edit_date"]>=row["current_source_date"]:raise ValueError("unknown_prior_notice_revision")
        fields=row["changed_fields"]
        if not isinstance(fields,list) or not 1<=len(fields)<=4:raise ValueError("invalid_notice_correction_fields")
        seen_fields=set()
        for changed in fields:
            if not isinstance(changed,dict) or set(changed)!=FIELD_KEYS:raise ValueError("invalid_notice_correction_field")
            field=changed["field"]
            if not isinstance(field,str) or field not in ALLOWED[rule] or field in seen_fields or field=="scope":raise ValueError("unbound_notice_correction_field")
            seen_fields.add(field)
            a,b=_value(field,changed["previous_value"]),_value(field,changed["current_value"])
            if field=="property_change" and changed["previous_value"]["kind"]!=changed["current_value"]["kind"]:raise ValueError("mismatched_item_property")
            if field=="reward_list" and reward.equivalent_lists(changed["previous_value"],changed["current_value"]):raise ValueError("same_reward_list")
            x=old.get("notice_"+field)
            if (not x or x["attributed_text"]!="В публикации указано: "+FIELD_NAMES[field]+" — "+a+"."
                or a==b or type(changed["previous_line"]) is not int or not 2<=changed["previous_line"]<=(7 if rule=="G03" else 5)
                or type(changed["current_line"]) is not int or not 3<=changed["current_line"]<=(8 if rule=="G03" else 6)):
                raise ValueError("unbound_notice_correction_comparison")
            ref=_digest([token,"explicit_correction",original["source_token"],field,changed["current_line"]])[:24]
            fact=_fact(ref,CORRECTION_PREFIX+field,"В связанном уточнении указано: "+FIELD_NAMES[field]+" — "+b+".",url,token,date,"source_post_date")
            new_facts.append(fact)
            by_field.setdefault(field,{x["ref"]}).add(ref)
            new_values.setdefault(field,set()).add(b)
        if [x["field"] for x in fields]!=sorted(seen_fields):raise ValueError("notice_correction_field_order")
    direct_by_url={r["current_url"]:r for r in rows}
    linked_via_refs=set()
    for row in pointers:
        if not isinstance(row,dict):raise ValueError("invalid_notice_correction_pointer")
        reason=row.get("reason")
        linked=reason in LINKED_REASONS
        if set(row)!=(POINTER_KEYS|{"via"} if linked else POINTER_KEYS) or not linked and reason not in POINTER_REASONS:
            raise ValueError("invalid_notice_correction_pointer")
        url,token,date=unique(row)
        if linked:
            via=row["via"]
            if not isinstance(via,dict) or set(via)!={"url","revision","source_date","source_token","edit_date"}:
                raise ValueError("invalid_notice_correction_bridge")
            bridge=direct_by_url.get(via["url"])
            if not bridge or any(via[k]!=bridge["current_"+k] for k in via) or type(via["revision"]) is not int or type(via["source_date"]) is not int:
                raise ValueError("unbound_notice_correction_bridge")
            if via["source_date"]>=row["current_source_date"] or int(via["url"].rsplit("/",1)[1])>=int(url.rsplit("/",1)[1]):
                raise ValueError("invalid_notice_correction_bridge_order")
            prior_unknown=via["edit_date"] is not None and via["edit_date"]>=row["current_source_date"]
            if reason=="linked_followup_prior_version_unknown" and not prior_unknown or reason=="linked_followup_review" and prior_unknown:
                raise ValueError("invalid_notice_correction_bridge_chronology")
            linked_via_refs.update(f["ref"] for f in new_facts if f["source_token"]==via["source_token"])
        if row["reason"]=="target_edited_after_correction" and (original["edit_date"] is None or original["edit_date"]<row["current_source_date"]):
            raise ValueError("invalid_notice_correction_pointer_chronology")
        ref=_digest([token,"explicit_correction_pointer",original["source_token"],row["reason"]])[:24]
        text=("Есть точная ссылка на ранее связанное уточнение, цепочка требует отдельной сверки."
              if linked else "Есть прямая ссылка на уточнение, сопоставление прежней и новой формулировки не установлено.")
        new_facts.append(_fact(ref,POINTER_SECTION,text,url,token,date,"source_post_date"))
        unresolved_refs.append(ref)
    if rows!=sorted(rows,key=lambda r:(r["current_source_date"],r["current_url"])) or pointers!=sorted(pointers,key=lambda r:(r["current_source_date"],r["current_url"])):
        raise ValueError("notice_correction_order")
    conflicts=[]
    for field,refs in sorted(by_field.items()):
        conflicts.append(dict(kind="notice_corrections_disagree" if len(new_values[field])>1 else "notice_explicit_correction_review",field=field,refs=sorted(refs)))
    if unresolved_refs:
        conflicts.append(dict(kind="notice_correction_unresolved",refs=sorted(set(unresolved_refs)|linked_via_refs|{old["notice_announcement"]["ref"]})))
    missing=[]
    if conflicts:missing.append("notice_correction_authority_and_execution_unverified")
    if review["scan_limited"]:missing.append("notice_correction_scan_limited")
    return new_facts,conflicts,missing
