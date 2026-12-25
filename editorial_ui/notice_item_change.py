"""G03: exact attributed item-property comparisons from one public post.

This is not a game-state observation. No arbitrary values, private identifiers,
source retrieval or inference of implemented bonuses. Every field round-trips
through the same bounded grammar before projection and draft validation.
"""
import re

NEEDED_FIELDS=("version_pair","property_change","activation","restriction")
FIELDS=NEEDED_FIELDS+("item_id","description_links")
PROPERTY={
    "бонус опыта": ("xp_bonus","%",1000),
    "шанс срабатывания": ("proc_chance","%",100),
    "время восстановления": ("cooldown"," с",86400),
    "длительность эффекта": ("duration"," с",86400),
    "восстановление здоровья": ("health_restore"," ед",100000),
    "вместимость": ("capacity"," ед",100000),
}
PROPERTY_BY_ID={v[0]:(k,v[1],v[2]) for k,v in PROPERTY.items()}
ACTIVATION={"при использовании":"use","при экипировке":"equip",
            "при выполнении задания":"quest","в бою":"combat"}
ACTIVATION_TEXT={v:k for k,v in ACTIVATION.items()}
VERSION=r"(?:0|[1-9][0-9]{0,2})(?:\.(?:0|[1-9][0-9]{0,2})){1,3}"
NUMBER=r"(?:0|[1-9][0-9]{0,5})"
VERSIONS=re.compile(rf"({VERSION}) (?:→|->) ({VERSION})")
PROP=re.compile(rf"({'|'.join(re.escape(x) for x in PROPERTY)}); до: ({NUMBER})(%| с| ед\.?); после: ({NUMBER})(%| с| ед\.?)")
SHORT_PROP=re.compile(rf"({'|'.join(re.escape(x) for x in PROPERTY)}): ({NUMBER})(%| с| ед\.?) (?:→|->) ({NUMBER})(%| с| ед\.?)",re.I)
LEVEL=re.compile(r"игрокам от ([1-9][0-9]{0,3}) уровня")
USES=re.compile(r"не более ([1-9][0-9]{0,3}) раз в сутки")
ITEM_ID=re.compile(r"[1-9][0-9]{0,9}")
DESCRIPTION_URL=re.compile(r"https://t\.me/arizona_rpcom/([1-9][0-9]{0,9})")
DESCRIPTION_LINKS=re.compile(r"(https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}) (?:→|->) (https://t\.me/arizona_rpcom/[1-9][0-9]{0,9})")

def _property(m):
    if not m:return None
    kind,unit,limit=PROPERTY[m[1].lower()]
    before,after=int(m[2]),int(m[4])
    if m[3].rstrip(".")!=unit or m[5].rstrip(".")!=unit or before==after or max(before,after)>limit:return None
    return {"kind":kind,"before":before,"after":after}

def parse_field(line):
    if not isinstance(line,str) or len(line)>180:return None
    if (m:=SHORT_PROP.fullmatch(line)):
        value=_property(m)
        return ("property_change",value) if value else None
    if ": " not in line:return None
    key,value=line.split(": ",1)
    if key=="ID предмета" and ITEM_ID.fullmatch(value) and int(value)<=2**31-1:return "item_id",int(value)
    if key=="Описания" and (m:=DESCRIPTION_LINKS.fullmatch(value)) and valid_links({"before":m[1],"after":m[2]}):return "description_links",{"before":m[1],"after":m[2]}
    if key=="Версии" and (m:=VERSIONS.fullmatch(value)) and m[1]!=m[2]:
        return "version_pair",{"before":m[1],"after":m[2]}
    if key=="Свойство" and (v:=_property(PROP.fullmatch(value))):
        return "property_change",v
    if key=="Активация" and value in ACTIVATION:return "activation",ACTIVATION[value]
    if key=="Ограничение":
        if (m:=LEVEL.fullmatch(value)):return "restriction",{"kind":"minimum_level","value":int(m[1])}
        if (m:=USES.fullmatch(value)):return "restriction",{"kind":"daily_uses","value":int(m[1])}
        if value=="ограничения не указаны":return None
        if value=="без ограничения уровня":return "restriction",{"kind":"no_level_limit_stated"}
    return None

