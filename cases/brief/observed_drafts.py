"""P52/P53: private read-only drafts from current observed research cards.
Deterministic attributed sentences, no generative prose or model, no publication.
A digest binds the complete current projection, including conflicts and gaps.
"""
from __future__ import annotations
from datetime import datetime,date
import re
from .dependencies import digest,dependency_map,TOKEN,REF
from .observed import FORUM,HELP,TG
from .auction_schedule import valid_time

VERSION="observed-draft-1"
KINDS={"auction","official_story","official_update","official_notice","complaint"}
GROUPS={
 "complaint":("original","current_reply","other_reply"),
 "auction":("opening","result"),
 "official_story":("announced_start_date","announced_end_date","bonus_rule","reward_vehicle_mentioned","channel_promo_teaser_level","promo_code_issued"),
 "official_update":("date","changes","patch_selection","patch_fix_statement","patch_fix_version"),
 "official_notice":("notice_announcement","notice_specification","notice_availability","notice_acquisition","notice_scope","notice_responsible_authority","notice_deadline","notice_eligibility","notice_application_form","notice_version_pair","notice_property_change","notice_activation","notice_restriction","notice_item_id","notice_description_links","notice_item_description_before","notice_item_description_after","notice_reward_container_id","notice_reward_version","notice_reward_list","notice_reward_observation","notice_reward_observation_pointer","notice_fix_versions","notice_fix_scenario","notice_fix_problem","notice_season_start","notice_season_end","notice_season_award","notice_season_daily_cap","notice_season_level_cost","notice_season_reset","notice_speed_claim","notice_speed_track","notice_speed_configuration","notice_speed_version","notice_speed_method","notice_speed_runs","notice_speed_report","notice_speed_report_pointer","notice_rank_period","notice_rank_stage","notice_rank_metric","notice_rank_coverage","notice_rank_table","notice_fix_test","notice_fix_test_pointer","notice_correction_reward_list","notice_correction_version_pair","notice_correction_property_change","notice_correction_activation","notice_correction_restriction","notice_correction_specification","notice_correction_availability","notice_correction_acquisition","notice_correction_responsible_authority","notice_correction_deadline","notice_correction_eligibility","notice_correction_application_form","notice_correction_pointer"),
}
MAX_SENTENCES=24
AMOUNT=r"[1-9][0-9]{0,2}(?: [0-9]{3}){0,6}"
CURRENCY=r"(?:SA\$|VC\$|AZ|\$ \(тип валюты не указан\))"
ALIAS=r"[A-Za-z][A-Za-z0-9]{1,17}_[A-Za-z][A-Za-z0-9]{1,17}"
DATE=r"20[0-9]{2}-[0-9]{2}-[0-9]{2}"

def _date(value):
    if not isinstance(value,str) or not re.fullmatch(DATE,value):return False
    try:date.fromisoformat(value);return True
    except ValueError:return False

def _source_date(value):
    if not isinstance(value,str) or not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}(?:T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?(?:Z|[+-][0-9]{2}:[0-9]{2})?)?",value):return False
    try:datetime.fromisoformat(value.replace("Z","+00:00"));return True
    except ValueError:return False

def _money(value,limit=10**19-1):
    try:return bool(re.fullmatch(AMOUNT,value) and 0<int(value.replace(" ",""))<=limit)
    except (ValueError,TypeError):return False

def _bound_text(value):
    return isinstance(value,str) and 1<=len(value)<=1200 and not any(ord(ch)<32 for ch in value)

