"""F11 exact comparable public test claims; no independent implementation proof."""
import datetime as dt,re
from .observed import _fact,_digest,TG
from .dependencies import TOKEN
from .reward_report_review import SOURCE_KEYS,PUBLIC_TG
from editorial_ui import notice_patch_fix as fix
from editorial_ui.notice_fix_tests import result,POINTER_REASONS
ROW_KEYS=SOURCE_KEYS|{"server","label","version","attempts","failures","fix_scenario","fix_problem","outcome"}
POINTER_KEYS=SOURCE_KEYS|{"reason"}
REVIEW_KEYS=set(result([],[],False,"planned"))
CONFLICT="fix_reported_reproduction_unresolved"
BASE_MISSING={"fix_implementation_unverified","fix_independent_test_missing"}

def original_values(facts):
    from .official_notice import FIELD_NAMES
    labels={"fix_versions":"Версии: ","fix_scenario":"Сценарий: ","fix_problem":"Ошибка: "}
    values={}
    for f in facts:
        k=f["section"].removeprefix("notice_")
        if k not in fix.FIELDS:continue
        prefix="В публикации указано: "+FIELD_NAMES[k]+" — "
        text=f["attributed_text"]
        if not text.startswith(prefix) or not text.endswith("."):raise ValueError("invalid_fix_field_statement")
        raw=text[len(prefix):-1];p=fix.field(labels[k]+raw)
        if not p or fix.field_value(*p)!=raw or k in values:raise ValueError("invalid_fix_field_value")
        values[k]=p[1]
    if not {"fix_scenario","fix_problem"}<=set(values) or values["fix_scenario"] not in fix.PROBLEM_SCENARIOS[values["fix_problem"]]:
        raise ValueError("invalid_fix_scenario")
    return values

def components(source,label,server,state,original_facts,review,now):
    if not isinstance(review,dict) or set(review)!=REVIEW_KEYS or review["schema"]!="fix_test_review.v1" or type(review["scan_limited"]) is not bool or type(review["public_channel_count"]) is not int or state not in ("planned","claimed_fixed"):
        raise ValueError("invalid_fix_test_review")
    rows,pointers=review["rows"],review["unresolved"]
    if not isinstance(rows,list) or not isinstance(pointers,list) or len(rows)+len(pointers)>13:raise ValueError("fix_test_bound")
    fields=original_values(original_facts);seen_urls=set();seen_tokens=set();facts=[];repro=[]
    def add(r,section,text):
        url,token,rev,ts,edit=(r[k] for k in ("url","source_token","revision","source_date","edit_date"))
        cls,scope=r["source_class"],r["source_scope"]
        if not isinstance(url,str) or not PUBLIC_TG.fullmatch(url) or url==source["url"] or int(url.rsplit("/",1)[1])>2**31-1 or not isinstance(scope,str) or not re.fullmatch(r"[a-f0-9]{32}",scope):raise ValueError("invalid_fix_test_source")
        if cls=="official_peer":
            if not TG.fullmatch(url) or scope!=source["native_scope"] or not int(source["url"].rsplit("/",1)[1])<int(url.rsplit("/",1)[1]):raise ValueError("invalid_fix_test_native_order")
        elif cls=="public_channel_report":
            if TG.fullmatch(url) or scope==source["native_scope"]:raise ValueError("invalid_fix_test_public_scope")
        else:raise ValueError("invalid_fix_test_source_class")
        if (not isinstance(token,str) or not TOKEN.fullmatch(token) or token==source["source_token"] or type(rev) is not int or not 1<=rev<=2**31-1
            or type(ts) is not int or not source["source_date"]<ts<=now or edit is not None and (type(edit) is not int or not ts<=edit<=now) or rev>1 and edit is None
            or type(r["target_revision"]) is not int or r["target_revision"]!=source["revision"] or r["target_source_token"]!=source["source_token"]
            or url in seen_urls or token in seen_tokens):raise ValueError("unbound_fix_test_source")
        seen_urls.add(url);seen_tokens.add(token)
        ref=_digest([source["source_token"],r,section])[:24];date=dt.datetime.fromtimestamp(ts,dt.timezone.utc).isoformat()
        facts.append(_fact(ref,section,text,url,token,date,"source_post_date"));return ref
    for r in rows:
        if (not isinstance(r,dict) or set(r)!=ROW_KEYS or (r["server"],r["label"])!=(server,label) or "fix_versions" not in fields
            or r["version"]!=fields["fix_versions"]["after"] or any(r[k]!=fields[k] for k in ("fix_scenario","fix_problem"))
            or source["edit_date"] is not None and source["edit_date"]>=r["source_date"]):raise ValueError("unbound_fix_test_conditions")
        n,k=r["attempts"],r["failures"]
        if type(n) is not int or type(k) is not int or not 1<=n<=1000 or not 0<=k<=n or r["outcome"]!=("reported_reproduction" if k else "reported_no_reproduction"):
            raise ValueError("invalid_fix_test_count")
        text="В связанном отчёте указана версия "+r["version"]+"; сценарий — "+fix.field_value("fix_scenario",r["fix_scenario"])+"; попыток "+str(n)+", воспроизведений ошибки "+str(k)+"."
        ref=add(r,"notice_fix_test",text)
        if k:repro.append(ref)
    for r in pointers:
        if not isinstance(r,dict) or set(r)!=POINTER_KEYS or r["reason"] not in POINTER_REASONS:raise ValueError("invalid_fix_test_pointer")
        if r["reason"]=="prior_fix_revision_unknown" and (source["edit_date"] is None or source["edit_date"]<r["source_date"]):raise ValueError("invalid_fix_pointer_time")
        if r["reason"]=="fix_version_unverified" and "fix_versions" in fields:raise ValueError("invalid_fix_pointer_scope")
        add(r,"notice_fix_test_pointer","Есть точная ссылка на отчёт о проверке; сопоставимость не установлена.")
    if rows!=sorted(rows,key=lambda r:(r["source_date"],r["url"])) or pointers!=sorted(pointers,key=lambda r:(r["source_date"],r["url"])) or review!=result(rows,pointers,review["scan_limited"],state) or any(review[k] is not False for k in ("implementation_verified","independent_confirmation","publication_ready")):
        raise ValueError("unbound_fix_test_summary")
    conflicts=[]
    if state=="claimed_fixed" and repro:
        refs=[f["ref"] for f in original_facts if f["section"] in ("notice_announcement","notice_fix_versions","notice_fix_scenario","notice_fix_problem")]
        conflicts.append(dict(kind=CONFLICT,refs=sorted(refs+repro)))
    missing=list(BASE_MISSING)
    if pointers:missing.append("fix_test_scope_unresolved")
    if review["scan_limited"]:missing.append("fix_test_scan_limited")
    if conflicts:missing.append("fix_reported_reproduction_unresolved")
    return facts,conflicts,sorted(missing)
