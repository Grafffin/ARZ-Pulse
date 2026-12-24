"""P42–P47 private local workspace presentation, real snapshot or explicit unknown."""
import re
from urllib.parse import urlsplit,parse_qs,urlencode
from .tokens import CSS,e,badge,empty

LABEL={"complaint":"Жалоба","auction":"Аукцион","official_story":"Событие","official_update":"Обновление","secondary_change":"Рынок"}
REASONS={"dated_direct_evidence_review_authority":"Есть ответ — сверить полномочия","complaint_review_required":"Свидетельства расходятся","closed_case_with_substantive_statement":"Есть содержательный ответ","literal_statement_no_authority":"Позиция источника, не решение","auction_direct_fields_observed":"Проверить авторство итогов","official_card_effective_date":"Указана дата доступности"}
MISSING={"authority_at_decision_date":"Полномочия автора на дату","game_character_identity":"Подтверждённый игровой ID","rule_version_at_event":"Редакция правила","appeal_link":"Прямая апелляция","asset_or_list_context":"Данные игрового контекста","original_observation":"Исходное сообщение","current_reply_observation":"Выбранный ответ","current_reply_typed_statement":"Решение в ответе"}
ACTIONS={"verify_authority":"Сверить полномочия автора","resolve_conflict":"Сопоставить противоречивые источники","obtain_original":"Проверить исходное сообщение","obtain_reply":"Проверить текущий ответ","extract_current_reply":"Уточнить формулировку ответа"}

def href(params,**kw):
    d=dict(params)
    for k,v in kw.items():
        if v is None:d.pop(k,None)
        else:d[k]=v
    return "/editorial-workspace-v1"+("?" + urlencode(d) if d else "")

def identify(row):
    wk=row.get("workspace_key")
    if isinstance(wk,list) and len(wk)==2 and re.fullmatch(r"story:[a-f0-9]{32}",wk[0]) and re.fullmatch(r"[a-f0-9]{64}",wk[1]):return tuple(wk)
    u=urlsplit(row.get("href",""))
    if u.path!="/editorial-brief":return None
    q=parse_qs(u.query)
    id=q.get("id",[""])[0];rev=q.get("revision",[""])[0]
    return (id,rev) if re.fullmatch(r"(?:forum:[1-9][0-9]{0,19}|official:[0-9]{6,20})",id) and re.fullmatch(r"[1-9][0-9]{0,9}",rev) else None

def only_safe_legacy(link):
    u=urlsplit(link)
    return not u.scheme and not u.netloc and u.path in ("/editorial-brief","/editorial-story","/editorial-official-tg")

def visible_rows(desk,params):
    q=params.get("q","").casefold();kind=params.get("kind","all");lane=params.get("lane","all")
    return [(name,r) for name in ("primary","research") if lane in ("all",name) for r in desk.get(name,[])
            if (kind=="all" or r.get("kind")==kind) and (not q or q in str(r.get("title","")).casefold() or q in str(r.get("scope","")).casefold())]

def _nav(section):
    lines=[("desk","Сегодня","/editorial-workspace-v1"),("radar","Радар","/?page=radar"),("checks","Проверки","/editorial-workspace-v1?section=checks"),
           ("sources","Ещё","/editorial-workspace-v1?section=sources"),("all","Все истории","/?page=editorial"),("sourceadmin","Источники","/?page=sources"),("analytics","Аналитика","/editorial-workspace-v1?section=analytics"),("system","Система","/editorial-model-state")]
    return '<nav class="nav" aria-label="Основная навигация"><div class="brand">ARZ <b>Pulse</b><p class="muted">Редакция</p></div>'+''.join('<a '+('class="desktop-only" ' if i in ("all","sourceadmin","system","analytics") else '')+('aria-current="page" ' if i==section else '')+'href="'+e(url)+'">'+e(label)+'</a>' for i,label,url in lines)+'</nav>'