def _valid_fact(f,kind,key):
    if not isinstance(f,dict) or not isinstance(f.get("ref"),str) or not REF.fullmatch(f["ref"]) or not isinstance(f.get("source_token"),str) or not TOKEN.fullmatch(f["source_token"]) or f.get("status")!="source_statement_only" or f.get("section") not in GROUPS[kind] or not _bound_text(f.get("attributed_text")) or not _source_date(f.get("source_date")):
        return False
    url=f.get("source_url")
    if not isinstance(url,str):return False
    if kind in ("auction","complaint"):
        m=FORUM.fullmatch(url)
        return bool(m and key=="forum:"+m[1] and f.get("date_kind")=="source_post_date")
    if kind=="official_update":
        m=HELP.fullmatch(url)
        return bool(m and key=="official:"+m[1] and f.get("date_kind")=="explicit_effective_date" and _date(f["source_date"]))
    if kind=="official_notice":
        if f["section"].startswith(("notice_reward_observation","notice_fix_test","notice_speed_report")):
            from .reward_report_review import PUBLIC_TG
            return bool(PUBLIC_TG.fullmatch(url) and key.startswith("notice:") and f.get("date_kind")=="source_post_date")
        return bool(TG.fullmatch(url) and key.startswith("notice:") and
                    (f["section"].startswith(("notice_correction_","notice_item_description_","notice_reward_observation","notice_fix_test","notice_speed_report")) or key.rsplit(":",1)[1]==url.rsplit("/",1)[1])
                    and f.get("date_kind")=="source_post_date")
    return bool(TG.fullmatch(url) and f.get("date_kind")=="source_post_date")

