"""G04: explicit possible game rewards, never odds or confirmed inventory.

Only a bounded official statement about a named game container/event.
No advice to open cases, spend money or claim a reward, and no inferred
probabilities or player identities.
"""
import re
from .notice_item_change import VERSION,ITEM_ID
FIELDS=("reward_container_id","reward_version","reward_list")
NEEDED_FIELDS=FIELDS
KIND_TEXT={"case":"кейса","event":"события"}
MAX_REWARDS=8

def _label_ok(label):
    from .official_notice import LABEL,BAD_LABEL
    return isinstance(label,str) and bool(re.fullmatch(LABEL,label)) and not BAD_LABEL.search(label) and any(ch.isalpha() for ch in label)

def valid_rewards(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_REWARDS:return False
    names=set();ids=set()
    for r in rows:
        if not isinstance(r,dict) or set(r)!={"label","item_id"} or not _label_ok(r["label"]):return False
        label=r["label"].casefold();ident=r["item_id"]
        if label in names or ident is not None and (type(ident) is not int or not 1<=ident<=2**31-1 or ident in ids):return False
        names.add(label)
        if ident is not None:ids.add(ident)
    return True

def parse_reward(value):
    from .official_notice import LABEL
    if not isinstance(value,str):return None
    m=re.fullmatch(rf"«({LABEL})»(?: \(ID ([1-9][0-9]{{0,9}})\))?",value)
    if not m:return None
    r={"label":m[1],"item_id":int(m[2]) if m[2] else None}
    return r if valid_rewards([r]) else None

def parse_list(value):
    if not isinstance(value,str) or not 1<=len(value)<=900:return None
    rows=[parse_reward(v) for v in re.split(r"; |, ",value)]
    return rows if valid_rewards(rows) else None

def parse_field(line,kind):
    if not isinstance(line,str) or ": " not in line:return None
    key,value=line.split(": ",1)
    if key==("ID кейса" if kind=="case" else "ID события") and ITEM_ID.fullmatch(value) and int(value)<=2**31-1:
        return "reward_container_id",int(value)
    if key=="Версия" and re.fullmatch(VERSION,value):return "reward_version",value
    if key=="Возможные награды" and (rows:=parse_list(value)) is not None:return "reward_list",rows
    return None

def field_value(field,v):
    if field=="reward_container_id":
        if type(v) is not int or not 1<=v<=2**31-1:raise ValueError("invalid_reward_container_id")
        return str(v)
    if field=="reward_version":
        if not isinstance(v,str) or not re.fullmatch(VERSION,v):raise ValueError("invalid_reward_version")
        return v
    if field=="reward_list" and valid_rewards(v):
        return "; ".join("«"+r["label"]+"»"+(" (ID "+str(r["item_id"])+")" if r["item_id"] is not None else "") for r in v)
    raise ValueError("invalid_reward_field")

def valid_field_text(field,value):
    prefix={"reward_container_id":"ID кейса: ","reward_version":"Версия: ","reward_list":"Возможные награды: "}.get(field)
    if prefix is None or not isinstance(value,str):return False
    p=parse_field(prefix+value,"case")
    return bool(p and p[0]==field and field_value(*p)==value)

def parse_notice(body,servers):
    from .official_notice import LABEL
    if not isinstance(body,str) or not 1<=len(body)<=16000:return None
    lines=body.strip(" \t\r\n").splitlines()
    if not 2<=len(lines)<=12 or any(not 1<=len(x)<=900 for x in lines):return None
    m=re.fullmatch(rf"На сервере ([A-Za-z][A-Za-z -]{{0,39}}) (?:опубликован список возможных наград|объявлены возможные награды) (кейса|события) «({LABEL})»\.?",lines[0])
    if not m or m[1] not in servers or not _label_ok(m[3]):return None
    kind="case" if m[2]=="кейса" else "event"
    fields={}
    def add(k,v,line):
        if k in fields:raise ValueError("duplicate_reward_field")
        fields[k]={"value":v,"line":line,"modality":"source_statement","verified":False}
    try:
        for i,line in enumerate(lines[1:],2):
            if line=="Возможные награды:":
                # The explicit list consumes all remaining bullet lines.
                tail=lines[i:]
                if not 1<=len(tail)<=MAX_REWARDS:return None
                rewards=[parse_reward(x[2:]) if x.startswith(("- ","• ")) else None for x in tail]
                if not valid_rewards(rewards):return None
                add("reward_list",rewards,i);break
            pair=parse_field(line,kind)
            if not pair:return None
            add(*pair,i)
    except ValueError:return None
    if "reward_list" not in fields:return None
    return dict(rule_id="G04",label=m[3],server=m[1],reward_kind=kind,statement_kind="possible_reward_list_wording",
                statement_line=1,reported_fields=fields,missing=[k for k in FIELDS if k not in fields],
                needs_verification=list(FIELDS),verified=False,authorship_verified=False,
                independent_confirmation=False,publication_ready=False)

def same_identity(a,b):
    if a.get("reward_kind")!=b.get("reward_kind"):return False
    for field in ("reward_container_id","reward_version"):
        v=a["reported_fields"].get(field,{}).get("value")
        if v is None or v!=b["reported_fields"].get(field,{}).get("value"):return False
    return True

def equivalent_lists(a,b):
    if not valid_rewards(a) or not valid_rewards(b):return False
    return {(r["label"],r["item_id"]) for r in a}=={(r["label"],r["item_id"]) for r in b}
