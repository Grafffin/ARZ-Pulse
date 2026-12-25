"""F11 exact public fix statement and comparable reported test wording."""
import re
from .notice_item_change import parse_field as item_field,field_value as item_value,VERSION
FIELDS=("fix_versions","fix_scenario","fix_problem")
STATES={"анонсировано исправление":"planned","заявлено об исправлении":"claimed_fixed"}
SCENARIOS={
    "открытие интерфейса":"open_ui","выполнение операции":"execute_action","сохранение результата":"save_result",
    "загрузка данных":"load_data","вход в игру":"login","отображение объекта":"display_object",
}
SCENARIO_TEXT={v:k for k,v in SCENARIOS.items()}
PROBLEMS={
    "интерфейс не открывается":("ui_not_open",{"open_ui"}),
    "операция не выполняется":("action_failed",{"execute_action"}),
    "результат не сохраняется":("save_failed",{"save_result"}),
    "данные не загружаются":("load_failed",{"load_data"}),
    "вход недоступен":("login_failed",{"login"}),
    "объект не отображается":("object_not_shown",{"display_object"}),
    "игра зависает":("freeze",set(SCENARIOS.values())),
}
PROBLEM_TEXT={v[0]:k for k,v in PROBLEMS.items()}
PROBLEM_SCENARIOS={v[0]:v[1] for v in PROBLEMS.values()}
TEST_HEADER=re.compile(r"Проверка к публикации: https://t\.me/arizona_rpcom/([1-9][0-9]{0,9})")

def field(line):
    if not isinstance(line,str) or len(line)>180:return None
    if line.startswith("Версии: "):
        p=item_field(line)
        if p and p[0]=="version_pair":return "fix_versions",p[1]
    if ": " not in line:return None
    k,v=line.split(": ",1)
    if k=="Сценарий" and v in SCENARIOS:return "fix_scenario",SCENARIOS[v]
    if k=="Ошибка" and v in PROBLEMS:return "fix_problem",PROBLEMS[v][0]
    return None

def field_value(k,v):
    if k=="fix_versions":return item_value("version_pair",v)
    if k=="fix_scenario" and isinstance(v,str) and v in SCENARIO_TEXT:return SCENARIO_TEXT[v]
    if k=="fix_problem" and isinstance(v,str) and v in PROBLEM_TEXT:return PROBLEM_TEXT[v]
    raise ValueError("invalid_fix_field")

def valid_field_text(k,v):
    prefix={"fix_versions":"Версии: ","fix_scenario":"Сценарий: ","fix_problem":"Ошибка: "}.get(k)
    if prefix is None or not isinstance(v,str):return False
    f=field(prefix+v)
    return bool(f and f[0]==k and field_value(*f)==v)

def label_ok(label):
    from .official_notice import LABEL,BAD_LABEL
    return isinstance(label,str) and bool(re.fullmatch(LABEL,label)) and not BAD_LABEL.search(label) and any(ch.isalpha() for ch in label)

def parse_notice(body,servers):
    from .official_notice import LABEL
    if not isinstance(body,str) or not 1<=len(body)<=16000:return None
    lines=body.strip(" \t\r\n").splitlines()
    if not 3<=len(lines)<=4 or any(not 1<=len(x)<=180 for x in lines):return None
    m=re.fullmatch(rf"На сервере ([A-Za-z][A-Za-z -]{{0,39}}) (анонсировано исправление|заявлено об исправлении) механики «({LABEL})»\.?",lines[0])
    if not m or m[1] not in servers or not label_ok(m[3]):return None
    fields={}
    for i,line in enumerate(lines[1:],2):
        f=field(line)
        if not f or f[0] in fields:return None
        fields[f[0]]=dict(value=f[1],line=i,modality="source_statement",verified=False)
    if not {"fix_scenario","fix_problem"}<=set(fields) or fields["fix_scenario"]["value"] not in PROBLEM_SCENARIOS[fields["fix_problem"]["value"]]:return None
    return dict(rule_id="F11",label=m[3],server=m[1],fix_state=STATES[m[2]],statement_kind="explicit_fix_wording",statement_line=1,
                reported_fields=fields,missing=[k for k in FIELDS if k not in fields],needs_verification=list(FIELDS),
                verified=False,authorship_verified=False,independent_confirmation=False,publication_ready=False)

def header_target(body):
    if not isinstance(body,str) or not 1<=len(body)<=16000:return None
    lines=body.strip(" \t\r\n").splitlines()
    m=TEST_HEADER.fullmatch(lines[0]) if lines else None
    return int(m[1]) if m and int(m[1])<=2**31-1 else None

def parse_test(body,servers):
    from .official_notice import LABEL
    if header_target(body) is None:return None
    lines=body.strip(" \t\r\n").splitlines()
    if len(lines)!=7 or any(not 1<=len(x)<=180 for x in lines):return None
    m=re.fullmatch(rf"На сервере ([A-Za-z][A-Za-z -]{{0,39}}) сообщено о проверке механики «({LABEL})»\.?",lines[1])
    if not m or m[1] not in servers or not label_ok(m[2]):return None
    values={}
    for line in lines[2:]:
        if (p:=re.fullmatch(rf"Версия: ({VERSION})",line)):k,v="version",p[1]
        elif (p:=re.fullmatch(r"Попыток: ([1-9][0-9]{0,3})",line)):k,v="attempts",int(p[1])
        elif (p:=re.fullmatch(r"Воспроизведений ошибки: (0|[1-9][0-9]{0,3})",line)):k,v="failures",int(p[1])
        elif (p:=field(line)) and p[0] in ("fix_scenario","fix_problem"):k,v=p
        else:return None
        if k in values:return None
        values[k]=v
    if set(values)!={"version","attempts","failures","fix_scenario","fix_problem"} or not 0<=values["failures"]<=values["attempts"]<=1000 or values["fix_scenario"] not in PROBLEM_SCENARIOS[values["fix_problem"]]:return None
    return dict(server=m[1],label=m[2],**values)