def observed_dependency_map(card):
    if not isinstance(card,dict) or card.get("schema")!="observed_research_card.v1" or card.get("publication_ready") is not False or card.get("model_used") is not False or card.get("authority_verified") is not False or card.get("digest")!=digest({k:v for k,v in card.items() if k!="digest"}):
        raise ValueError("invalid_observed_card")
    kind,key,rev=card.get("kind"),card.get("key"),card.get("revision")
    if kind not in KINDS-{"complaint"} or not isinstance(key,str):
        raise ValueError("invalid_genre")
    if kind=="official_story":
        if not re.fullmatch(r"[a-f0-9]{32}",key) or not isinstance(rev,str) or not TOKEN.fullmatch(rev):raise ValueError("invalid_story_revision")
    elif type(rev) is not int or rev<1:raise ValueError("invalid_event_revision")
    facts=card.get("facts")
    if not isinstance(facts,list) or not 1<=len(facts)<=100 or not all(_valid_fact(f,kind,key) for f in facts) or len({f["ref"] for f in facts})!=len(facts):
        raise ValueError("invalid_observed_facts")
    # Same token cannot attest a different source URL/date in a projection.
    sources={};expected={}
    for f in facts:
        k=(f["source_url"],f["source_token"],f["source_date"],f["date_kind"])
        if f["source_token"] in sources and sources[f["source_token"]]!=k:raise ValueError("ambiguous_source_token")
        sources[f["source_token"]]=k;expected.setdefault(k,set()).add(f["ref"])
    timeline=card.get("timeline")
    if not isinstance(timeline,list) or len(timeline)>100:raise ValueError("invalid_timeline")
    actual={}
    for x in timeline:
        if not isinstance(x,dict) or set(x)!={"source_url","source_token","source_date","date_kind","refs"} or not isinstance(x["refs"],list) or not all(isinstance(r,str) for r in x["refs"]) or len(set(x["refs"]))!=len(x["refs"]):raise ValueError("invalid_timeline_entry")
        k=(x["source_url"],x["source_token"],x["source_date"],x["date_kind"])
        if k in actual:raise ValueError("duplicate_timeline_entry")
        actual[k]=set(x["refs"])
    if actual!=expected:raise ValueError("timeline_not_bound")
    if kind=="official_notice":
        source=card.get("notice_source")
        label=card.get("notice_label");rule=card.get("notice_rule");scope=card.get("server_source_labels")
        from editorial_ui.official_notice import LABEL,BAD_LABEL
        if not isinstance(source,dict) or set(source)!={"url","native_scope","revision","source_token","source_date","edit_date","statement_only"} or source["statement_only"] is not True or type(source["revision"]) is not int or source["revision"]!=rev or not 1<=rev<=2**31-1 or source["source_token"] not in sources or source["url"]!="https://t.me/arizona_rpcom/"+key.rsplit(":",1)[1]:
            raise ValueError("invalid_notice_source")
        if not re.fullmatch(r"notice:[a-f0-9]{32}:[1-9][0-9]{0,9}",key) or int(key.rsplit(":",1)[1])>2**31-1 or source["native_scope"]!=key.split(":")[1] or rule not in ("G01","I01","G03","F06","G04","F11","F12","G02","G05"):raise ValueError("invalid_notice_key")
        stamp=source["source_date"];edit=source["edit_date"]
        if type(stamp) is not int or not 1<=stamp<=4102444800 or edit is not None and (type(edit) is not int or not stamp<=edit<=4102444800) or rev>1 and edit is None:
            raise ValueError("invalid_notice_time")
        from datetime import timezone
        if sources[source["source_token"]]!=(source["url"],source["source_token"],datetime.fromtimestamp(stamp,timezone.utc).isoformat(),"source_post_date"):
            raise ValueError("unbound_notice_source")
        if not isinstance(label,str) or not re.fullmatch(LABEL,label) or BAD_LABEL.search(label) or not isinstance(scope,list) or len(scope)>1 or any(not isinstance(x,str) or not re.fullmatch(r"[A-Za-z][A-Za-z -]{0,39}",x) for x in scope) or card.get("server_verified") is not False:
            raise ValueError("invalid_notice_label_or_scope")
        if rule=="F06":
            from .item_difference_review import validate_card
            if "notice_reward_kind" in card or "notice_reward_review" in card or "notice_fix_state" in card or "notice_fix_review" in card or "notice_speed_review" in card or any(f["section"].startswith("notice_speed_report") for f in facts):raise ValueError("unexpected_reward_kind")
            validate_card(card)
        else:
            if "notice_item_difference_review" in card:raise ValueError("unexpected_same_version_review")
            original_facts=[f for f in facts if not f["section"].startswith(("notice_correction_","notice_item_description_","notice_reward_observation","notice_fix_test","notice_speed_report"))]
            pair_facts=[f for f in facts if f["section"].startswith("notice_item_description_")]
            reward_facts=[f for f in facts if f["section"].startswith("notice_reward_observation")]
            fix_facts=[f for f in facts if f["section"].startswith("notice_fix_test")]
            speed_facts=[f for f in facts if f["section"].startswith("notice_speed_report")]
            correction_facts=[f for f in facts if f["section"].startswith("notice_correction_")]
            if not original_facts or any(f["source_token"]!=source["source_token"] or f["source_url"]!=source["url"] for f in original_facts):
                raise ValueError("unbound_notice_original_facts")
            main=[f for f in original_facts if f["section"]=="notice_announcement"]
            from .official_notice import announcement_text
            from editorial_ui import notice_item_change as item
            from editorial_ui import notice_rewards as reward
            from editorial_ui import notice_patch_fix as fix
            from editorial_ui import notice_season as season
            from editorial_ui import notice_speed as speed
            from editorial_ui import notice_ranking as rank
            reward_kind=card.get("notice_reward_kind")
            if rule!="G04" and ("notice_reward_kind" in card or "notice_reward_review" in card or reward_facts):raise ValueError("unexpected_reward_kind")
            fix_state=card.get("notice_fix_state")
            if rule!="G02" and ("notice_speed_review" in card or speed_facts):raise ValueError("unexpected_speed_review")
            if rule!="F11" and ("notice_fix_state" in card or "notice_fix_review" in card or fix_facts):raise ValueError("unexpected_fix_review")
            expected_text=announcement_text(rule,label,scope[0] if scope else None,reward_kind,fix_state)
            if len(main)!=1 or main[0]["attributed_text"]!=expected_text:raise ValueError("invalid_notice_announcement")
            fields=card.get("notice_fields")
            allowed={"G01":{"specification","availability","acquisition","scope"},"I01":{"responsible_authority","deadline","eligibility","application_form"},"G03":set(item.FIELDS),"G04":set(reward.FIELDS),"F11":set(fix.FIELDS),"F12":set(season.FIELDS),"G02":set(speed.FIELDS),"G05":set(rank.FIELDS)}[rule]
            if not isinstance(fields,list) or fields!=sorted(f["section"].removeprefix("notice_") for f in original_facts if f["section"]!="notice_announcement") or len(set(fields))!=len(fields) or not set(fields)<=allowed:
                raise ValueError("invalid_notice_fields")
            if rule=="G03" and ("property_change" not in fields or len(scope)!=1):
                raise ValueError("invalid_item_notice_basis")
            if rule=="G04" and (reward_kind not in reward.KIND_TEXT or len(scope)!=1 or "reward_list" not in fields):
                raise ValueError("invalid_reward_notice_basis")
            if rule=="F11" and (fix_state not in ("planned","claimed_fixed") or len(scope)!=1 or not {"fix_scenario","fix_problem"}<=set(fields)):
                raise ValueError("invalid_fix_notice_basis")
            if rule=="G05":
                if len(scope)!=1 or "rank_table" not in fields:raise ValueError("invalid_rank_basis")
                rank.card_values(card)
            if rule=="G02":
                if len(scope)!=1 or "speed_claim" not in fields:raise ValueError("invalid_speed_basis")
                speed.card_values(card)
            if rule=="F12":
                if len(scope)!=1 or not fields:raise ValueError("invalid_season_basis")
                season.card_values(card)
            if any(not _official_notice(f) for f in original_facts):raise ValueError("invalid_notice_statement")
            if "scope" in fields and (not scope or not any(f["section"]=="notice_scope" and f["attributed_text"]=="В публикации указано: сервер — "+scope[0]+"." for f in facts)):
                raise ValueError("unbound_notice_scope")
            form=card.get("notice_form")
            if ("application_form" in fields)!=(form is not None):raise ValueError("unbound_notice_form")
            if form is not None:
                if not isinstance(form,dict) or form.get("form_verified") is not False or not re.fullmatch(r"https://forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/",form.get("url","")) or not any(f["section"]=="notice_application_form" and f["attributed_text"]=="В публикации указано: указанная форма — "+form["url"]+"." for f in facts):raise ValueError("unbound_notice_form")
            from .official_notice_review import correction_components
            expected_facts,expected_conflicts,expected_missing=correction_components(key,rule,source,original_facts,card.get("notice_correction_review"),card.get("as_of"))
            if correction_facts!=expected_facts:raise ValueError("unbound_notice_correction_projection")
            if rule=="G03":
                from .item_description_review import comparison_components,MISSING_PAIR
                pf,pc,pm=comparison_components(source,label,scope[0],original_facts,card.get("notice_item_description_review"),card.get("as_of"))
                if pair_facts!=pf or (MISSING_PAIR in card["missing"])!=(MISSING_PAIR in pm):raise ValueError("unbound_item_description_projection")
                expected_conflicts+=pc;expected_missing+=pm
            elif pair_facts or "notice_item_description_review" in card:raise ValueError("unexpected_item_description_projection")
            if rule=="G04":
                from .reward_report_review import components as reward_components
                rf,rc,rm=reward_components(source,label,scope[0],reward_kind,original_facts,card.get("notice_reward_review"),card.get("as_of"))
                if rf!=reward_facts or ("reward_observation_missing" in card["missing"])!=("reward_observation_missing" in rm):raise ValueError("unbound_reward_report_projection")
                expected_conflicts+=rc;expected_missing+=rm
            if rule=="F11":
                from .fix_test_review import components as fix_components
                ff,fc,fm=fix_components(source,label,scope[0],fix_state,original_facts,card.get("notice_fix_review"),card.get("as_of"))
                if ff!=fix_facts:raise ValueError("unbound_fix_test_projection")
                expected_conflicts+=fc;expected_missing+=fm
            if rule=="G02":
                from .speed_report_review import components as speed_components
                sf,sm=speed_components(source,label,scope[0],original_facts,card.get("notice_speed_review"),card.get("as_of"))
                if sf!=speed_facts:raise ValueError("unbound_speed_report_projection")
                expected_missing+=sm
            if card["conflicts"]!=expected_conflicts or not set(expected_missing)<=set(card["missing"]) or card["state"]!=("conflict_review" if expected_conflicts else "research_only"):
                raise ValueError("unbound_notice_correction_projection")
    if kind=="official_update" and "patch_change_review" in card:
        from .patch_change_review import validate_review
        validate_review(card)
    elif "patch_change_review" in card or any(f["section"]=="patch_selection" for f in facts):
        raise ValueError("unbound_patch_selection")
    if kind=="official_update" and "patch_fix_review" in card:
        from .patch_fix_review import validate_review as validate_fix_review
        validate_fix_review(card)
    elif "patch_fix_review" in card or any(f["section"] in ("patch_fix_statement","patch_fix_version") for f in facts):
        raise ValueError("unbound_patch_fix_review")
    elif kind=="official_update" and card.get("patch_change_review") and any(r["action"]=="fixed" for r in card["patch_change_review"]["candidate_rows"]) and "patch_fix_review_unavailable" not in card["missing"]:
        raise ValueError("missing_patch_fix_review")
    if not isinstance(card.get("conflicts"),list) or not isinstance(card.get("missing"),list) or not all(isinstance(x,str) for x in card["missing"]):raise ValueError("invalid_missing_or_conflict")
    all_refs={f["ref"] for f in facts}
    for x in card["conflicts"]:
        if not isinstance(x,dict) or not isinstance(x.get("refs"),list) or not all(isinstance(r,str) for r in x["refs"]) or not set(x["refs"])<=all_refs:raise ValueError("unbound_conflict")
    return dict(schema="observed_projection_dependencies.v1",
                projection_token=digest({k:v for k,v in card.items() if k not in ("digest","as_of")}),
                source_tokens=sorted(sources),authority_verified=False,publication_ready=False)

