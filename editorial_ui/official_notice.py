"""Conservative G01/I01/G03 preview over retained public project-channel posts.

This is a research pointer, not a proof of availability, administration,
authorship, or independent verification. No source requests or writes.
"""
import collections
import datetime as dt
import hashlib
import re
import sqlite3
from .official_notice_context import FormContext, build_tasks
from . import notice_item_change as item

HANDLE = "arizona_rpcom"
NOTICE_KEY=re.compile(r"notice:([a-f0-9]{32}):([1-9][0-9]{0,9})")
def notice_key(peer,mid):
    if type(peer) is not int or peer>=-1000000000000 or type(mid) is not int or not 1<=mid<=2**31-1:
        raise ValueError("invalid_notice_native_identity")
    scope=hashlib.sha256(("official_notice_peer.v1:"+str(peer)).encode()).hexdigest()[:32]
    return "notice:"+scope+":"+str(mid)

MAX_SCAN = 200
WINDOW = 86400
# Restrict to a complete single explicit sentence; no extracting a quote
# embedded in rumors, forwarding captions, negations or conditional language.
LABEL = r"[A-Za-zА-Яа-яЁё0-9][A-Za-zА-Яа-яЁё0-9 .-]{0,62}[A-Za-zА-Яа-яЁё0-9]|[A-Za-zА-Яа-яЁё0-9]"
VEHICLE = re.compile(rf"(?:В игру добавлен|Добавлен) новый автомобиль «({LABEL})»\.?")
PROMOTION = re.compile(rf"На сервере ([A-Za-z][A-Za-z -]{{0,39}}) объявлена акция «({LABEL})»\.?")
ITEM_CHANGE=re.compile(rf"На сервере ([A-Za-z][A-Za-z -]{{0,39}}) (?:изменено свойство предмета «({LABEL})»|предмет «({LABEL})» получил новое свойство)\.?")
# Reject tokens characteristic of numeric account IDs or communications,
# and uncertainty/negation inside a would-be label.
BAD_LABEL = re.compile(r"(?i)(?:\b(?:слух|возможно|наверное|не|нет|если|цитата)\b|\d{7,}|\.\.|\s{2,})")


# Only these closed field families can extend the direct lead. Unknown,
# duplicate, contradictory or quoted clauses abstain on the entire block.
ACQUIRE = {"автосалон": "dealership", "аукцион": "auction", "игровой магазин": "game_shop",
           "награда за событие": "event_reward"}
CONFIG = {"базовая": "base", "спортивная": "sport", "премиальная": "premium"}
FORM = re.compile(r"https://forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/")
DEADLINE = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2}) ([0-9]{2}:[0-9]{2}) UTC([+-])([0-9]{2}):([0-9]{2})")
LEVEL = re.compile(r"игрокам от ([1-9][0-9]{0,3}) уровня")


def _field(rule, line, servers):
    if rule=="G03":return item.parse_field(line)
    if ": " not in line:
        return None
    key, value = line.split(": ",1)
    if rule == "G01":
        if key == "Комплектация" and value in CONFIG:
            return "specification", CONFIG[value]
        if key == "Способ получения" and value in ACQUIRE:
            return "acquisition", ACQUIRE[value]
        if key == "Доступность" and value in ("доступен", "анонсирован", "скоро"):
            return "availability", {"доступен":"available_stated","анонсирован":"announced","скоро":"upcoming_stated"}[value]
        if key == "Сервер" and value in servers:
            return "scope", value
    if rule == "I01":
        if key == "Ответственные" and value == "администрация сервера":
            return "responsible_authority", "server_staff_stated"
        if key == "Участие" and value == "всем игрокам":
            return "eligibility", {"kind":"all_players_stated"}
        if key == "Участие" and (m := LEVEL.fullmatch(value)):
            return "eligibility", {"kind":"minimum_level_stated", "level":int(m[1])}
        if key == "Форма заявки" and FORM.fullmatch(value):
            return "application_form", value
        if key == "Дедлайн" and (m := DEADLINE.fullmatch(value)):
            hours,minutes=int(m[4]),int(m[5])
            if hours>14 or minutes>59 or hours==14 and minutes:return None
            try:
                offset=dt.timedelta(minutes=(hours*60+minutes)*(1 if m[3]=="+" else -1))
                stamp=int(dt.datetime.fromisoformat(m[1]+"T"+m[2]).replace(tzinfo=dt.timezone(offset)).timestamp())
            except ValueError:return None
            if 946684800 <= stamp < 4102444800:
                return "deadline", {"utc":stamp,"offset_minutes":int(offset.total_seconds()/60)}
    return None