def _filter(p):
    def options(vals,key):
        return ''.join('<option value="'+e(v)+'"'+(' selected' if p.get(key,"all")==v else '')+'>'+e(t)+'</option>' for v,t in vals)
    return '<form class="filter" method="get" action="/editorial-workspace-v1"><label class="search">Поиск<input name="q" value="'+e(p.get("q",""))+'" placeholder="Тема или сервер"></label><label>Тип<select name="kind">'+options([("all","Все типы"),*LABEL.items()],"kind")+'</select></label><label>Очередь<select name="lane">'+options([("all","Все"),("primary","Приоритет"),("research","Проверка")],"lane")+'</select></label><button>Показать</button></form>'

def _rows(desk,params):
    result=[];filtered=visible_rows(desk,params)
    for lane,r in filtered:
        key=identify(r);selected=key and key==(params.get("id"),params.get("revision"))
        link=href(params,id=key[0],revision=key[1]) if key and r.get("kind") in ("complaint","auction","official_update","official_story") else r.get("href","")
        if not (link.startswith("/editorial-workspace-v1?") or only_safe_legacy(link)):continue
        reason=REASONS.get(r.get("reason"),"Нужно проверить источник")
        conflict=r.get("reason")=="complaint_review_required"
        result.append('<article class="card'+(' selected' if selected else '')+'"><div class="row"><small>'+e(LABEL.get(r.get("kind"),"История"))+' · '+e(r.get("scope") or "Сервер не уточнён")+'</small>'+badge("conflict_review" if conflict else "research_only")+'</div><h3>'+e(r.get("title",""))+'</h3><p class="muted">'+e(reason)+'</p><div class="row"><small>'+e(r.get("source_date") or "Дата свидетельства неизвестна")+'</small><a class="button secondary" href="'+e(link)+'">Открыть</a></div></article>')
    if not result:
        result.append(empty("Нет совпадений" if desk.get("primary") or desk.get("research") else "Нет новых проверяемых историй","Измените фильтры." if desk.get("primary") or desk.get("research") else "Сбор и наличие событий проверяются отдельно.",href({}),"Сбросить фильтры"))
    return ''.join(result)

def _fact(f):
    return '<div class="fact"><small>'+e(f["section"])+'</small><p>'+e(f["attributed_text"])+'</p><a href="'+e(f["source_url"])+'" rel="noreferrer">Точный пост</a> <small>'+e(f["source_date"])+'</small></div>'

def _detail(card,params,context=None,review=None,readiness=None,presentation=None):
    if not card:return empty("Дело недоступно или изменилось","Вернитесь в список и откройте текущую версию.",href(params,id=None,revision=None),"Вернуться")
    if card.get("schema")=="observed_research_card.v1":return observed_detail(card,params,readiness,presentation)
    back=href(params,id=None,revision=None)
    critical=card["state"]=="conflict_review"
    text='<a class="button secondary mobile-back" href="'+e(back)+'">← Сохранить фильтры и вернуться</a><div class="detailhead">'+badge(card["state"])+'<h2>'+e(card["headline"])+'</h2><p class="muted">Причина интереса: '+e("Ответ с контекстом" if card.get("why_interesting") else "Проверка текущих свидетельств")+'</p></div>'
    if critical:text+='<div class="warning" role="alert"><strong>Сведения расходятся.</strong><p>Общий приговор не установлен. Требуется сверка.</p></div>'
    text+='<div class="notice"><strong>Следующее действие</strong><p>'+e(ACTIONS.get(card["next_check"],"Проверить данные"))+'</p><a class="button secondary" href="'+e(card["source_url"])+'" rel="noreferrer">Исходная тема</a></div>'
    text+='<section class="card"><h2>Главное из источников</h2>'+(''.join(_fact(f) for f in card["facts"][:3]) or empty("Нет извлечённых фактов","Сведения ещё не подтверждены."))
    if len(card["facts"])>3:text+='<details class="details"><summary>Остальные сведения ('+str(len(card["facts"])-3)+')</summary>'+''.join(_fact(f) for f in card["facts"][3:])+'</details>'
    text+='</section><section class="card"><h2>Что ещё проверить</h2><ul class="mutedlist">'+''.join('<li>'+e(MISSING.get(x,x))+'</li>' for x in card["missing"])+'</ul>'
    for check in card["review_checks"]:
        text+='<p class="warning">'+e(check["reason"])+'</p>'+''.join('<p><a href="'+e(u)+'" rel="noreferrer">Свидетельство конфликта</a></p>' for u in check["source_urls"])
    text+='<details class="details"><summary>Хронология и источники ('+str(len(card["sources"]))+')</summary>'+''.join('<div class="fact"><a href="'+e(s["url"])+'" rel="noreferrer">Пост · '+e(s["role"])+'</a><small> '+e(s["source_date"])+'</small></div>' for s in card["sources"])+'</details>'
    if card.get("change"):text+='<div class="notice">Ответ изменился. Предыдущая версия — только история.</div>'
    text+='</section>'
    if readiness is not None:text+=readiness_html(readiness)
    if context is not None:text+=context_html(context)
    if review is not None:text+=review_html(card,review,params)
    old="/editorial-brief?"+urlencode(dict(id=card["event_id"],revision=card["revision"]))
    return text+'<a class="button secondary" href="'+e(old)+'">Полная прежняя карточка</a>'

