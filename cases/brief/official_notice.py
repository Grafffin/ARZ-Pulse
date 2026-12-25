"""First-class local review of an exact current official notice.

A native post is a case-local observation, not a confirmed event. No
projection is persisted in the main stream and no source is contacted.
"""
import datetime as dt
import hashlib
import re
import sqlite3
from .observed import _require_snapshot,_fact,_card,_digest
from editorial_ui.official_notice import current_source,parse_notice,HANDLE,NOTICE_KEY,notice_key
from editorial_ui.official_notice_context import FormContext
from radar_v1.rules.observed_readiness import _rule,_base
KEY=NOTICE_KEY
RETENTION=3*86400
FIELD_NAMES={"specification":"комплектация","availability":"доступность","acquisition":"способ получения",
             "scope":"сервер","responsible_authority":"ответственный","deadline":"дедлайн",
             "eligibility":"условия участия","application_form":"указанная форма"}
VALUES={"base":"базовая","sport":"спортивная","premium":"премиальная",
        "dealership":"автосалон","auction":"аукцион","game_shop":"игровой магазин","event_reward":"награда за событие",
        "available_stated":"доступен (заявлено)","announced":"анонсирован","upcoming_stated":"скоро",
        "server_staff_stated":"администрация сервера (заявлено)"}

def field_value(key,v):
    if key=="deadline":return dt.datetime.fromtimestamp(v["utc"],dt.timezone.utc).isoformat()
    if key=="eligibility":return "всем игрокам" if v["kind"]=="all_players_stated" else "от "+str(v["level"])+" уровня"
    return VALUES.get(v,v)

def _read_notice_observation(app,c,key,revision,now,peer):
    """Internal exact lookup after current_source on the same held snapshot."""
    _require_snapshot(c,now)
    m=KEY.fullmatch(key) if isinstance(key,str) else None
    if not m or int(m[2])>2**31-1 or revision is not None and (type(revision) is not int or revision<1):return None
    mid=int(m[2])
    if notice_key(peer,mid)!=key:return None
    row=c.execute("""SELECT m.ts,substr(coalesce(m.text,''),1,16001),l.revision,l.deleted,l.edit_ts
       FROM messages m JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
       WHERE m.chat=? AND m.id=?""",(peer,mid)).fetchone()
    if not row:return None
    ts,body,rev,deleted,edit=row
    if (type(ts) is not int or not now-RETENTION<ts<=now or type(rev) is not int or not 1<=rev<=2**31-1
        or revision is not None and rev!=revision or type(deleted) is not int or deleted!=0
        or type(edit) is not int or not 0<=edit<=now or edit and edit<ts or rev>1 and not edit):return None
    servers={r["server"] for r in app.EXT_FORUM_CONFIG.values() if isinstance(r,dict) and isinstance(r.get("server"),str)}
    parsed=parse_notice(body,servers)
    if not parsed:return None
    url=f"https://t.me/{HANDLE}/{mid}"
    if app.editorial_tg_url(url)!=(HANDLE,mid):return None
    token=_digest(["official_notice.v1",peer,mid,ts,rev,edit,hashlib.sha256(body.encode()).hexdigest()])
    return dict(parsed=parsed,url=url,revision=rev,source_token=token,source_date=ts,edit_date=edit or None)


def read_notice_card(app,c,key,revision,now):
    _require_snapshot(c,now)
    peer,proof,reason=current_source(app,c,now)
    if reason:return None
    observation=_read_notice_observation(app,c,key,revision,now,peer)
    if not observation:return None
    parsed=observation["parsed"];url=observation["url"];rev=observation["revision"]
    token=observation["source_token"];ts=observation["source_date"];edit=observation["edit_date"]
    date=dt.datetime.fromtimestamp(ts,dt.timezone.utc).isoformat()
    rule=parsed["rule_id"]
    text=("В публикации заявлено о добавлении нового автомобиля «"+parsed["label"]+"»." if rule=="G01" else
          "В публикации объявлена акция «"+parsed["label"]+"» на сервере "+parsed["server"]+".")
    facts=[_fact(_digest([token,"announcement"])[:24],"notice_announcement",text,url,token,date,"source_post_date")]
    for field,d in sorted(parsed["reported_fields"].items()):
        v=field_value(field,d["value"])
        facts.append(_fact(_digest([token,field,d["line"]])[:24],"notice_"+field,
                          "В публикации указано: "+FIELD_NAMES[field]+" — "+v+".",
                          url,token,date,"source_post_date"))
    missing=["event_execution_not_verified","notice_"+rule.lower()+"_independent_proof_missing"]+["notice_missing_"+f for f in parsed["missing"]]
    card=_card(key,rev,"official_notice",facts,missing,[],now,[parsed["server"]] if parsed["server"] else [])
    card["notice_rule"]=rule
    card["notice_source"]={"url":url,"native_scope":key.split(":")[1],"revision":rev,"source_token":token,"source_date":ts,
                           "edit_date":edit or None,"statement_only":True}
    card["notice_label"]=parsed["label"]
    card["notice_fields"]=sorted(parsed["reported_fields"])
    # The form link is structurally safe but its purpose and eligibility are
    # not verified. Only exact locally retained listing metadata, if present.
    form=parsed["reported_fields"].get("application_form")
    if form:
        try:card["notice_form"]=FormContext(app,c,now).lookup(form["value"],parsed["server"])
        except (sqlite3.Error,ValueError,TypeError):
            card["notice_form"]={"url":form["value"],"local_state":"local_read_unavailable","source_revision":None,"same_configured_server":None,"form_verified":False}
    if "notice_form" in card:
        # Ordinary rediscovery of an unchanged listing must not create a
        # different queue generation. Staleness crossing the 7d threshold,
        # revision, scope or availability of the listing still changes it.
        card["notice_form"].pop("listing_last_seen",None)
    card["digest"]=_digest({k:v for k,v in card.items() if k!="digest"})
    return card

def notice_readiness(card):
    return _base(card,[_rule(card["notice_rule"],[f["ref"] for f in card["facts"]],
                       card["missing"],"observed_partial")])