COMPLAINT_DECISION={
 "accepted_mentioned":"жалоба названа принятой","rejected_mentioned":"жалоба названа отклонённой",
 "denied_mentioned":"сформулирован отказ","approved_mentioned":"сформулировано одобрение",
 "penalty_correct":"наказание названо обоснованным","penalty_removed":"сказано о снятии наказания",
 "penalty_error":"наказание названо ошибочным","staff_action":"упомянуто действие в отношении администратора",
 "review_no_violation":"сказано, что нарушений не выявлено","partial":"сформулировано частичное решение",
}
def _complaint(f):
    kind,value=f.get("typed_kind"),f.get("typed_value");section=f["section"]
    if not isinstance(value,str):return None
    prefix={"original":"В исходном заявлении ","current_reply":"В выбранном ответе ","other_reply":"В другом ответе "}[section]
    modality="reported_context"
    if kind=="penalty_duration_mentioned":
        m=re.fullmatch(r"(ban|mute|jail|warn):([1-9][0-9]{0,5}):(days|hours|minutes)",value)
        if not m:return None
        text=prefix+"упомянут срок "+{"ban":"блокировки","mute":"мута","jail":"деморгана","warn":"предупреждения"}[m[1]]+": "+m[2]+" "+{"days":"дн.","hours":"ч.","minutes":"мин."}[m[3]]
        modality="reported_duration_not_execution"
    elif kind=="rule_reference_mentioned" and re.fullmatch(r"[1-9][0-9]{0,2}(?:\.[0-9]{1,3}){1,3}",value):
        text=prefix+"упомянут пункт правил "+value
        modality="reported_rule_not_applicability"
    elif kind in ("outcome_phrase_mentioned","administrative_statement_mentioned") and value in COMPLAINT_DECISION and section=="current_reply":
        text=prefix+COMPLAINT_DECISION[value]
        modality="current_reply_statement_not_verified_decision"
    else:return None
    if text!=f["attributed_text"]:return None
    return [(text,modality)]

