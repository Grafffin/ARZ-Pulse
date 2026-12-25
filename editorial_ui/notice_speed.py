"""G02 source-attributed speed-record claims and reported protocol summaries."""
import re
from .notice_item_change import VERSION
FIELDS=("speed_claim","speed_track","speed_configuration","speed_version","speed_method","speed_runs")
NAMES={"speed_claim":"Заявленная скорость","speed_track":"Трасса","speed_configuration":"Модификации",
       "speed_version":"Версия","speed_method":"Метод измерения","speed_runs":"Повторные замеры"}
METHODS=("максимум по игровому спидометру","максимум по игровой телеметрии")
CONFIG=re.compile(r"конфигурация №([1-9][0-9]{0,8})")
SPEED=re.compile(r"([1-9][0-9]{0,3})(?:[,.]([0-9]))? км/ч")

def number(text):
    m=SPEED.fullmatch(text)
    if not m:return None
    n=int(m[1])*10+int(m[2] or 0)
    return n if 1<=n<=15000 else None

def number_text(n):
    if type(n) is not int or not 1<=n<=15000:raise ValueError("invalid_speed")
    return str(n//10)+(","+str(n%10) if n%10 else "")+" км/ч"

def label_ok(s):
    from .official_notice import LABEL,BAD_LABEL
    return isinstance(s,str) and bool(re.fullmatch(LABEL,s)) and not BAD_LABEL.search(s) and any(x.isalpha() for x in s)

def parse_field(line):
    if not isinstance(line,str) or len(line)>180 or ": " not in line:return None
    title,text=line.split(": ",1)
    k=next((k for k,v in NAMES.items() if v==title),None)
    if k=="speed_claim":
        n=number(text);return (k,n) if n is not None else None
    if k=="speed_track":
        return (k,text[1:-1]) if text.startswith("«") and text.endswith("»") and label_ok(text[1:-1]) else None
    if k=="speed_configuration":
        if text=="без модификаций":return k,"stock"
        m=CONFIG.fullmatch(text)
        if m:return k,int(m[1])
    if k=="speed_version" and re.fullmatch(VERSION,text):return k,text
    if k=="speed_method" and text in METHODS:return k,text
    if k=="speed_runs":
        rows=text.split("; ")
        if not 2<=len(rows)<=8:return None
        values=[number(x) for x in rows]
        if all(x is not None for x in values):return k,values
    return None

def field_value(k,v):
    if k=="speed_claim":return number_text(v)
    if k=="speed_track" and label_ok(v):return "«"+v+"»"
    if k=="speed_configuration":
        if v=="stock":return "без модификаций"
        if type(v) is int and 1<=v<=999999999:return "конфигурация №"+str(v)
    if k=="speed_version" and isinstance(v,str) and re.fullmatch(VERSION,v):return v
    if k=="speed_method" and v in METHODS:return v
    if k=="speed_runs" and isinstance(v,list) and 2<=len(v)<=8:return "; ".join(number_text(n) for n in v)
    raise ValueError("invalid_speed_field")

def valid_values(v):
    if not isinstance(v,dict) or set(v)-set(FIELDS) or "speed_claim" not in v:return False
    try:return all(parse_field(NAMES[k]+": "+field_value(k,x))==(k,x) for k,x in v.items())
    except (ValueError,TypeError):return False

def valid_field_text(k,v):
    f=parse_field(NAMES[k]+": "+v) if isinstance(v,str) and k in NAMES else None
    return bool(f and f[0]==k and field_value(*f)==v)

def parse_notice(body,servers):
    from .official_notice import LABEL
    if not isinstance(body,str) or not 1<=len(body)<=16000:return None
    lines=body.strip(" \t\r\n").splitlines()
    if not 2<=len(lines)<=7 or any(not 1<=len(x)<=180 for x in lines):return None
    m=re.fullmatch(rf"На сервере ([A-Za-z][A-Za-z -]{{0,39}}) заявлен рекорд скорости автомобиля «({LABEL})»\.?",lines[0])
    if not m or m[1] not in servers or not label_ok(m[2]):return None
    fields={}
    for i,line in enumerate(lines[1:],2):
        f=parse_field(line)
        if not f or f[0] in fields:return None
        fields[f[0]]=dict(value=f[1],line=i,modality="source_statement",verified=False)
    if not valid_values({k:f["value"] for k,f in fields.items()}):return None
    return dict(rule_id="G02",label=m[2],server=m[1],statement_kind="explicit_speed_record_claim",statement_line=1,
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
        if not text.startswith(prefix) or not text.endswith(".") or k in out:raise ValueError("invalid_speed_fact")
        val=text[len(prefix):-1]
        if not valid_field_text(k,val):raise ValueError("invalid_speed_fact_value")
        out[k]=parse_field(NAMES[k]+": "+val)[1]
    if not valid_values(out):raise ValueError("invalid_speed_facts")
    return out

def summary(v):
    if not valid_values(v):raise ValueError("invalid_speed_conditions")
    missing=[k for k in FIELDS if k not in v]
    if missing:return dict(state="claim_only",missing=missing,claim=v["speed_claim"],protocol_verified=False,record_verified=False)
    a=v["speed_runs"];claim=v["speed_claim"]
    return dict(state="reported_protocol",missing=[],claim=claim,minimum=min(a),maximum=max(a),run_count=len(a),
                claim_relation="above_reported_range" if claim>max(a) else "below_reported_range" if claim<min(a) else "within_reported_range",
                exact_claim_in_runs=claim in a,protocol_verified=False,record_verified=False,independent_confirmation=False)

SPEED_REPORT_HEADER=re.compile(r"Замеры к публикации: https://t\.me/arizona_rpcom/([1-9][0-9]{0,9})")
CONDITIONS=("speed_track","speed_configuration","speed_version","speed_method")
def header_target(body):
    if not isinstance(body,str) or not 1<=len(body)<=16000:return None
    lines=body.strip(" \t\r\n").splitlines()
    m=SPEED_REPORT_HEADER.fullmatch(lines[0]) if lines else None
    return int(m[1]) if m and int(m[1])<=2**31-1 else None

def parse_report(body,servers):
    from .official_notice import LABEL
    if header_target(body) is None:return None
    lines=body.strip(" \t\r\n").splitlines()
    if len(lines)!=7 or any(not 1<=len(x)<=180 for x in lines):return None
    m=re.fullmatch(rf"На сервере ([A-Za-z][A-Za-z -]{{0,39}}) опубликованы повторные замеры автомобиля «({LABEL})»\.?",lines[1])
    if not m or m[1] not in servers or not label_ok(m[2]):return None
    vals={}
    for line in lines[2:]:
        f=parse_field(line)
        if not f or f[0] in vals:return None
        vals[f[0]]=f[1]
    if set(vals)!={*CONDITIONS,"speed_runs"}:return None
    return dict(server=m[1],label=m[2],**vals)

def compare_report(base,report):
    if not all(k in base for k in CONDITIONS):return "speed_conditions_missing"
    if any(base[k]!=report[k] for k in CONDITIONS):return "speed_conditions_mismatch"
    return None

def report_relation(claim,values):
    return "reported_above_claim" if max(values)>claim else "reported_equal_maximum" if max(values)==claim else "reported_below_claim"