def parse_notice(body, servers):
    if not isinstance(body, str) or not 1 <= len(body) <= 16000:
        return None
    if "опубликован рейтинг" in body:
        from .notice_ranking import parse_notice as parse_ranking
        if (rank:=parse_ranking(body,servers)) is not None:return rank
    if "рекорд скорости автомобиля" in body:
        from .notice_speed import parse_notice as parse_speed
        if (speed:=parse_speed(body,servers)) is not None:return speed
    if "сезонная система прогресса" in body:
        from .notice_season import parse_notice as parse_season
        if (season:=parse_season(body,servers)) is not None:return season
    if "исправление механики" in body or "исправлении механики" in body:
        from .notice_patch_fix import parse_notice as parse_fix
        if (fix:=parse_fix(body,servers)) is not None:return fix
    if "возможных наград" in body or "возможные награды" in body:
        from .notice_rewards import parse_notice as parse_rewards
        if (reward:=parse_rewards(body,servers)) is not None:return reward
    lines = body.strip(" \t\r\n").splitlines()
    if not 1 <= len(lines) <= 7 or any(not line or len(line)>180 for line in lines):
        return None
    vehicle = VEHICLE.fullmatch(lines[0])
    promotion = PROMOTION.fullmatch(lines[0])
    item_change=ITEM_CHANGE.fullmatch(lines[0])
    if vehicle:
        label = vehicle[1]
        rule, server = "G01", None
        missing = ["specification", "availability", "acquisition", "scope"]
    elif promotion:
        label = promotion[2]
        if promotion[1] not in servers:
            return None
        rule, server = "I01", promotion[1]
        missing = ["responsible_authority", "deadline", "eligibility", "application_form"]
    elif item_change:
        if item_change[1] not in servers:return None
        label=item_change[2] or item_change[3]
        rule,server="G03",item_change[1]
        missing=list(item.NEEDED_FIELDS)
    else:
        return None
    if rule!="G03" and len(lines)>5:return None
    if BAD_LABEL.search(label) or not any(ch.isalpha() for ch in label):
        return None
    fields={}
    for lineno,line in enumerate(lines[1:],2):
        parsed=_field(rule,line,servers)
        if not parsed or parsed[0] in fields:
            return None
        fields[parsed[0]]={"value":parsed[1],"line":lineno,"modality":"source_statement","verified":False}
    if rule=="G03":
        if "property_change" not in fields:return None
        if item_change[3] and fields["property_change"]["value"]["before"]!=0:return None
    if "scope" in fields:server=fields["scope"]["value"]
    return dict(rule_id=rule, label=label, server=server,
                statement_kind="explicit_announcement_wording", statement_line=1,
                reported_fields=fields, missing=[k for k in missing if k not in fields],
                # Even a complete set of statements is not independent proof.
                needs_verification=missing, verified=False, authorship_verified=False,
                independent_confirmation=False, publication_ready=False)