def _auction(f):
    text=f["attributed_text"];section=f["section"]
    if section=="opening":
        m=re.fullmatch(r"В первом посте (указана начальная ставка|указан шаг ставки): ("+AMOUNT+r") ("+CURRENCY+r")",text)
        if m and _money(m[2]):return [(text,"reported_start_price" if m[1]=="указана начальная ставка" else "reported_bid_step")]
        m=re.fullmatch(r"В первом посте (начало|окончание): ("+DATE+r" [0-9]{2}:[0-9]{2}[+-][0-9]{2}:[0-9]{2}) \(время указано источником\)",text)
        if m:
            stamp=valid_time(m[2].replace(" ","T"))
            if stamp is not None and -720<=stamp.utcoffset().total_seconds()/60<=840:return [(text,"reported_opening_schedule_not_final")]
        if re.fullmatch(r"В первом посте игровой объект: (?:дом|бизнес|киоск|отель) №[1-9][0-9]{0,8}",text):return [(text,"reported_game_object_not_ownership")]
        if re.fullmatch(r"В первом посте указан раунд №[1-9][0-9]{0,2}",text):return [(text,"reported_round_not_verified")]
    else:
        m=re.fullmatch(r"В тексте поста назван победитель ("+ALIAS+r"); указана ставка ("+AMOUNT+r") ("+CURRENCY+r")",text)
        if m and _money(m[2]):
            # One source, two distinct facts. Do not equate reported winner
            # or amount with final ownership, transfer or paid money.
            return [("В тексте поста назван победитель "+m[1],"reported_winner_not_transfer"),
                    ("В том же сообщении указана итоговая ставка "+m[2]+" "+m[3],"reported_result_amount_not_payment")]
    return None