def context_html(x):
    values=x.get("valuation",{});out='<section class="card"><h2>Игровой контекст</h2><p class="muted">Только сведения, относящиеся к делу. '+e(x.get("scope",""))+'</p>'
    if values.get("estimated",0):
        out+='<p>Оценено '+e(values["estimated"])+' из '+e(values["known_owned"])+' известных объектов. Дата '+e(values["date"])+'</p>'
        for t in values["totals"]:
            if t["low"] is not None:out+='<p class="numbers">'+e(t["low"])+'–'+e(t["high"])+' '+e(t["currency"])+'</p>'
    else:out+='<p>Стоимость неизвестна; нет достаточного доказательства владения или сравнения.</p>'
    for item in x.get("role_context",{}).get("roles",[]):out+='<div class="fact"><strong>'+e(item["role"])+'</strong><p>'+e(item["organization"])+' · '+e(item["at_event"]["state"])+'</p></div>'
    for item in x.get("asset_context",{}).get("assets",[]):out+='<div class="fact"><strong>'+e(item["asset_type"])+' · '+e(item["asset_game_id"])+'</strong><p>На дату: '+e(item["at_event"]["state"])+'; последнее состояние: '+e(item["at_as_of"]["state"])+'</p></div>'
    for item in x.get("list_context",{}).get("entries",[]):out+='<p>'+e(item["list_kind"])+' · '+e(item["scope"])+' · '+e(item["at_as_of"]["state"])+'</p>'
    return out+'</section>'

def checks_html(rows):
    if not rows:return empty("Нет локальных задач","Очередь недоступна или пока не сформирована.")
    out='<section class="card"><h2>Проверки</h2>'
    for row in rows:
        out+='<div class="fact"><div class="row">'+badge(row["state"])+'<strong>'+e(row["kind"])+'</strong></div><p>'+e(row["reason"])+'</p><small>'+('Следующее допустимое время: '+e(row["due"]) if row.get("due") is not None else "Нет назначенного времени")+'</small></div>'
    return out+'</section>'

def sources_html(sources,diagnostics=None):
    if sources is None:return empty("Диагностика недоступна","Проверьте состояние сборщика.")
    out='<section class="card"><h2>Источники и сбор</h2>'
    if diagnostics is not None:
        out+=diagnostics_html(diagnostics)
    for r in sources:
        out+='<div class="fact"><strong>'+e(r["id"])+'</strong><p>'+e(r["state"])+'</p><small>'+e(r.get("detail",""))+'</small></div>'
    return out+'</section><a class="button secondary" href="/?page=external">Управление источниками</a>'

