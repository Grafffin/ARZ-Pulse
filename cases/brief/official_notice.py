"""First-class local review of an exact current official notice.

A native post is a case-local observation, not a confirmed event. No
projection is persisted in the main stream and no source is contacted.
"""
import datetime as dt
import re
import sqlite3
from .observed import _require_snapshot,_fact,_card,_digest
from editorial_ui.official_notice import current_source,parse_notice,HANDLE,NOTICE_KEY,notice_key
from editorial_ui.official_notice_context import FormContext
from editorial_ui import notice_item_change as item
from editorial_ui import notice_rewards as reward
from editorial_ui import notice_patch_fix as fix
from editorial_ui import notice_season as season
from editorial_ui import notice_speed as speed
from editorial_ui import notice_ranking as rank
from editorial_ui.official_notice_corrections import NoticeCorrectionIndex,source_token
from .official_notice_review import make_review,correction_components
from radar_v1.rules.observed_readiness import _rule,_base
KEY=NOTICE_KEY
RETENTION=3*86400
FIELD_NAMES={"specification":"комплектация","availability":"доступность","acquisition":"способ получения",
             "scope":"сервер","responsible_authority":"ответственный","deadline":"дедлайн",
             "eligibility":"условия участия","application_form":"указанная форма",
             "version_pair":"заявленные версии","property_change":"заявленное изменение свойства","activation":"условия активации","restriction":"ограничение","item_id":"ID игрового предмета","description_links":"точные описания до и после",
             "reward_container_id":"ID игрового кейса или события","reward_version":"заявленная версия списка","reward_list":"возможные награды","fix_versions":"заявленные версии исправления","fix_scenario":"сценарий проверки","fix_problem":"описанная ошибка"}
FIELD_NAMES.update({k:v.lower() for k,v in season.NAMES.items()})
FIELD_NAMES.update({k:v.lower() for k,v in speed.NAMES.items()})
FIELD_NAMES.update({k:v.lower() for k,v in rank.NAMES.items()})
VALUES={"base":"базовая","sport":"спортивная","premium":"премиальная",
        "dealership":"автосалон","auction":"аукцион","game_shop":"игровой магазин","event_reward":"награда за событие",
        "available_stated":"доступен (заявлено)","announced":"анонсирован","upcoming_stated":"скоро",
        "server_staff_stated":"администрация сервера (заявлено)"}

def field_value(key,v):
    if key in item.FIELDS:return item.field_value(key,v)
    if key in reward.FIELDS:return reward.field_value(key,v)
    if key in fix.FIELDS:return fix.field_value(key,v)
    if key in season.FIELDS:return season.field_value(key,v)
    if key in speed.FIELDS:return speed.field_value(key,v)
    if key in rank.FIELDS:return rank.field_value(key,v)
    if key=="deadline":return dt.datetime.fromtimestamp(v["utc"],dt.timezone.utc).isoformat()
    if key=="eligibility":return "всем игрокам" if v["kind"]=="all_players_stated" else "от "+str(v["level"])+" уровня"
    return VALUES.get(v,v)

def announcement_text(rule,label,server,reward_kind=None,fix_state=None):
    if rule=="G01":return "В публикации заявлено о добавлении нового автомобиля «"+label+"»."
    if rule=="I01" and server:return "В публикации объявлена акция «"+label+"» на сервере "+server+"."
    if rule=="G03" and server:return "В публикации заявлено об изменении свойства предмета «"+label+"» на сервере "+server+"."
    if rule=="G04" and server and isinstance(reward_kind,str) and reward_kind in reward.KIND_TEXT:return "В публикации указан список возможных наград "+reward.KIND_TEXT[reward_kind]+" «"+label+"» на сервере "+server+"."
    if rule=="F11" and server and fix_state in ("planned","claimed_fixed"):return "В публикации "+("анонсировано исправление" if fix_state=="planned" else "заявлено об исправлении")+" механики «"+label+"» на сервере "+server+"."
    if rule=="F12" and server:return "В публикации объявлена сезонная система прогресса «"+label+"» на сервере "+server+"."
    if rule=="G02" and server:return "В публикации заявлен рекорд скорости автомобиля «"+label+"» на сервере "+server+"."
    if rule=="G05" and server:return "В публикации указан игровой рейтинг «"+label+"» на сервере "+server+"."
    raise ValueError("invalid_notice_announcement_scope")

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
    token=source_token(peer,mid,ts,rev,edit,body)
    return dict(parsed=parsed,url=url,revision=rev,source_token=token,source_date=ts,edit_date=edit or None)


