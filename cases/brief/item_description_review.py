"""Canonical G03 comparison facts and dependency validation."""
import datetime as dt
from .observed import _fact,_digest
from editorial_ui import notice_item_change as item
from editorial_ui.notice_item_descriptions import compare_rows,precondition,result,PAIR_STATES,STATES,measurement_value

PREFIX="notice_item_description_"
MISSING_PAIR="item_comparable_versioned_observations_missing"
MISSING_PROOF="item_independent_implementation_missing"
MISSING_RESULT="item_practical_result_unverified"
CONFLICT="item_description_comparison_disagrees"
REVIEW_KEYS=set(result("missing_exact_id_or_links"))

def item_values(original_facts):
    from .official_notice import FIELD_NAMES
    fields={}
    for f in original_facts:
        field=f["section"].removeprefix("notice_")
        if field not in item.FIELDS:continue
        prefix="В публикации указано: "+FIELD_NAMES[field]+" — "
        text=f["attributed_text"]
        if not text.startswith(prefix) or not text.endswith("."):raise ValueError("invalid_item_fact")
        val=text[len(prefix):-1]
        if not item.valid_field_text(field,val):raise ValueError("invalid_item_fact_value")
        label={"version_pair":"Версии: ","property_change":"","activation":"Активация: ","restriction":"Ограничение: ","item_id":"ID предмета: ","description_links":"Описания: "}[field]
        if field in fields:raise ValueError("duplicate_item_fact")
        fields[field]=item.parse_field(label+val)[1]
    return fields

def comparison_components(source,label,server,original_facts,review,as_of):
    if not isinstance(review,dict) or set(review)!=REVIEW_KEYS or review["schema"]!="item_description_review.v1" or not all(review[k] is False for k in ("independent_confirmation","implementation_verified","publication_ready")) or review["state"] not in STATES or not isinstance(review["observations"],list):
        raise ValueError("invalid_item_description_review")
    fields=item_values(original_facts);pre=precondition(fields);state=review["state"];rows=review["observations"]
    if pre:
        if state!=pre or rows:raise ValueError("invalid_item_description_prerequisite")
    elif state in ("missing_exact_id_or_links","missing_comparison_conditions"):raise ValueError("invalid_item_description_prerequisite")
    anchor=dict(source,label=label,server=server)
    facts=[];conflicts=[]
    if state in PAIR_STATES:
        if compare_rows(anchor,fields,rows,as_of)!=state:raise ValueError("unbound_item_description_comparison")
        for row in rows:
            text="В сохранённом описании указано: ID предмета "+str(row["item_id"])+"; версия "+row["version"]+"; "+measurement_value(row["property"])+"; активация — "+item.field_value("activation",row["activation"])+"; ограничение — "+item.field_value("restriction",row["restriction"])+"."
            ref=_digest([source["source_token"],row["source_token"],row["role"],row["url"],row["revision"],row["source_date"],row["edit_date"],"item_description"])[:24]
            date=dt.datetime.fromtimestamp(row["source_date"],dt.timezone.utc).isoformat()
            facts.append(_fact(ref,PREFIX+row["role"],text,row["url"],row["source_token"],date,"source_post_date"))
        if state=="description_values_disagree":
            refs=[f["ref"] for f in original_facts if f["section"]=="notice_property_change"]+[f["ref"] for f in facts]
            conflicts.append(dict(kind=CONFLICT,refs=sorted(refs)))
    elif rows:raise ValueError("unbound_item_description_observations")
    missing=[MISSING_PROOF,MISSING_RESULT]
    if state not in PAIR_STATES:missing.append(MISSING_PAIR)
    if state=="description_values_disagree":missing.append("item_description_disagreement_unresolved")
    return facts,conflicts,missing
