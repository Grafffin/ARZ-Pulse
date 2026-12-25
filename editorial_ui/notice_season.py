"""F12 explicit seasonal progression statements and bounded what-if arithmetic.

Only fixed-offset, daily-reset, constant-level-cost announcements are eligible
for the calculation. The results are conditional arithmetic, not game telemetry.
"""
import datetime as dt
import re

FIELDS=("season_start","season_end","season_award","season_daily_cap","season_level_cost","season_reset")
NAMES={"season_start":"Начало сезона","season_end":"Конец сезона","season_award":"Очки за задание",
       "season_daily_cap":"Лимит очков в сутки","season_level_cost":"Очки на каждый уровень","season_reset":"Ежедневный сброс"}
TIME=r"([01][0-9]|2[0-3]):([0-5][0-9]) UTC([+-])([0-9]{2}):([0-5][0-9])"
DATE=r"(20[0-9]{2}-[0-9]{2}-[0-9]{2}) "+TIME

def offset_minutes(sign,hours,minutes):
    h,m=int(hours),int(minutes)
    if h>14 or h==14 and m or sign=="-" and (h>12 or h==12 and m):return None
    if sign=="-" and h==m==0:return None
    return (h*60+m)*(-1 if sign=="-" else 1)

def parse_field(line):
    if not isinstance(line,str) or len(line)>180 or ": " not in line:return None
    title,text=line.split(": ",1)
    k=next((k for k,v in NAMES.items() if v==title),None)
    if k is None:return None
    if k in ("season_award","season_daily_cap","season_level_cost"):
        if not re.fullmatch(r"[1-9][0-9]{0,5}",text):return None
        return k,int(text)
    if k=="season_reset":
        m=re.fullmatch(TIME,text)
        if not m:return None
        offset=offset_minutes(*m.groups()[2:])
        if offset is None:return None
        return k,dict(minute=int(m[1])*60+int(m[2]),offset=offset)
    m=re.fullmatch(DATE,text)
    if not m:return None
    offset=offset_minutes(*m.groups()[3:])
    if offset is None:return None
    try:t=dt.datetime.fromisoformat(m[1]+"T"+m[2]+":"+m[3]).replace(tzinfo=dt.timezone(dt.timedelta(minutes=offset)))
    except ValueError:return None
    if not 946684800<=t.timestamp()<4102444800:return None
    return k,dict(utc=int(t.timestamp()),offset=offset)

def _offset_text(offset):
    if type(offset) is not int or not -720<=offset<=840:raise ValueError("invalid_season_offset")
    return " UTC"+("+" if offset>=0 else "-")+f"{abs(offset)//60:02}:{abs(offset)%60:02}"

def field_value(k,v):
    if k in ("season_award","season_daily_cap","season_level_cost"):
        if type(v) is not int or not 1<=v<=999999:raise ValueError("invalid_season_points")
        return str(v)
    if k=="season_reset":
        if not isinstance(v,dict) or set(v)!={"minute","offset"} or type(v["minute"]) is not int or not 0<=v["minute"]<1440:raise ValueError("invalid_season_reset")
        return f'{v["minute"]//60:02}:{v["minute"]%60:02}'+_offset_text(v["offset"])
    if k in ("season_start","season_end"):
        if not isinstance(v,dict) or set(v)!={"utc","offset"} or type(v["utc"]) is not int or not 946684800<=v["utc"]<4102444800 or v["utc"]%60:raise ValueError("invalid_season_date")
        suffix=_offset_text(v["offset"])
        date=dt.datetime.fromtimestamp(v["utc"],dt.timezone(dt.timedelta(minutes=v["offset"])))
        return date.strftime("%Y-%m-%d %H:%M")+suffix
    raise ValueError("invalid_season_field")

def valid_values(v):
    if not isinstance(v,dict) or set(v)-set(FIELDS):return False
    try:
        if any(parse_field(NAMES[k]+": "+field_value(k,x))!=(k,x) for k,x in v.items()):return False
        if {"season_start","season_end"}<=set(v) and not 0<v["season_end"]["utc"]-v["season_start"]["utc"]<=366*86400:return False
    except (ValueError,TypeError,OverflowError):return False
    return True