def valid_links(v):
    if not isinstance(v,dict) or set(v)!={"before","after"} or not all(isinstance(v[k],str) and DESCRIPTION_URL.fullmatch(v[k]) for k in v):return False
    return 0<int(v["before"].rsplit("/",1)[1])<int(v["after"].rsplit("/",1)[1])<=2**31-1

def field_value(field,v):
    """Raise for any malformed typed value, including bool coercion."""
    if field=="item_id":
        if type(v) is not int or not 1<=v<=2**31-1:raise ValueError("invalid_item_id")
        return str(v)
    if field=="description_links":
        if not valid_links(v):raise ValueError("invalid_description_links")
        return v["before"]+" → "+v["after"]
    if field=="version_pair":
        if not isinstance(v,dict) or set(v)!={"before","after"} or not all(isinstance(v[k],str) and re.fullmatch(VERSION,v[k]) for k in v) or v["before"]==v["after"]:raise ValueError("invalid_item_versions")
        return v["before"]+" → "+v["after"]
    if field=="property_change":
        if not isinstance(v,dict) or set(v)!={"kind","before","after"} or not isinstance(v["kind"],str) or v["kind"] not in PROPERTY_BY_ID:raise ValueError("invalid_item_property")
        label,unit,limit=PROPERTY_BY_ID[v["kind"]]
        a,b=v["before"],v["after"]
        if type(a) is not int or type(b) is not int or not 0<=a<=limit or not 0<=b<=limit or a==b:raise ValueError("invalid_item_values")
        return label+": "+str(a)+unit+" → "+str(b)+unit
    if field=="activation":
        if not isinstance(v,str) or v not in ACTIVATION_TEXT:raise ValueError("invalid_item_activation")
        return ACTIVATION_TEXT[v]
    if field=="restriction":
        if not isinstance(v,dict):raise ValueError("invalid_item_restriction")
        if v=={"kind":"no_level_limit_stated"}:return "без ограничения уровня"
        if set(v)!={"kind","value"} or type(v["value"]) is not int or not 1<=v["value"]<=9999:raise ValueError("invalid_item_restriction")
        if v["kind"]=="minimum_level":return "игрокам от "+str(v["value"])+" уровня"
        if v["kind"]=="daily_uses":return "не более "+str(v["value"])+" раз в сутки"
    raise ValueError("invalid_item_field")

def valid_field_text(field,text):
    if not isinstance(text,str):return False
    label={"version_pair":"Версии: ","property_change":"","activation":"Активация: ","restriction":"Ограничение: ","item_id":"ID предмета: ","description_links":"Описания: "}.get(field)
    if label is None:return False
    parsed=parse_field(label+text)
    return bool(parsed and parsed[0]==field and field_value(field,parsed[1])==text)

def same_property(a,b):
    # The property identity is an explicit part of the comparable subject.
    # An occurrence of the same item label alone cannot bind a different stat.
    pa=a.get("reported_fields",{}).get("property_change",{}).get("value",{})
    pb=b.get("reported_fields",{}).get("property_change",{}).get("value",{})
    return bool(pa.get("kind") and pa.get("kind")==pb.get("kind"))

def correction_comparable(a,b):
    if not same_property(a,b):return False
    # Explicit item identities and exact description pointers are not mutable
    # comparable values. If either changes, retain the exact correction only
    # as a pointer for review, not a new typed property assignment.
    for key in ("item_id","description_links"):
        if a["reported_fields"].get(key,{}).get("value")!=b["reported_fields"].get(key,{}).get("value"):return False
    return True

def practical_question(v):
    field_value("property_change",v)
    return {
       "xp_bonus":"Сравнить опыт за одинаковое задание или действие при одинаковых условиях.",
       "proc_chance":"Сравнить серии одинаковых действий; без числа попыток вероятность не оценивать.",
       "cooldown":"Замерить время повторного использования при одинаковой версии и условиях.",
       "duration":"Замерить длительность эффекта при одинаковых условиях.",
       "health_restore":"Сравнить восстановление при одинаковом исходном здоровье и условиях.",
       "capacity":"Сравнить допустимую вместимость при одинаковой версии и конфигурации.",
    }[v["kind"]]
