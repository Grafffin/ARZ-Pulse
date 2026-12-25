"""G05 source-attributed in-game leaderboard, no real identity or profile joins."""
import re
from .notice_season import parse_field as season_field,field_value as season_value
FIELDS=("rank_period","rank_stage","rank_metric","rank_coverage","rank_table")
NAMES={"rank_period":"Период рейтинга","rank_stage":"Состояние рейтинга","rank_metric":"Метрика рейтинга","rank_coverage":"Охват таблицы","rank_table":"Таблица"}
METRICS=("очки","победы","уровень")
STAGES=("промежуточный","итоговый")
NICK=r"[A-Za-z][A-Za-z0-9]{1,17}_[A-Za-z][A-Za-z0-9]{1,17}"
ROW=re.compile(rf"([1-9][0-9]?)\. ({NICK}) \[игровой ID ([1-9][0-9]{{0,8}})\] — (0|[1-9][0-9]{{0,8}})")

def table_valid(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=10:return False
    ids=set();names=set();prev=None
    for i,r in enumerate(rows,1):
        if not isinstance(r,dict) or set(r)!={"position","game_name","game_id","value"} or type(r["position"]) is not int or r["position"]!=i or not isinstance(r["game_name"],str) or not re.fullmatch(NICK,r["game_name"]) or type(r["game_id"]) is not int or not 1<=r["game_id"]<=999999999 or type(r["value"]) is not int or not 0<=r["value"]<=999999999:return False
        if r["game_id"] in ids or r["game_name"].casefold() in names or prev is not None and r["value"]>=prev:return False
        ids.add(r["game_id"]);names.add(r["game_name"].casefold());prev=r["value"]
    return True

def parse_field(line):
    if not isinstance(line,str) or len(line)>1100 or ": " not in line:return None
    title,text=line.split(": ",1)
    k=next((k for k,v in NAMES.items() if v==title),None)
    if k=="rank_period":
        pieces=text.split(" → ")
        if len(pieces)!=2:return None
        a=season_field("Начало сезона: "+pieces[0]);b=season_field("Конец сезона: "+pieces[1])
        if a and b and 0<b[1]["utc"]-a[1]["utc"]<=366*86400:return k,dict(start=a[1],end=b[1])
    if k=="rank_stage" and text in STAGES:return k,text
    if k=="rank_metric" and text in METRICS:return k,text
    if k=="rank_coverage":
        m=re.fullmatch(r"([1-9]|10) из ([1-9][0-9]{0,5})",text)
        if m and int(m[1])<=int(m[2]):return k,dict(shown=int(m[1]),total_reported=int(m[2]))
    if k=="rank_table":
        parts=text.split("; ")
        if not 1<=len(parts)<=10:return None
        rows=[]
        for x in parts:
            m=ROW.fullmatch(x)
            if not m:return None
            rows.append(dict(position=int(m[1]),game_name=m[2],game_id=int(m[3]),value=int(m[4])))
        if table_valid(rows):return k,rows
    return None

def field_value(k,v):
    if k=="rank_period" and isinstance(v,dict) and set(v)=={"start","end"}:
        return season_value("season_start",v["start"])+" → "+season_value("season_end",v["end"])
    if k=="rank_stage" and v in STAGES:return v
    if k=="rank_metric" and v in METRICS:return v
    if k=="rank_coverage" and isinstance(v,dict) and set(v)=={"shown","total_reported"} and all(type(x) is int for x in v.values()):
        return str(v["shown"])+" из "+str(v["total_reported"])
    if k=="rank_table" and table_valid(v):
        return "; ".join(f'{r["position"]}. {r["game_name"]} [игровой ID {r["game_id"]}] — {r["value"]}' for r in v)
    raise ValueError("invalid_rank_field")

def valid_values(v):
    if not isinstance(v,dict) or set(v)-set(FIELDS) or "rank_table" not in v:return False
    try:
        if not all(parse_field(NAMES[k]+": "+field_value(k,x))==(k,x) for k,x in v.items()):return False
        if "rank_coverage" in v and v["rank_coverage"]["shown"]!=len(v["rank_table"]):return False
    except (ValueError,TypeError):return False
    return True

def valid_field_text(k,v):
    f=parse_field(NAMES[k]+": "+v) if isinstance(v,str) and k in NAMES else None
    return bool(f and f[0]==k and field_value(*f)==v)

def parse_notice(body,servers):
    from .official_notice import LABEL,BAD_LABEL
    if not isinstance(body,str) or not 1<=len(body)<=16000:return None
    lines=body.strip(" \t\r\n").splitlines()
    if not 2<=len(lines)<=6 or any(not 1<=len(x)<=(1100 if x.startswith("Таблица: ") else 180) for x in lines):return None
    m=re.fullmatch(rf"На сервере ([A-Za-z][A-Za-z -]{{0,39}}) опубликован рейтинг «({LABEL})»\.?",lines[0])
    if not m or m[1] not in servers or BAD_LABEL.search(m[2]) or not any(x.isalpha() for x in m[2]):return None
    fields={}
    for i,line in enumerate(lines[1:],2):
        f=parse_field(line)
        if not f or f[0] in fields:return None
        fields[f[0]]=dict(value=f[1],line=i,modality="source_statement",verified=False)
    if not valid_values({k:f["value"] for k,f in fields.items()}):return None
    return dict(rule_id="G05",label=m[2],server=m[1],statement_kind="explicit_rank_table",statement_line=1,
                reported_fields=fields,missing=[k for k in FIELDS if k not in fields],needs_verification=list(FIELDS),
                verified=False,authorship_verified=False,independent_confirmation=False,publication_ready=False)

def card_values(card):
    from cases.brief.official_notice import FIELD_NAMES
    out={}
    for f in card.get("facts",[]):
        k=f["section"].removeprefix("notice_")
        if k not in FIELDS:continue
        prefix="В публикации указано: "+FIELD_NAMES[k]+" — "
        text=f["attributed_text"]
        if not text.startswith(prefix) or not text.endswith(".") or k in out:raise ValueError("invalid_rank_fact")
        val=text[len(prefix):-1]
        if not valid_field_text(k,val):raise ValueError("invalid_rank_fact_value")
        out[k]=parse_field(NAMES[k]+": "+val)[1]
    if not valid_values(out):raise ValueError("invalid_rank_facts")
    return out

def summary(v,source_date):
    if type(source_date) is not int or not valid_values(v):raise ValueError("invalid_rank_conditions")
    missing=[k for k in FIELDS if k not in v]
    if missing:return dict(state="table_statement_only",missing=missing,rank_verified=False)
    # A final label posted before the stated cutoff is kept as a chronology
    # issue, even if the current time is already later than that cutoff.
    state=("stated_final_before_cutoff" if v["rank_stage"]=="итоговый" and source_date<v["rank_period"]["end"]["utc"] else
           "stated_final_table" if v["rank_stage"]=="итоговый" else "stated_intermediate_table")
    return dict(state=state,missing=[],first_in_stated_table=v["rank_table"][0],shown=v["rank_coverage"]["shown"],
                total_reported=v["rank_coverage"]["total_reported"],metric=v["rank_metric"],
                table_coverage_verified=False,rank_verified=False,award_verified=False,real_identity_inferred=False)