ACTIONS={"добавление","исправление","улучшение","повышение","снижение","изменение"}
SUBJECTS={"SIM-аукцион","Item Market","межсерверные перелёты","античит","боевой пропуск","майнинг","семьи","аукционы","транспорт","предметы","рынок","производительность","премиум","бонусы","задания","снег","скины","наборы","наказания"}
def _official_update(f):
    text=f["attributed_text"]
    if f["section"]=="date":
        m=re.fullmatch(r"В официальной карточке указана дата доступности: ("+DATE+r")",text)
        if m and _date(m[1]) and m[1]==f["source_date"]:return [(text,"reported_effective_date_not_publication")]
        return None
    m=re.fullmatch(r"Официальная карточка упоминает ([а-яё]+); тема: ([^.]+)\.(.*)",text)
    if not m or m[1] not in ACTIONS or not all(x in SUBJECTS for x in m[2].split(", ")):return None
    rows=[("Официальная карточка упоминает "+m[1]+"; тема: "+m[2]+".","reported_patch_statement_not_implementation")]
    tail=m[3]
    pattern=re.compile(r" В том же фрагменте указано (до )?("+AMOUNT+r") (SA\$|VC\$|AZ|%)\.")
    while tail:
        q=pattern.match(tail)
        if not q or len(rows)>=3 or not _money(q[2],10**19):return None
        rows.append((q[0].strip(),"mentioned_upper_bound_not_assigned" if q[1] else "mentioned_numeric_not_assigned"));tail=tail[q.end():]
    return rows

def _official_story(f):
    text=f["attributed_text"];section=f["section"]
    if section in ("announced_start_date","announced_end_date"):
        label="начала" if section=="announced_start_date" else "окончания"
        m=re.fullmatch(r"В официальном посте указана дата "+label+r": ("+DATE+r")",text)
        if m and _date(m[1]):return [(text,"announced_calendar_date_not_execution")]
    elif section=="bonus_rule":
        m=re.fullmatch(r"В официальном посте указан множитель ×([1-9][0-9]{0,2}); условия: (.+)",text)
        if m and int(m[1])<=100:
            # Exact labels (one label includes a comma); no additional text.
            pat=re.compile(r"(возраст аккаунта больше дней|уровень от|упомянутый срок неактивности, дней): (0|[1-9][0-9]{0,4})(?:, |$)")
            pos=0;seen=set()
            while pos<len(m[2]):
                q=pat.match(m[2],pos)
                if not q or q[1] in seen or int(q[2])>10000:break
                seen.add(q[1]);pos=q.end()
            if pos==len(m[2]) and seen and not m[2].endswith(", "):return [(text,"announced_conditions_not_entitlement")]
    elif section=="reward_vehicle_mentioned" and len(text)<=180 and re.fullmatch(r"В официальном посте упомянута награда: [A-Za-z0-9]+(?:[ -][A-Za-z0-9]+){1,4}; получение не подтверждено\.",text):return [(text,"announced_reward_not_received")]
    elif section=="channel_promo_teaser_level" and re.fullmatch(r"В официальном посте обещан промокод за уровень канала: [1-9][0-9]{0,5}; выдача не подтверждена\.",text):return [(text,"announced_promo_not_issued")]
    elif section=="promo_code_issued" and re.fullmatch(r"Официальный пост сообщает о выдаче промокода [A-Za-z0-9_-]{3,32}; актуальность кода не подтверждена\.",text):return [(text,"reported_promo_validity_unknown")]
    return None

