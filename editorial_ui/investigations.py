"""Read-only local investigation queue view; validity rechecked on GET."""
from urllib.parse import urlencode
import sqlite3,re
from datetime import datetime,timezone
from cases.research.observed_basis import read_current_basis,basis_from_view
from cases.research.observed_queue import ObservedQueue
from .tokens import e,badge,empty
from .observed_research_render import OP,REASON
KEY_LABEL={"forum:":"Тема форума","official:":"Официальное обновление","story:":"Официальный сюжет"}
STATE={"queued":"Готово к локальной проверке","running":"Локальная проверка","retry":"Ожидание локального повтора",
       "done":"Локальный снимок перепроверен","blocked":"Нужно доказательство или разрешение","superseded":"Прежняя версия"}
LOCAL={"revalidate_case_projection":"Перепроверить текущую проекцию","review_local_mechanic_context":"Перепроверить локальный контекст механики"}
WHY={"local_projection_recheck":"Проверяется актуальная проекция, а не истинность события.",
     "local_context_recheck":"Проверяются текущие ссылки, не причинность.","local_read_leased":"Аренда локальной проверки.",
     "local_snapshot_rechecked":"Снимок источников актуален. Решение не подтверждено.",
     "local_context_rechecked":"Контекст повторно соответствует текущим локальным данным. Не подтверждает жалобу.",
     "local_snapshot_error":"Локальное чтение недоступно.","lease_expired":"Аренда истекла.",
     "current_case_basis_changed":"Проекция или план изменились.","current_basis_unavailable":"Текущая опора недоступна."}
def human_time(value):
    try:return datetime.fromtimestamp(value,timezone.utc).strftime("%d.%m.%Y %H:%M UTC")
    except (ValueError,TypeError,OverflowError,OSError):return "Неизвестно"
def queue_action(path,view,csrf):
    plan=view.get("research_plan");card=view.get("card")
    if not plan or not card or view.get("plan_error"):return None
    basis=basis_from_view(card,view["dependencies"],view["readiness"],view["observed_context"],plan)
    try:current=ObservedQueue(path,initialize=False).current(basis["case_key"]) if path.is_file() else None
    except (sqlite3.Error,OSError,ValueError):
        return dict(unavailable=True)
    return dict(csrf=csrf,case_key=basis["case_key"],revision=basis["revision"],projection=basis["projection"],
                plan_digest=basis["plan_digest"],generation=current["generation"] if current else 0,
                already_current=bool(current and current["state"]=="active" and current["fingerprint"]==basis["fingerprint"]))
def read_view(app,c,path,now,enabled):
    view=dict(schema="observed_investigation_view.v1",enabled=enabled,exists=False,cases=[],main_stream_writes=0,publication_ready=False)
    if not enabled or not path.is_file():return view
    try:
        q=ObservedQueue(path,initialize=False);rows=q.cases(21)
    except (sqlite3.Error,OSError,ValueError):
        view["error"]="local_queue_unavailable";return view
    view["exists"]=True;view["sample_limited"]=len(rows)>20
    try:view["last_cycle"]=q.last_cycle();view["capacity"]=q.capacity()
    except (sqlite3.Error,OSError,ValueError):view["last_cycle"]=None
    for old in rows[:20]:
        key=old["case_key"];gen=old["generation"]
        try:
            current=read_current_basis(app,c,key,now)
            if current is None:status="source_unavailable"
            elif old["state"]!="active" or current["fingerprint"]!=old["fingerprint"]:status="basis_changed"
            else:status="current"
        except (sqlite3.Error,ValueError,TypeError,KeyError,AttributeError,OverflowError):status="local_check_unavailable"
        jobs=[]
        try:
            records=q.generation_rows(key,gen)
            if not records and old["state"]=="unavailable" and gen>1:records=q.generation_rows(key,gen-1)
        except (sqlite3.Error,OSError,ValueError):records=[];status="local_check_unavailable"
        for job in records:
            # Stored jobs are not current if the source moved, regardless of
            # their prior result; the read-only view never modifies either DB.
            jobs.append(dict(operation=job["operation"],recorded_state=job["state"],state=job["state"] if status=="current" else "superseded",
                             reason=job["reason"],due=job["due"] if status=="current" else None,attempts=job["attempts"]))
        try:admission=q.admitted(key,gen if old["state"]!="unavailable" else max(0,gen-1))
        except (sqlite3.Error,OSError,ValueError):admission=None
        view["cases"].append(dict(case_key=key,revision=old["revision"] if status=="current" else None,
                                 generation=gen,source_check=status,recorded_state=old["state"],jobs=jobs,admission=admission))
    return view
def action_html(info):
    if not info:return ""
    if info.get("unavailable"):return '<section class="card"><h2>Локальная очередь недоступна</h2><p class="muted">Карточка остаётся доступной; журнал не изменён.</p></section>'
    values=dict(csrf=info["csrf"],action="enqueue",id=info["case_key"],revision=info["revision"],projection=info["projection"],plan_digest=info["plan_digest"],generation=info["generation"])
    fields="".join('<input type="hidden" name="'+e(k)+'" value="'+e(v)+'">' for k,v in values.items())
    return '<section class="card"><h2>Локальная очередь расследования</h2><p class="muted">Только локальные проверки актуальности. Внешние операции остаются заблокированы; нет автоматической публикации.</p><form method="post" action="/editorial-workspace-queue">'+fields+'<div class="row"><button>'+("Повторно сверить план" if info["already_current"] else "Добавить точный план в очередь")+'</button><a class="button secondary" href="/editorial-workspace-v1?section=investigations">Расследования</a></div></form></section>'
