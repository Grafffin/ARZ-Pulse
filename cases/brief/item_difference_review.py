"""F06 current same-version difference to a first-class private case."""
import datetime as dt,re
from .observed import _fact,_card,_digest
from .dependencies import TOKEN
from editorial_ui import notice_item_change as item
from editorial_ui.notice_item_descriptions import ROW_KEYS,measurement_value
from editorial_ui.notice_item_differences import FIELDS,MISSING,identity
from .official_notice_review import make_review

EMPTY_CORRECTION=make_review(dict(rows=[],unresolved=[],scan_limited=False))
REVIEW_KEYS={"schema","observations","scan_limited","independent_confirmation","implementation_verified","unannounced_status_verified","publication_ready"}

def components(key,source,label,scope,review,now):
    from editorial_ui.official_notice import LABEL,BAD_LABEL
    if not isinstance(review,dict) or set(review)!=REVIEW_KEYS or review["schema"]!="item_same_version_difference.v1" or type(review["scan_limited"]) is not bool or any(review[k] is not False for k in ("independent_confirmation","implementation_verified","unannounced_status_verified","publication_ready")):
        raise ValueError("invalid_same_version_review")
    rows=review["observations"]
    if not isinstance(rows,list) or len(rows)!=2 or not isinstance(scope,list) or len(scope)!=1:raise ValueError("invalid_same_version_pair")
    old,new=rows
    for r,role in ((old,"before"),(new,"after")):
        if not isinstance(r,dict) or set(r)!=ROW_KEYS or r["role"]!=role or not isinstance(r["url"],str) or not item.DESCRIPTION_URL.fullmatch(r["url"]) or int(r["url"].rsplit("/",1)[1])>2**31-1:
            raise ValueError("invalid_difference_source")
        ts,edit,rev=r["source_date"],r["edit_date"],r["revision"]
        if type(ts) is not int or not now-3*86400<ts<=now or type(rev) is not int or not 1<=rev<=2**31-1 or edit is not None and (type(edit) is not int or not ts<=edit<=now) or rev>1 and edit is None:
            raise ValueError("invalid_difference_lifecycle")
        if not isinstance(r["source_token"],str) or not TOKEN.fullmatch(r["source_token"]) or r["label"]!=label or not isinstance(label,str) or not re.fullmatch(LABEL,label) or BAD_LABEL.search(label) or r["server"]!=scope[0]:
            raise ValueError("invalid_difference_scope")
        item.field_value("item_id",r["item_id"]);measurement_value(r["property"])
        item.field_value("activation",r["activation"]);item.field_value("restriction",r["restriction"])
        if not isinstance(r["version"],str) or not re.fullmatch(item.VERSION,r["version"]):raise ValueError("invalid_difference_version")
    if identity(old)!=identity(new) or old["property"]["value"]==new["property"]["value"] or old["source_date"]>=new["source_date"] or old["source_token"]==new["source_token"] or int(old["url"].rsplit("/",1)[1])>=int(new["url"].rsplit("/",1)[1]) or old["edit_date"] is not None and old["edit_date"]>=new["source_date"]:
        raise ValueError("noncomparable_same_version_pair")
    if any(source[k]!=new[k] for k in ("url","revision","source_token","source_date","edit_date")) or key.rsplit(":",1)[1]!=new["url"].rsplit("/",1)[1]:raise ValueError("unbound_difference_anchor")
    facts=[]
    pair_token=_digest([source["native_scope"],review])
    for r in rows:
        text="В сохранённом описании указано: ID предмета "+str(r["item_id"])+"; версия "+r["version"]+"; "+measurement_value(r["property"])+"; активация — "+item.field_value("activation",r["activation"])+"; ограничение — "+item.field_value("restriction",r["restriction"])+"."
        ref=_digest([pair_token,r["role"],r["source_token"],"same_version_description"])[:24]
        date=dt.datetime.fromtimestamp(r["source_date"],dt.timezone.utc).isoformat()
        facts.append(_fact(ref,"notice_item_description_"+r["role"],text,r["url"],r["source_token"],date,"source_post_date"))
    return facts

def build_card(key,review,now):
    new=review["observations"][1]
    source={k:new[k] for k in ("url","revision","source_token","source_date","edit_date")}
    source.update(native_scope=key.split(":")[1],statement_only=True)
    facts=components(key,source,new["label"],[new["server"]],review,now)
    card=_card(key,new["revision"],"official_notice",facts,list(MISSING),[],now,[new["server"]])
    card.update(notice_rule="F06",notice_source=source,notice_label=new["label"],notice_fields=list(FIELDS),
                notice_item_difference_review=review,notice_correction_review=make_review(dict(rows=[],unresolved=[],scan_limited=False)))
    card["digest"]=_digest({k:v for k,v in card.items() if k!="digest"})
    return card

def validate_card(card):
    if (card.get("notice_fields")!=FIELDS or card.get("notice_correction_review")!=EMPTY_CORRECTION or card.get("state")!="research_only"
        or card.get("conflicts")!=[] or not isinstance(card.get("missing"),list) or not set(MISSING)<=set(card["missing"])
        or "notice_form" in card or "notice_item_description_review" in card):
        raise ValueError("invalid_same_version_card")
    expected=components(card["key"],card["notice_source"],card["notice_label"],card["server_source_labels"],card.get("notice_item_difference_review"),card["as_of"])
    if expected!=card["facts"]:raise ValueError("unbound_same_version_facts")