def valid_field_text(k,v):
    f=parse_field(NAMES[k]+": "+v) if isinstance(v,str) and k in NAMES else None
    return bool(f and f[0]==k and field_value(*f)==v)

def parse_notice(body,servers):
    from .official_notice import LABEL,BAD_LABEL
    if not isinstance(body,str) or not 1<=len(body)<=16000:return None
    lines=body.strip(" \t\r\n").splitlines()
    if not 2<=len(lines)<=7 or any(not 1<=len(x)<=180 for x in lines):return None
    m=re.fullmatch(rf"На сервере ([A-Za-z][A-Za-z -]{{0,39}}) объявлена сезонная система прогресса «({LABEL})»\.?",lines[0])
    if not m or m[1] not in servers or BAD_LABEL.search(m[2]) or not any(x.isalpha() for x in m[2]):return None
    fields={}
    for i,line in enumerate(lines[1:],2):
        f=parse_field(line)
        if not f or f[0] in fields:return None
        fields[f[0]]=dict(value=f[1],line=i,modality="source_statement",verified=False)
    if not valid_values({k:f["value"] for k,f in fields.items()}):return None
    return dict(rule_id="F12",label=m[2],server=m[1],statement_kind="explicit_season_announcement",statement_line=1,
                reported_fields=fields,missing=[k for k in FIELDS if k not in fields],needs_verification=list(FIELDS),
                verified=False,authorship_verified=False,independent_confirmation=False,publication_ready=False)

def scenario(values,now):
    """Half-open [max(now,start), end); reset exactly at end adds no window."""
    if type(now) is not int or not 946684800<=now<4102444800 or not valid_values(values):
        raise ValueError("invalid_season_conditions")
    missing=[k for k in FIELDS if k not in values]
    if missing:return dict(state="insufficient_stated_conditions",missing=missing)
    start,end=values["season_start"]["utc"],values["season_end"]["utc"]
    if now>=end:return dict(state="stated_period_ended",missing=[])
    t=max(now,start);r=values["season_reset"]
    # Fixed-offset wall clock to UTC anchor (repeats once per 86400 s).
    anchor=(r["minute"]-r["offset"])*60
    windows=(end-1-anchor)//86400-(t-anchor)//86400+1
    cap,award,cost=(values[k] for k in ("season_daily_cap","season_award","season_level_cost"))
    whole=cap//award
    # From zero additional points. Current window may have no remaining cap.
    # No claim about task availability or partial-award behavior.
    return dict(state="conditional_range",missing=[],as_of=now,eligible_reset_windows=windows,
        daily_tasks_assuming_full_awards=whole,daily_points_assuming_full_awards=whole*award,
        additional_points_lower=0,additional_points_upper_if_cap_available=windows*cap,
        full_awards_points_upper=windows*whole*award,full_awards_points_if_first_window_used=(windows-1)*whole*award,
        additional_levels_lower=0,additional_levels_theoretical_upper=windows*cap//cost,
        full_awards_levels_upper=windows*whole*award//cost,
        full_awards_levels_if_first_window_used=(windows-1)*whole*award//cost,
        actual_progress=None,actual_achievable_verified=False,publication_ready=False)

def card_values(card):
    from cases.brief.official_notice import FIELD_NAMES
    out={}
    for f in card.get("facts",[]):
        k=f["section"].removeprefix("notice_")
        if k not in FIELDS:continue
        prefix="В публикации указано: "+FIELD_NAMES[k]+" — "
        text=f["attributed_text"]
        if not text.startswith(prefix) or not text.endswith(".") or k in out:raise ValueError("invalid_season_fact")
        val=text[len(prefix):-1]
        if not valid_field_text(k,val):raise ValueError("invalid_season_fact_value")
        out[k]=parse_field(NAMES[k]+": "+val)[1]
    if not out or not valid_values(out):raise ValueError("invalid_season_facts")
    return out