VEHICLE_WATCH=re.compile(r"(?i)\b(?:нов[а-яё]*\s+(?:автомобил[а-яё]*|машин[а-яё]*)|добав[а-яё]*\s+(?:автомобил[а-яё]*|машин[а-яё]*))")
ITEM_WATCH=re.compile(r"(?i)\b(?:предмет[а-яё]*|аксессуар[а-яё]*)\b[^\n]{0,120}\b(?:свойств[а-яё]*|бонус[а-яё]*|эффект[а-яё]*)\b|\b(?:свойств[а-яё]*|бонус[а-яё]*|эффект[а-яё]*)\b[^\n]{0,120}\b(?:предмет[а-яё]*|аксессуар[а-яё]*)\b")
RANK_WATCH=re.compile(r"(?i)\b(?:рейтинг[а-яё]*|таблиц[а-яё]* лидеров)\b")
SPEED_WATCH=re.compile(r"(?i)\bрекорд[а-яё]*\b[^\n]{0,80}\bскорост[а-яё]*\b")
SEASON_WATCH=re.compile(r"(?i)\bсезон[а-яё]*\b[^\n]{0,80}\b(?:прогресс[а-яё]*|очк[а-яё]*|уров[а-яё]*)\b")
FIX_WATCH=re.compile(r"(?i)\b(?:исправлен[а-яё]*|исправлени[а-яё]*)\b[^\n]{0,80}\bмеханик[а-яё]*\b")
REWARD_WATCH=re.compile(r"(?i)\b(?:кейс[а-яё]*|событи[а-яё]*)\b[^\n]{0,120}\b(?:наград[а-яё]*|выпад[а-яё]*)\b|\b(?:наград[а-яё]*|выпад[а-яё]*)\b[^\n]{0,120}\b(?:кейс[а-яё]*|событи[а-яё]*)\b")
PROMOTION_WATCH=re.compile(r"(?i)\b(?:акци[яиюей]|акции)\b")
def unresolved_topics(body, server_pattern):
    """Broad watch only: no inferred event, label, scope or factual claim."""
    if not isinstance(body,str) or not 1<=len(body)<=16000:return []
    tags=[]
    if VEHICLE_WATCH.search(body):tags.append("vehicle_wording")
    if ITEM_WATCH.search(body):tags.append("item_property_wording")
    if REWARD_WATCH.search(body):tags.append("reward_list_wording")
    if FIX_WATCH.search(body):tags.append("fix_wording")
    if SEASON_WATCH.search(body):tags.append("season_progress_wording")
    if SPEED_WATCH.search(body):tags.append("speed_record_wording")
    if RANK_WATCH.search(body):tags.append("ranking_wording")
    if PROMOTION_WATCH.search(body) and server_pattern is not None and server_pattern.search(body):tags.append("server_promotion_wording")
    return tags


def current_source(app,c,now):
    # Require observed proof, no legacy primary fallback. Both existing source
    # gates must agree. Also verify the proof against this snapshot's clock.
    peer = app._model_official_peer(c)
    if type(peer) is not int or app.editorial_tg_public_peer(c, HANDLE) != peer:
        return None,None,"official_source_unavailable"
    proof = c.execute("SELECT peer,proof,observed FROM official_tg_identity WHERE handle=?", (HANDLE,)).fetchone()
    if not proof or proof[0] != peer or proof[1] not in ("primary", "active_alias") or type(proof[2]) is not int or not 0 <= now-proof[2] <= 900:
        return None,None,"official_source_unavailable"
    # On a current catalog alias collision, fail closed. No alternate handle
    # is inferred. Limit before filtering: query uses the existing (chat,id)
    # primary key, cannot sort the entire retained message table.
    from .radar_intake import public_peer_selection
    peers, capped, _ = public_peer_selection(app, c)
    if capped or peers.get(peer) != HANDLE:
        return None,None,"official_source_selection_ambiguous_or_capped"
    return peer,proof[1],None