def render(desk,params,*,card=None,context=None,queue=None,sources=None,review=None,diagnostics=None,analytics=None,readiness=None,presentation=None):
    section=params.get("section","desk")
    title={"desk":"Сегодня","checks":"Проверки","sources":"Покрытие и сбор","analytics":"Качество и аналитика"}[section]
    body='<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ARZ Pulse · '+e(title)+'</title><style>'+CSS+'</style></head><body><div class="shell">'+_nav(section)+'<main class="main"><header class="top"><div><p class="muted">Закрытый локальный стенд · публикация отключена</p><h1>'+e(title)+'</h1></div><div class="actions"><a class="button secondary" href="/editorial-desk">Прежний вид</a></div></header>'
    if section=="checks":body+=checks_html(queue)
    elif section=="sources":body+=sources_html(sources,diagnostics)
    elif section=="analytics":
        from .analytics import analytics_html
        body+=analytics_html(analytics)+'<section class="card"><h2>Текущий локальный список</h2><p>Приоритет: '+str(len(desk.get("primary",[])))+' · Проверка: '+str(len(desk.get("research",[])))+'</p><p class="muted">Это показанные материалы, не знаменатель обнаружения.</p><a class="button secondary" href="/editorial-workspace-v1?section=sources">Покрытие и расходы</a></section>'
    else:
        selected=bool(params.get("id"))
        body+=_filter(params)+'<div class="panels'+(' selected-detail' if selected else '')+'"><div class="pane listpane"><div class="sectionhead"><h2>В работе редакции</h2><small class="numbers">'+str(len(visible_rows(desk,params)))+' материалов</small></div>'+_rows(desk,params)+'</div><div class="pane">'+(_detail(card,params,context,review,readiness,presentation) if selected else empty("Выберите историю","Откройте карточку, чтобы увидеть основания и следующий шаг."))+'</div></div>'
    return body+'</main></div></body></html>'


def review_html(card,review,params):
    token=review["projection"];rows=review["rows"]
    seq=max((r["seq"] for r in rows),default=0)
    out='<section class="card"><h2>Редакторские заметки</h2>'
    reversed_ids={r["payload"]["action_seq"] for r in rows if r["action"] in ("undo","split") and "action_seq" in r["payload"]}
    action_labels={"note":"Заметка","defer":"Отложено для редактора","link":"Кандидат связи","split":"Связь разделена","undo":"Действие отменено","stale_draft":"Черновик сохранён после конфликта"}
    for r in rows[-10:]:
        stale=r["projection"]!=token or r["action"]=="stale_draft" or r["seq"] in reversed_ids
        target=r["payload"].get("target_id")
        out+='<div class="fact">'+badge("superseded" if stale else "done")+' <strong>'+e(action_labels.get(r["action"],"Запись"))+'</strong><p>'+e(r["payload"].get("text",r["payload"].get("reason","")))+'</p>'+('<p class="muted">'+e(target)+'</p>' if target else '')+'</div>'
    hidden=dict(csrf=review["csrf"],id=card["event_id"],revision=card["revision"],projection=token,seq=seq)
    hidden.update({k:params[k] for k in ("q","kind","lane") if k in params})
    h=''.join('<input type="hidden" name="'+e(k)+'" value="'+e(v)+'">' for k,v in hidden.items())
    out+='<form method="post" action="/editorial-workspace-review">'+h+'<label>Заметка или причина отложения<textarea name="text" required maxlength="2000"></textarea></label><div class="row"><button name="action" value="note">Сохранить заметку</button><button name="action" value="defer" class="button secondary">Отложить</button></div></form>'
    out+='<details class="details"><summary>Связи и откат</summary><p class="muted">Связь — кандидат для проверки, не объединение дел.</p><form method="post" action="/editorial-workspace-review">'+h+'<label>Точное дело и ревизия<input name="target" placeholder="forum:123@2" required maxlength="40"></label><label>Основание<textarea name="text" maxlength="300" required></textarea></label><button name="action" value="link">Предложить связь</button></form>'
    reversible=[r for r in rows if r["action"] in ("note","defer","link") and r["seq"] not in reversed_ids]
    if reversible:
        opts=''.join('<option value="'+e(r["seq"])+'">'+e(str(r["seq"])+" · "+r["action"])+'</option>' for r in reversed(reversible[-20:]))
        out+='<form method="post" action="/editorial-workspace-review">'+h+'<label>Действие<select name="action_seq">'+opts+'</select></label><label>Причина<textarea name="text" maxlength="300" required></textarea></label><button name="action" value="undo">Отменить действие</button><button name="action" value="split" class="button secondary">Разделить связь</button></form>'
    return out+'</details></section>' 