def _official_notice(f):
    from editorial_ui.official_notice import LABEL
    text=f["attributed_text"];group=f["section"]
    if group=="notice_speed_report":return [(text,"speed_repeat_report_not_independent_measurement")]
    if group=="notice_fix_test":return [(text,"fix_test_reported_not_independent_result")]
    if group=="notice_reward_observation":
        return [(text,"reward_reported_occurrence_not_confirmed")]
    if group in ("notice_item_description_before","notice_item_description_after"):
        # These rows were reconstructed from exact current typed descriptions
        # in observed_dependency_map before this private summary is built.
        return [(text,"item_description_statement_not_implementation")]
    if group=="notice_announcement":
        if re.fullmatch(rf"В публикации заявлено о добавлении нового автомобиля «({LABEL})»\.",text) or re.fullmatch(rf"В публикации объявлена акция «({LABEL})» на сервере [A-Za-z][A-Za-z -]{{0,39}}\.",text):
            return [(text,"official_notice_statement_unverified")]
        if re.fullmatch(rf"В публикации заявлено об изменении свойства предмета «({LABEL})» на сервере [A-Za-z][A-Za-z -]{{0,39}}\.",text):
            return [(text,"item_property_change_statement_not_implementation")]
        if re.fullmatch(rf"В публикации указан список возможных наград (?:кейса|события) «({LABEL})» на сервере [A-Za-z][A-Za-z -]{{0,39}}\.",text):
            return [(text,"possible_reward_list_reported_not_receipt")]
        if re.fullmatch(rf"В публикации (?:анонсировано исправление|заявлено об исправлении) механики «({LABEL})» на сервере [A-Za-z][A-Za-z -]{{0,39}}\.",text):
            return [(text,"fix_statement_not_implementation")]
        if re.fullmatch(rf"В публикации объявлена сезонная система прогресса «({LABEL})» на сервере [A-Za-z][A-Za-z -]{{0,39}}\.",text):
            return [(text,"season_progress_statement_not_execution")]
        if re.fullmatch(rf"В публикации заявлен рекорд скорости автомобиля «({LABEL})» на сервере [A-Za-z][A-Za-z -]{{0,39}}\.",text):
            return [(text,"speed_record_claim_not_verified")]
        if re.fullmatch(rf"В публикации указан игровой рейтинг «({LABEL})» на сервере [A-Za-z][A-Za-z -]{{0,39}}\.",text):
            return [(text,"ranking_table_statement_not_verified")]
        return None
    from .official_notice import FIELD_NAMES
    field=group.removeprefix("notice_")
    if field not in FIELD_NAMES:return None
    prefix="В публикации указано: "+FIELD_NAMES[field]+" — "
    if not text.startswith(prefix) or not text.endswith("."):return None
    value=text[len(prefix):-1]
    enums={"specification":{"базовая","спортивная","премиальная"},
           "availability":{"доступен (заявлено)","анонсирован","скоро"},
           "acquisition":{"автосалон","аукцион","игровой магазин","награда за событие"},
           "responsible_authority":{"администрация сервера (заявлено)"}}
    from editorial_ui import notice_item_change as item
    from editorial_ui import notice_rewards as reward
    from editorial_ui import notice_patch_fix as fix
    from editorial_ui import notice_season as season
    from editorial_ui import notice_speed as speed
    from editorial_ui import notice_ranking as rank
    if field in rank.FIELDS:
        if not rank.valid_field_text(field,value):return None
        if field=="rank_table":
            rows=rank.parse_field(rank.NAMES[field]+": "+value)[1]
            return [("В публикации приведено строк игровой таблицы: "+str(len(rows))+".","ranking_table_statement_not_placement")]
        return [(text,"ranking_conditions_stated_unverified")]
    if field in speed.FIELDS:return [(text,"speed_protocol_statement_not_measurement")] if speed.valid_field_text(field,value) else None
    if field in season.FIELDS:return [(text,"season_condition_stated_unverified")] if season.valid_field_text(field,value) else None
    if field in fix.FIELDS:return [(text,"fix_condition_stated_unverified")] if fix.valid_field_text(field,value) else None
    if field in reward.FIELDS:
        return [(text,"possible_rewards_stated_not_odds" if field=="reward_list" else "reward_scope_statement_unverified")] if reward.valid_field_text(field,value) else None
    if field in item.FIELDS:
        return [(text,"item_property_comparison_stated_not_observed" if field=="property_change" else "item_condition_statement_unverified")] if item.valid_field_text(field,value) else None
    if field in enums:ok=value in enums[field]
    elif field=="scope":ok=bool(re.fullmatch(r"[A-Za-z][A-Za-z -]{0,39}",value))
    elif field=="application_form":ok=bool(re.fullmatch(r"https://forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/",value))
    elif field=="eligibility":ok=value=="всем игрокам" or bool(re.fullmatch(r"от [1-9][0-9]{0,3} уровня",value))
    elif field=="deadline":
        try:ok=bool(re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:00\+00:00",value) and datetime.fromisoformat(value))
        except ValueError:ok=False
    else:ok=False
    return [(text,"official_notice_field_unverified")] if ok else None

def build_observed_draft(card,dependencies):
    """Call only for current read-only DB projection. No input from a user/model."""
    if not isinstance(card,dict) or not isinstance(dependencies,dict):raise ValueError("invalid_observed_input")
    complaint=card.get("schema")=="complaint_research_dto.v1"
    if complaint:
        expected=dependency_map(card);kind="complaint";key=card["event_id"]
        facts=card["facts"]
        sources={s["source_token"]:s for s in card["sources"]}
        if not isinstance(facts,list) or len(facts)>100 or not all(_valid_fact(f,kind,key) and sources[f["source_token"]]["role"]==f["section"] and sources[f["source_token"]]["source_date"]==f["source_date"] and sources[f["source_token"]]["representation"]=="both" for f in facts):
            raise ValueError("unbound_complaint_statement")
        conflict=card["state"]=="conflict_review" or bool(card["review_checks"])
    else:
        expected=observed_dependency_map(card);kind=card["kind"];key=card["key"];facts=card["facts"]
        conflict=card["state"]=="conflict_review" or bool(card["conflicts"])
    if expected!=dependencies or card.get("state") not in ("research_only","conflict_review"):
        raise ValueError("stale_draft_projection")
    builder={"complaint":_complaint,"auction":_auction,"official_update":_official_update,"official_story":_official_story,"official_notice":_official_notice}[kind]
    missing=set(card.get("missing",[]));sentences=[];unsupported=0;omitted=0
    coverage_block=kind=="official_notice" and card["notice_correction_review"]["scan_limited"]
    if conflict:missing.add("resolve_current_source_conflict")
    if coverage_block:missing.add("notice_correction_scan_limited")
    if not conflict and not coverage_block:
        # Keep at least one fact from every present section before extras.
        # All available typed facts fit the normal bounded card; unusual
        # oversized inputs preserve group balance and an explicit omission.
        group_rows={g:[] for g in GROUPS[kind]}
        for f in facts:
            # Patch shortlist is a parallel research worklist. Preserve old
            # outline/draft and global N/C/H scoring exactly.
            if f["section"] in ("patch_selection","patch_fix_statement","patch_fix_version","notice_reward_observation_pointer","notice_fix_test_pointer","notice_speed_report_pointer"):continue
            parsed=builder(f)
            if not parsed:unsupported+=1;continue
            chunk=[]
            for text,modality in parsed:
                chunk.append(dict(text=text,refs=[f["ref"]],source_tokens=[f["source_token"]],source_url=f["source_url"],source_date=f["source_date"],date_kind=f["date_kind"],modality=modality,group=f["section"]))
            group_rows[f["section"]].append(chunk)
        chosen={g:[] for g in GROUPS[kind]};used=0
        for g in chosen:
            if group_rows[g]:
                chunk=group_rows[g].pop(0);chosen[g].extend(chunk);used+=len(chunk)
        for g in chosen:
            for chunk in group_rows[g]:
                if used+len(chunk)<=MAX_SENTENCES:chosen[g].extend(chunk);used+=len(chunk)
                else:omitted+=1
        sentences=[s for g in GROUPS[kind] for s in chosen[g]]
        if unsupported:missing.add("unsupported_current_statement")
        if omitted:missing.add("draft_sentence_limit")
        if not sentences:missing.add("direct_statement_missing")
        if kind=="auction":missing.add("ownership_not_inferred")
        elif kind.startswith("official"):missing.add("event_execution_not_verified")
    out=dict(schema="observed_editorial_draft.v1",version=VERSION,kind=kind,key=key,revision=card["revision"],
             projection_token=expected["projection_token"],source_tokens=expected["source_tokens"],state="blocked" if conflict or coverage_block else "research_summary" if sentences else "watch",
             sentences=sentences,missing=sorted(missing),unsupported_facts=unsupported,omitted_facts=omitted,
             publication_ready=False,model_used=False,independent_confirmation=False)
    out["digest"]=digest(out)
    return out

def still_valid(previous,card,dependencies):
    try:return previous==build_observed_draft(card,dependencies)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):return False