def read_official_notices(app, c, now, *, limit=MAX_SCAN, include_internal_candidates=False):
    if not c.in_transaction or c.execute("PRAGMA query_only").fetchone()[0] != 1:
        raise ValueError("read_only_snapshot")
    if type(now) is not int or not WINDOW < now <= 4102444800 or type(limit) is not int or not 1 <= limit <= MAX_SCAN or type(include_internal_candidates) is not bool:
        raise ValueError("bounded_official_notice")
    result = dict(schema="official_notice_preview.v1", as_of=now, window_seconds=WINDOW,
                  available=False, reason="official_source_unavailable",
                  rows=[], unresolved=[], unresolved_count=None, reward_reports=[], reward_report_count=None, reward_report_case_count=None, reward_report_lookup_limited=False, correction_reviews=[],correction_count=None,correction_case_count=None,correction_lookup_limited=False, examined=0, matched=None, scan_limited=False,
                  sample_complete=False, diagnostics={}, publication_ready=False,
                  production_enabled=False, main_stream_writes=0)
    peer,proof_kind,reason=current_source(app,c,now)
    if reason:
        result["reason"]=reason
        return result
    servers = {row["server"] for row in app.EXT_FORUM_CONFIG.values()
               if isinstance(row, dict) and isinstance(row.get("server"), str)}
    server_pattern=re.compile(r"(?<![\w-])(?:"+ "|".join(re.escape(x) for x in sorted(servers,key=lambda x:(-len(x),x))) +r")(?![\w-])",re.I) if servers else None
    rows = c.execute("""WITH recent AS MATERIALIZED (
        SELECT chat,id,ts,substr(coalesce(text,''),1,16001) AS body
        FROM messages WHERE chat=? ORDER BY id DESC LIMIT ?
    ) SELECT m.id,m.ts,m.body,l.revision,l.deleted,l.edit_ts
      FROM recent m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
      ORDER BY m.id DESC""", (peer, limit+1)).fetchall()
    result.update(available=True, reason=None, scan_limited=len(rows)>limit)
    counts = collections.Counter()
    matched_rules=collections.Counter()
    missing_fields=collections.Counter()
    eligible_texts=0
    correction_lookups=0
    from .official_notice_corrections import HEADER,inspect_correction
    for mid, ts, body, rev, deleted, edit in rows[:limit]:
        result["examined"] += 1
        if type(mid) is not int or not 1 <= mid <= 2**31-1 or type(ts) is not int or not now-WINDOW < ts <= now:
            counts["outside_window_or_invalid"] += 1
            continue
        if deleted == 1:
            counts["withdrawn"] += 1
            continue
        if (type(rev) is not int or not 1 <= rev <= 2**31-1 or type(deleted) is not int or deleted != 0
                or type(edit) is not int or not 0 <= edit <= now or (edit and edit < ts) or (rev > 1 and not edit)):
            counts["revision_unavailable"] += 1
            continue
        url = f"https://t.me/{HANDLE}/{mid}"
        if app.editorial_tg_url(url) != (HANDLE,mid):
            counts["invalid_pointer"] += 1
            continue
        if not isinstance(body,str) or not 1<=len(body)<=16000 or not body.strip():
            counts["unsupported_or_truncated_text"]+=1
            continue
        eligible_texts+=1
        # The internal admission path already uses exact source links and
        # does not need the correction detail scan until basis integration.
        if not include_internal_candidates and HEADER.fullmatch(body.strip(" \t\r\n").splitlines()[0]):
            if correction_lookups>=12:
                result["correction_lookup_limited"]=True
                counts["correction_lookup_limit"]+=1
            else:
                correction_lookups+=1
                item,why=inspect_correction(app,c,now,peer,mid,ts,rev,body,servers,edit=edit)
                counts[why]+=1
                if item:result["correction_reviews"].append(item)
            # Do not mistake the correction post for a new direct event.
            continue
        from .notice_reward_observations import header_target as reward_header
        if reward_header(body) is not None:
            counts["linked_reward_report_wording"]+=1
            continue
        match = parse_notice(body, servers)
        if not match and "описание предмета" in body:
            from .notice_item_descriptions import parse_description
            if parse_description(body,servers):
                counts["item_description_observation"]+=1
                continue
        if not match:
            counts["unsupported_or_no_explicit_statement"] += 1
            topics=unresolved_topics(body,server_pattern)
            if topics:
                result["unresolved"].append(dict(url=url,source_date=ts,revision=rev,
                    topics=topics,reason="ambiguous_or_unsupported_wording",verified=False,
                    publication_ready=False))
            continue
        matched_rules[match["rule_id"]]+=1
        missing_fields.update(match["rule_id"]+":"+field for field in match["missing"])
        result["rows"].append(dict(match, case_key=notice_key(peer,mid), url=url, source_date=ts, revision=rev,
                                  edit_date=edit or None, source_proof=proof_kind))
    from .notice_item_differences import find_differences,fresh_representatives
    diffs=find_differences(app,peer,now,rows[:limit],limited=len(rows)>limit)
    for key,review in fresh_representatives(diffs,now):
        old,new=review["observations"]
        matched_rules["F06"]+=1
        counts["same_version_description_difference"]+=1
        result["rows"].append(dict(rule_id="F06",label=new["label"],server=new["server"],statement_kind="same_version_description_difference",
            statement_line=None,reported_fields={},missing=[],needs_verification=[],verified=False,authorship_verified=False,
            independent_confirmation=False,publication_ready=False,case_key=key,url=new["url"],source_date=new["source_date"],
            revision=new["revision"],edit_date=new["edit_date"],source_proof=proof_kind,item_difference_review=review))
    if not include_internal_candidates:
        from .notice_reward_observations import collect_reports,fresh_reports
        reward_by=collect_reports(app,c,now,peer,rows[:limit],limited=len(rows)>limit)
        reward_rows=fresh_reports(reward_by,now)
        # Exact source pointers only; all counts refer to reports, not a
        # denominator, observed receipts, or independent confirmations.
        result["reward_reports"]=reward_rows
        result["reward_report_count"]=len(reward_rows)
        result["reward_report_case_count"]=len({r["case_key"] for r in reward_rows})
        result["reward_report_lookup_limited"]=any(x.get("lookup_limited") for x in reward_by.values())
    result["rows"].sort(key=lambda row:(-row["source_date"],row["url"]))
    result["matched"] = len(result["rows"])
    result["eligible_current_texts"]=eligible_texts
    result["matched_rules"]=dict(sorted(matched_rules.items()))
    result["missing_field_counts"]=dict(sorted(missing_fields.items()))
    result["correction_count"]=len(result["correction_reviews"]) if not include_internal_candidates else None
    result["correction_case_count"]=len({x["case_key"] for x in result["correction_reviews"]}) if not include_internal_candidates else None
    result["correction_reviews"].sort(key=lambda row:(-row["current_source_date"],row["current_url"]))
    result["diagnostics"] = dict(sorted(counts.items()))
    result["unresolved"].sort(key=lambda row:(-row["source_date"],row["url"]))
    result["unresolved_count"]=len(result["unresolved"])
    if include_internal_candidates:
        # Only native pointers, not the public display subset and not raw
        # bodies. The admission worker independently re-reads exact revision.
        result["internal_candidate_pointers"]=[dict(case_key=x["case_key"],url=x["url"],revision=x["revision"]) for x in result["rows"]]
    result["display_limited"] = len(result["rows"]) > 20 or len(result["unresolved"]) > 20
    if include_internal_candidates:
        # Discovery/shelf need only exact keys and counts. Defer expensive
        # form and case projection to the few actually selected IDs.
        result.update(rows=[],unresolved=[],context_limited=False,internal_only=True)
        return result
    result["unresolved"]=result["unresolved"][:20]
    result["rows"] = result["rows"][:20]
    # Only the displayed bounded set, not every candidate, gets exact local
    # context. No remote lookups. A retained complaint/auction thread is not
    # thereby a correct application form.
    context=FormContext(app,c,now)
    for row in result["rows"]:
        field=row["reported_fields"].get("application_form")
        if field:
            try:
                row["form_context"]=context.lookup(field["value"],row["server"])
            except (sqlite3.Error,ValueError,TypeError):
                row["form_context"]={"url":field["value"],"local_state":"local_read_unavailable",
                                     "source_revision":None,"same_configured_server":None,"form_verified":False}
        row["research_tasks"]=build_tasks(row)
    result["context_limited"]=context.limited
    return result