def diagnostics_html(d):
    out='<div class="notice"><h3>Покрытие форума</h3><p class="muted">Успешные опросы источников, не полнота всех событий.</p><table class="table"><thead><tr><th>Сервер</th><th>Включено</th><th>Свежий опрос</th></tr></thead><tbody>'
    for r in d.get("coverage",[]):
        out+='<tr><td>'+e(r["server"])+'</td><td>'+e(r["enabled"])+'/'+e(r["configured"])+'</td><td>'+e(r["fresh_ok"])+'</td></tr>'
    out+='</tbody></table><h3>Очередь форума</h3>'+''.join('<p>'+e(k)+': '+e(v)+'</p>' for k,v in sorted(d.get("queue",{}).items()))
    b=d.get("budget")
    if not isinstance(b,dict) or any(type(b.get(k)) is not int for k in ("committed_micro","cap_micro","available_micro")):out+='<h3>Бюджет моделей</h3><p>Данные бюджета недоступны; не считать расход нулевым.</p>'
    else:
        def usd(v):return f"${v/1_000_000:.6f}"
        out+='<h3>Бюджет моделей, 24 часа</h3><p>Учтено '+e(usd(b["committed_micro"]))+' из '+e(usd(b["cap_micro"]))+'; доступно '+e(usd(b["available_micro"]))+'</p>'
        pending=sum(r.get("unsettled_count",0) for r in b.get("routes",{}).values() if isinstance(r,dict))
        if pending:out+='<p>Есть незавершённые резервы: '+e(pending)+'. Не повторять неопределённые вызовы.</p>'
        if b.get("blocked"):out+='<p class="warning">Лимит или резерв блокирует новые вызовы.</p>'
    return out+'</div>'


RULE_LABELS={"A01":"Заявление о блокировке","A02":"Сверка действовавшего правила","A03":"Разница оснований","A04":"Пересмотр решения","A05":"Признание ошибки","A06":"Снятие ограничения","A07":"Изменение срока","A08":"Отдельные пункты жалобы","A09":"Противоречивые сведения","A10":"Процедурный ответ","A11":"Связанное дело","A12":"Закрытая тема без установленного ответа","A13":"Связанный инцидент","A14":"Скачок жалоб","A15":"Мера в отношении сотрудника","A16":"Компенсация"}
READINESS_MISSING={"game_character_identity":"Подтвердить игровой идентификатор в этом деле","sanction_execution_unverified":"Фактическое исполнение не подтверждено","effective_rule_at_event_missing":"Нужна редакция правила на дату решения","repeat_or_exception_unknown":"Повторность или исключение неизвестны","resolve_current_source_conflict":"Сопоставить актуальные противоречащие источники","direct_reply_not_established":"Нет установленного прямого ответа","availability_of_post_unknown":"Доступность поста не проверена","same_measure_and_start_time_unverified":"Связь сроков с одной мерой и дата начала не подтверждены","future_review_deadline_unverified":"Срок проверки неизвестен","sanction_episode_and_execution_unverified":"Не подтверждена связь с мерой и её исполнение","correction_execution_unverified":"Исполнение исправления не подтверждено"}
def readiness_html(view):
    if view.get("schema")!="observed_complaint_readiness.v1" or view.get("fixture_policy_applied") is not False:return ""
    active=[r for r in view["rules"] if r["state"]!="blocked"];blocked=[r for r in view["rules"] if r["state"]=="blocked"]
    active.sort(key=lambda x:(0 if x["rule"]=="A09" and x["state"]=="conflict_review" else 1 if x["rule"]=="A12" else 2,x["rule"]))
    out='<section class="card"><h2>Проверки по делу</h2><p class="muted">Наблюдавшиеся признаки, а не установленные решения. '+str(len(active))+' направлений проверки.</p>'
    for r in active[:4]:
        out+='<div class="fact"><strong>'+e(RULE_LABELS.get(r["rule"],r["rule"]))+'</strong><p>'+e("; ".join(READINESS_MISSING.get(x,"Требуется подтверждение") for x in r["missing"]))+'</p>'
        url=r.get("target_post")
        if isinstance(url,str) and re.fullmatch(r"https://forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/post-[1-9][0-9]{0,19}",url):
            out+='<a href="'+e(url)+'" rel="noreferrer">Проверить точный пост</a>'
        out+='</div>'
    others=active[4:]+blocked
    if others:out+='<details class="details"><summary>Остальные направления ('+str(len(others))+')</summary>'+''.join('<p class="muted">'+e(RULE_LABELS.get(r["rule"],r["rule"]))+' — '+e("Нужны дополнительные сведения" if r["state"]=="blocked" else "Требуется проверка")+'</p>' for r in others)+'</details>'
    return out+'</section>'