def html(view,csrf=None):
    if not view or not view.get("enabled"):
        return empty("Локальная очередь пока отключена","Функция предусмотрена для отдельной проверки. Основная очередь сборщика не изменена.")
    if view.get("error"):return empty("Локальная очередь недоступна","Журнал не изменён; откройте текущую карточку отдельно.")
    out='<section class="card"><h2>Локальная очередь расследований</h2><p class="muted">Отдельный тестовый журнал. Проверка — сверка текущих опор; не внешнее чтение источников, не решение по жалобе. Старые результаты скрываются при изменении основания.</p>'
    caps=view.get("capacity",{})
    full=[name for name,value in caps.items() if value.get("full")]
    if full:
        labels={"cases":"дела","jobs":"работы","log":"журнал работ","cycles":"журнал циклов"}
        out+='<div class="notice"><strong>Локальное хранилище достигло предела</strong><p>'+e(", ".join(labels[x] for x in full))+'. Старые записи не удаляются; новые работы могут быть недоступны. Это не сбой сбора источников.</p></div>'
    if csrf:
        out+='<form method="post" action="/editorial-workspace-queue"><input type="hidden" name="csrf" value="'+e(csrf)+'"><div class="row"><button name="action" value="pilot"'+(' disabled' if "cycles" in full or "log" in full else '')+'>Локальный цикл: отобрать и перепроверить</button>'
        if view["exists"]:out+='<button class="button secondary" name="action" value="tick"'+(' disabled' if "log" in full else '')+'>Сверить изменения и выполнить один локальный шаг</button>'
        out+='</div></form>'
    out+='<p class="muted">Цикл ограничен шестью новыми делами, двумя локальными работами и пятью пересверками. Внешние запросы не выполняются.</p>'
    if view.get("last_cycle"):
        cycle=view["last_cycle"]["summary"]
        out+='<div class="notice"><div class="row"><strong>Последний локальный цикл</strong><small>'+e(human_time(view["last_cycle"]["ts"]))+'</small></div><p>Кандидатов: '+e(cycle["discovered"])+' · Добавлено: '+e(cycle["admitted"])+' · Готово локальных работ: '+e(cycle["worker_states"].get("done",0))+' · Внешних вызовов: 0</p>'
        capacity=cycle["admission_states"].get("capacity_blocked",0)+cycle["worker_states"].get("capacity_blocked",0)+cycle["refresh_states"].get("capacity_blocked",0)
        if capacity:out+='<p>Отложено по пределу локального хранилища: '+e(capacity)+'</p>'
        rejected=sum(v for k,v in cycle["admission_states"].items() if k not in ("queued","duplicate","capacity_blocked"))
        if rejected:out+='<p class="muted">Не поставлено из-за изменившихся или недоступных оснований: '+e(rejected)+'</p>'
        out+='</div>'
    out+='</section>'
    if not view["cases"]:out+=empty("Нет планов в очереди","Откройте актуальное дело и добавьте его план.", "/editorial-workspace-v1?section=selection","К подборке")
    desc={"current":"Основание актуально","basis_changed":"Текущая проекция или план изменились","source_unavailable":"Текущая опора недоступна","local_check_unavailable":"Локальная сверка не удалась"}
    for row in view["cases"]:
        key=row["case_key"];kind=next((v for p,v in KEY_LABEL.items() if key.startswith(p)),"Дело")
        status=row["source_check"]
        out+='<section class="card"><div class="row"><h3>'+e(kind)+'</h3>'+badge("research_only" if status=="current" else "superseded")+'</div><p>'+e(desc[status])+'</p><small class="wrap">'+e(key)+' · поколение '+e(row["generation"])+'</small>'
        if status=="current":out+='<p><a href="'+e("/editorial-workspace-v1?"+urlencode(dict(id=key,revision=row["revision"],entry="radar")))+'">Открыть актуальное дело</a></p>'
        trigger=row.get("admission") or {}
        if trigger.get("kind")=="exact_reference":
            out+='<p class="muted">Основание постановки: точная ссылка из радара. Исторический указатель, не независимое подтверждение.</p>'
            link=trigger.get("source_url")
            if isinstance(link,str) and re.fullmatch(r"https://t\.me/[A-Za-z][A-Za-z0-9_]{3,31}/[1-9][0-9]{0,9}",link):
                out+='<p><a rel="noreferrer" href="'+e(link)+'">Цитирующее сообщение на момент отбора</a></p>'
        elif trigger.get("kind")=="ranked_case":out+='<p class="muted">Основание постановки: текущая редакционная подборка.</p>'

        for job in row["jobs"]:
            state=job["state"]
            reason=WHY.get(job["reason"],REASON.get(job["reason"],"Требуется сверка основания.")) if status=="current" else desc[status]+". Прошлый результат не используется."
            out+='<div class="fact"><div class="row"><strong>'+e(LOCAL.get(job["operation"],OP.get(job["operation"],"Проверка")) )+'</strong>'+badge(state)+'</div><p>'+e(STATE[state])+' · '+e(reason)+'</p>'
            if job["due"] is not None:out+='<small>Следующая допустимая локальная проверка: '+e(human_time(job["due"]))+'</small>'
            out+='</div>'
        out+='</section>'
    if view.get("sample_limited"):out+='<p class="muted">Показано не более 20 дел.</p>'
    return out