def aggregate_notice_preview(data):
    """No titles, pointers, peer IDs or rows in analytics; unknown != zero."""
    if not data or data.get("schema")!="official_notice_preview.v1" or not data.get("available"):
        return dict(available=False,reason=data.get("reason") if data else "local_read_unavailable",
                    eligible_current_texts=None,matched=None,unresolved=None,correction_review_count=None,correction_case_count=None,correction_lookup_limited=None,reward_report_count=None,reward_report_case_count=None,reward_report_lookup_limited=None,
                    matched_ratio=None,confirmed_events=None,coverage_complete=False)
    n=data["eligible_current_texts"]
    return dict(available=True,reason=None,window_seconds=data["window_seconds"],
                eligible_current_texts=n,examined=data["examined"],matched=data["matched"],
                unresolved=data["unresolved_count"],correction_review_count=data["correction_count"],correction_case_count=data["correction_case_count"],correction_lookup_limited=data["correction_lookup_limited"],reward_report_count=data.get("reward_report_count"),reward_report_case_count=data.get("reward_report_case_count"),reward_report_lookup_limited=data.get("reward_report_lookup_limited"),matched_ratio=data["matched"]/n if n else None,
                matched_rules=data["matched_rules"],missing_field_counts=data["missing_field_counts"],
                bounded_scan=data["scan_limited"],confirmed_events=None,coverage_complete=False)
