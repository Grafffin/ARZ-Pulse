"""Canonical linked G04 report facts, explicitly not confirmed receipt/odds."""
import datetime as dt,re
from .observed import _fact,_digest,TG
from .dependencies import TOKEN
from editorial_ui import notice_rewards as reward
from editorial_ui.notice_reward_observations import result,relation,groups,POINTER_REASONS

SOURCE_KEYS={"url","revision","source_token","source_date","edit_date","target_revision","target_source_token"}
ROW_KEYS=SOURCE_KEYS|{"server","label","reward_kind","reward_container_id","reward_version","result_id","reward","list_relation"}
POINTER_KEYS=SOURCE_KEYS|{"reason"}
REVIEW_KEYS=set(result([],[],False))
CONFLICT="reward_report_disagreement"
BASE_MISSING={"reward_list_implementation_unverified","reward_denominator_unverified"}

def original_values(facts,kind):
    from .official_notice import FIELD_NAMES
    fields={}
    labels={"reward_container_id":"ID кейса: " if kind=="case" else "ID события: ",
            "reward_version":"Версия: ","reward_list":"Возможные награды: "}
    for f in facts:
        field=f["section"].removeprefix("notice_")
        if field not in reward.FIELDS:continue
        prefix="В публикации указано: "+FIELD_NAMES[field]+" — "
        text=f["attributed_text"]
        if not text.startswith(prefix) or not text.endswith("."):raise ValueError("invalid_reward_fact")
        val=text[len(prefix):-1];p=reward.parse_field(labels[field]+val,kind)
        if not p or reward.field_value(*p)!=val or field in fields:raise ValueError("invalid_reward_fact_value")
        fields[field]=p[1]
    if "reward_list" not in fields:raise ValueError("missing_reward_list")
    return fields

def components(source,label,server,kind,original_facts,review,now):
    if not isinstance(review,dict) or set(review)!=REVIEW_KEYS or review["schema"]!="reward_report_review.v1" or type(review["scan_limited"]) is not bool or type(review["reported_result_id_count"]) is not int:
        raise ValueError("invalid_reward_report_review")
    rows,pointers=review["rows"],review["unresolved"]
    if not isinstance(rows,list) or not isinstance(pointers,list) or len(rows)+len(pointers)>13:raise ValueError("reward_report_bound")
    fields=original_values(original_facts,kind);seen_urls=set();seen_tokens=set()
    facts=[];refs_by_result={}
    def validate_source(r):
        url,token,rev,ts,edit=(r[k] for k in ("url","source_token","revision","source_date","edit_date"))
        if (not isinstance(url,str) or not TG.fullmatch(url) or url==source["url"] or not int(source["url"].rsplit("/",1)[1])<int(url.rsplit("/",1)[1])<=2**31-1 or not isinstance(token,str) or not TOKEN.fullmatch(token) or token==source["source_token"]
            or type(rev) is not int or not 1<=rev<=2**31-1 or type(ts) is not int or not source["source_date"]<ts<=now
            or edit is not None and (type(edit) is not int or not ts<=edit<=now) or rev>1 and edit is None
            or type(r["target_revision"]) is not int or r["target_revision"]!=source["revision"] or r["target_source_token"]!=source["source_token"]
            or url in seen_urls or token in seen_tokens):raise ValueError("unbound_reward_report_source")
        seen_urls.add(url);seen_tokens.add(token)
        return url,token,dt.datetime.fromtimestamp(ts,dt.timezone.utc).isoformat()
    def fact(row,section,text):
        url,token,date=validate_source(row)
        ref=_digest([source["source_token"],row,section])[:24]
        f=_fact(ref,section,text,url,token,date,"source_post_date");facts.append(f)
        return ref
    for r in rows:
        if (not isinstance(r,dict) or set(r)!=ROW_KEYS or (r["server"],r["label"],r["reward_kind"])!=(server,label,kind)
            or not {"reward_container_id","reward_version"}<=set(fields) or any(r[k]!=fields[k] for k in ("reward_container_id","reward_version"))):
            raise ValueError("unbound_reward_report_scope")
        if source["edit_date"] is not None and source["edit_date"]>=r["source_date"]:raise ValueError("unknown_reward_list_revision")
        reward.field_value("reward_container_id",r["reward_container_id"])
        reward.field_value("reward_version",r["reward_version"])
        if type(r["result_id"]) is not int or not 1<=r["result_id"]<=2**31-1 or relation(fields["reward_list"],r["reward"])!=r["list_relation"]:raise ValueError("invalid_reward_report_value")
        text="В связанном сообщении заявлена награда "+reward.field_value("reward_list",[r["reward"]])+" (указан игровой результат №"+str(r["result_id"])+")."
        ref=fact(r,"notice_reward_observation",text);refs_by_result.setdefault(r["result_id"],[]).append(ref)
    for r in pointers:
        if not isinstance(r,dict) or set(r)!=POINTER_KEYS or r["reason"] not in POINTER_REASONS:raise ValueError("invalid_reward_report_pointer")
        if r["reason"]=="prior_list_revision_unknown" and (source["edit_date"] is None or source["edit_date"]<r["source_date"]):raise ValueError("invalid_reward_pointer_chronology")
        if r["reason"]=="container_identity_unverified" and {"reward_container_id","reward_version"}<=set(fields):raise ValueError("invalid_reward_pointer_scope")
        fact(r,"notice_reward_observation_pointer","Есть точная ссылка на сообщение о награде, сопоставимость не установлена.")
    if rows!=sorted(rows,key=lambda r:(r["source_date"],r["url"])) or pointers!=sorted(pointers,key=lambda r:(r["source_date"],r["url"])) or review!=result(rows,pointers,review["scan_limited"]):
        raise ValueError("unbound_reward_report_summary")
    # Python bool/int equality is insufficient for claims of confirmation.
    if any(review[k] is not False for k in ("actual_receipt_verified","independent_confirmation","publication_ready")) or review["denominator"] is not None or review["probability"] is not None or any(x.get("actual_receipt_verified") is not False or type(x.get("result_id")) is not int or type(x.get("report_count")) is not int for x in review["groups"]):
        raise ValueError("reward_report_not_verified")
    conflicts=[]
    for g in groups(rows):
        if g["state"]=="conflicting_reports":conflicts.append(dict(kind=CONFLICT,refs=sorted(refs_by_result[g["result_id"]])))
    missing=list(BASE_MISSING)
    missing.append("reward_observation_independent_verification_missing" if rows else "reward_observation_missing")
    if pointers or any(r["list_relation"]!="listed_id_and_name" for r in rows):missing.append("reward_list_relation_unresolved")
    if review["scan_limited"]:missing.append("reward_report_scan_limited")
    if conflicts:missing.append("reward_report_disagreement_unresolved")
    return facts,conflicts,sorted(missing)