def observed_detail(card,params,readiness=None,presentation=None):
    presentation=presentation or {}
    back=href(params,id=None,revision=None)
    out='<a class="button secondary mobile-back" href="'+e(back)+'">← Сохранить фильтры и вернуться</a><div class="detailhead">'+badge(card["state"])+'<h2>'+e(presentation.get("headline",LABEL.get(card["kind"],"История")))+'</h2><p class="muted">Только датированные, текущие наблюдения. Итог и фактическое исполнение отдельно.</p></div>'
    if card["state"]=="conflict_review":out+='<div class="warning" role="alert"><strong>Сведения противоречат друг другу.</strong><p>Общий вывод не установлен.</p></div>'
    out+='<section class="card"><h2>Главное из источников</h2>'+''.join(_fact(f) for f in card["facts"][:3])
    if len(card["facts"])>3:out+='<details class="details"><summary>Остальные сведения ('+str(len(card["facts"])-3)+')</summary>'+''.join(_fact(f) for f in card["facts"][3:])+'</details>'
    out+='</section><section class="card"><h2>Что ещё проверить</h2><ul class="mutedlist">'+''.join('<li>'+e(MISSING.get(x,x))+'</li>' for x in card["missing"])+'</ul>'
    for conflict in card["conflicts"]:out+='<p class="warning">'+e(conflict["kind"])+'</p>'
    out+='<details class="details"><summary>Хронология и источники ('+str(len(card["timeline"]))+')</summary>'+''.join('<div class="fact"><a href="'+e(x["source_url"])+'" rel="noreferrer">Точный источник</a><small> '+e(x["source_date"])+'</small></div>' for x in card["timeline"])+'</details>'
    if card.get("video_pointers"):
        out+='<details class="details"><summary>Видео — указатели для проверки</summary>'+''.join('<div class="fact"><a href="'+e(x["url"])+'" rel="noreferrer">Перейти к ролику</a><small> Содержание и независимость не проверены.</small></div>' for x in card["video_pointers"])+'</details>'
    out+='</section>'
    if readiness:
        out+='<section class="card"><h2>Направления проверки</h2>'
        for r in readiness["rules"]:
            out+='<div class="fact"><strong>'+e(r["rule"])+'</strong><p>'+e("Часть сведений есть" if r["state"]=="observed_partial" else "Нужны дополнительные доказательства")+'</p><small>'+e("; ".join(r["missing"]))+'</small></div>'
        out+='</section>'
    link=presentation.get("legacy_href")
    if link and only_safe_legacy(link):out+='<a class="button secondary" href="'+e(link)+'">Полная прежняя карточка</a>'
    return out