def read_notice_card(app,c,key,revision,now,*,correction_index=None):
    _require_snapshot(c,now)
    index=correction_index if correction_index is not None else NoticeCorrectionIndex(app,c,now)
    if not isinstance(index,NoticeCorrectionIndex) or index.app is not app or index.c is not c or index.now!=now:
        raise ValueError("unbound_notice_correction_snapshot")
    peer=index.peer
    if index.reason:return None
    observation=_read_notice_observation(app,c,key,revision,now,peer)
    if not observation:
        review=index.difference_for_case(key,revision)
        if review is None:return None
        from .item_difference_review import build_card
        return build_card(key,review,now)
    parsed=observation["parsed"];url=observation["url"];rev=observation["revision"]
    token=observation["source_token"];ts=observation["source_date"];edit=observation["edit_date"]
    date=dt.datetime.fromtimestamp(ts,dt.timezone.utc).isoformat()
    rule=parsed["rule_id"]
    text=announcement_text(rule,parsed["label"],parsed["server"],parsed.get("reward_kind"),parsed.get("fix_state"))
    facts=[_fact(_digest([token,"announcement"])[:24],"notice_announcement",text,url,token,date,"source_post_date")]
    for field,d in sorted(parsed["reported_fields"].items()):
        v=field_value(field,d["value"])
        facts.append(_fact(_digest([token,field,d["line"]])[:24],"notice_"+field,
                          "В публикации указано: "+FIELD_NAMES[field]+" — "+v+".",
                          url,token,date,"source_post_date"))
    missing=["event_execution_not_verified","notice_"+rule.lower()+"_independent_proof_missing"]+["notice_missing_"+f for f in parsed["missing"]]
    source={"url":url,"native_scope":key.split(":")[1],"revision":rev,"source_token":token,"source_date":ts,
            "edit_date":edit or None,"statement_only":True}
    review=make_review(index.for_case(key,observation))
    correction_facts,conflicts,extra_missing=correction_components(key,rule,source,facts,review,now)
    pair_review=None
    pair_facts=[];pair_conflicts=[];pair_missing=[]
    if rule=="G03":
        from editorial_ui.notice_item_descriptions import read_item_descriptions
        from .item_description_review import comparison_components
        pair_review=read_item_descriptions(app,c,now,peer,observation)
        pair_facts,pair_conflicts,pair_missing=comparison_components(source,parsed["label"],parsed["server"],facts,pair_review,now)
    reward_review=None
    reward_facts=[];reward_conflicts=[];reward_missing=[]
    if rule=="G04":
        from .reward_report_review import components
        reward_review=index.reward_for_case(key,observation)
        reward_facts,reward_conflicts,reward_missing=components(source,parsed["label"],parsed["server"],parsed["reward_kind"],facts,reward_review,now)
    fix_review=None;fix_facts=[];fix_conflicts=[];fix_missing=[]
    if rule=="F11":
        from .fix_test_review import components
        fix_review=index.fix_for_case(key,observation)
        fix_facts,fix_conflicts,fix_missing=components(source,parsed["label"],parsed["server"],parsed["fix_state"],facts,fix_review,now)
    speed_review=None;speed_facts=[];speed_missing=[]
    if rule=="G02":
        from .speed_report_review import components
        speed_review=index.speed_for_case(key,observation)
        speed_facts,speed_missing=components(source,parsed["label"],parsed["server"],facts,speed_review,now)
    card=_card(key,rev,"official_notice",facts+correction_facts+pair_facts+reward_facts+fix_facts+speed_facts,missing+extra_missing+pair_missing+reward_missing+fix_missing+speed_missing,conflicts+pair_conflicts+reward_conflicts+fix_conflicts,now,[parsed["server"]] if parsed["server"] else [])
    if speed_review is not None:card["notice_speed_review"]=speed_review
    if fix_review is not None:card.update(notice_fix_review=fix_review,notice_fix_state=parsed["fix_state"])
    if reward_review is not None:card["notice_reward_review"]=reward_review
    if pair_review is not None:card["notice_item_description_review"]=pair_review
    if rule=="G04":card["notice_reward_kind"]=parsed["reward_kind"]
    card["notice_rule"]=rule
    card["notice_source"]=source
    card["notice_correction_review"]=review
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
    refs=[f["ref"] for f in card["facts"] if not f["section"].startswith("notice_correction_")]
    rules=[_rule(card["notice_rule"],refs,card["missing"],"conflict_review" if card["conflicts"] else "observed_partial")]
    # F10 is a cross-cutting investigation lens, not a second event or job.
    # An attributed discrepancy is not verified implementation evidence.
    discrepancy=[x for x in card["conflicts"] if x["kind"] in ("item_description_comparison_disagrees","fix_reported_reproduction_unresolved")]
    if discrepancy:
        refs=sorted({r for x in discrepancy for r in x["refs"]})
        rules.append(_rule("F10",refs,["f10_independent_matching_observations_missing","f10_actual_state_unverified","f10_scope_unverified"],"conflict_review"))
    correction_conflicts=[x for x in card["conflicts"] if x["kind"].startswith("notice_")]
    if correction_conflicts:
        refs=sorted({r for x in correction_conflicts for r in x["refs"]})
        rules.append(_rule("K08",refs,["notice_correction_authority_and_execution_unverified"],"conflict_review"))
        if any(x.get("field")=="deadline" for x in correction_conflicts):
            rules.append(_rule("F09",refs,["notice_correction_authority_and_execution_unverified"],"conflict_review"))
    elif card["notice_correction_review"]["scan_limited"]:
        rules.append(_rule("K08",refs,["notice_correction_scan_limited"],"blocked"))
    return _base(card,rules)
