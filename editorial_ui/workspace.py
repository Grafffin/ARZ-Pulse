"""P42–P47 private local workspace presentation, real snapshot or explicit unknown."""
import re
from urllib.parse import urlsplit,parse_qs,urlencode
from .tokens import CSS,e,badge,empty
from .draft_render import draft_html
from .case_public_reference_render import html as case_reference_html
from .observed_research_render import context_html as actual_context_html,plan_html

LABEL={"complaint":"Жалоба","auction":"Аукцион","official_story":"Событие","official_update":"Обновление","secondary_change":"Рынок","official_notice":"Официальный анонс"}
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
    lines=[("desk","Сегодня","/editorial-workspace-v1"),("radar","Радар","/editorial-workspace-v1?section=radar"),("checks","Проверки","/editorial-workspace-v1?section=checks"),
           ("sources","Покрытие","/editorial-workspace-v1?section=sources"),("all","Все истории","/?page=editorial"),("sourceadmin","Источники","/?page=sources"),("analytics","Аналитика","/editorial-workspace-v1?section=analytics"),("selection","Подборка","/editorial-workspace-v1?section=selection"),("investigations","Расследования","/editorial-workspace-v1?section=investigations"),("system","Система","/editorial-model-state")]
    desktop={"sources","all","sourceadmin","system","analytics","selection","investigations"}
    more_current=' aria-current="page"' if section=="sources" else ' aria-current="location"' if section in ("analytics","selection","investigations") else ''
    return '<nav class="nav" aria-label="Основная навигация"><div class="brand">ARZ <b>Pulse</b><p class="muted">Редакция</p></div>'+''.join('<a '+('class="desktop-only" ' if i in desktop else '')+('aria-current="page" ' if i==section else '')+'href="'+e(url)+'">'+e(label)+'</a>' for i,label,url in lines)+'<a class="mobile-only"'+more_current+' aria-label="Ещё: разделы редакции и источники" href="/editorial-workspace-v1?section=sources">Ещё</a></nav>'

def more_sections_html():
    """Always reachable from the four-item mobile navigation, even if source diagnostics fail."""
    entries=(
        ("Подборка","Отобранные дела и основания для проверки","/editorial-workspace-v1?section=selection"),
        ("Расследования","Локальная очередь, недостающие доказательства","/editorial-workspace-v1?section=investigations"),
        ("Аналитика","Качество, покрытие и заполнение журнала","/editorial-workspace-v1?section=analytics"),
        ("Управление источниками","Прежняя панель сбора","/?page=sources"),
        ("Все истории","Прежняя редакционная лента","/?page=editorial"),
        ("Состояние системы","Прежняя диагностика моделей","/editorial-model-state"),
    )
    return '<section class="card more-sections"><h2>Разделы редакции</h2><div class="more-grid">'+''.join('<a class="more-link" href="'+e(url)+'"><strong>'+e(title)+'</strong><small>'+e(detail)+'</small></a>' for title,detail,url in entries)+'</div></section>'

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

SECTION_LABELS={"original":"Исходное заявление","current_reply":"Текущий ответ","other_reply":"Другой ответ","opening":"Условия","result":"Итог из источника","date":"Дата доступности","changes":"Изменения","announced_start_date":"Заявленное начало","announced_end_date":"Заявленное окончание","bonus_rule":"Условия бонуса","channel_promo_teaser_level":"Анонс промокода","promo_code_issued":"Сообщение о выдаче","reward_vehicle_mentioned":"Упомянутая награда"}
def _fact(f):
    return '<div class="fact"><small>'+e(SECTION_LABELS.get(f["section"],"Наблюдение"))+'</small><p>'+e(f["attributed_text"])+'</p><a href="'+e(f["source_url"])+'" rel="noreferrer">Точный пост</a> <small>'+e(f["source_date"])+'</small></div>'

def _detail(card,params,context=None,review=None,readiness=None,presentation=None,draft=None,draft_error=None,observed_context=None,research_plan=None,plan_error=None,queue_action=None,case_public_references=None):
    if not card:
        if draft_error=="source_conflict":
            return '<a class="button secondary" href="'+e(href(params,id=None,revision=None,entry=None))+'">Вернуться к списку</a>'+draft_html(None,draft_error)
        return empty("Дело недоступно или изменилось","Вернитесь в список и откройте текущую версию.",href(params,id=None,revision=None,entry=None),"Вернуться")
    if card.get("schema")=="observed_research_card.v1":return observed_detail(card,params,readiness,presentation,draft,draft_error,observed_context,research_plan,plan_error,review,queue_action,case_public_references)
    back=href(params,id=None,revision=None,entry=None)
    critical=card["state"]=="conflict_review"
    text='<a class="button secondary mobile-back" href="'+e(back)+'">← Сохранить фильтры и вернуться</a><div class="detailhead">'+badge(card["state"])+'<h2>'+e(card["headline"])+'</h2><p class="muted">Причина интереса: '+e("Ответ с контекстом" if card.get("why_interesting") else "Проверка текущих свидетельств")+'</p></div>'
    if critical:text+='<div class="warning" role="alert"><strong>Сведения расходятся.</strong><p>Общий приговор не установлен. Требуется сверка.</p></div>'
    text+='<div class="notice"><strong>Следующее действие</strong><p>'+e(ACTIONS.get(card["next_check"],"Проверить данные"))+'</p><a class="button secondary" href="'+e(card["source_url"])+'" rel="noreferrer">Исходная тема</a></div>'
    text+='<section class="card"><h2>Главное из источников</h2>'+(''.join(_fact(f) for f in card["facts"][:3]) or empty("Нет извлечённых фактов","Сведения ещё не подтверждены."))
    if len(card["facts"])>3:text+='<details class="details"><summary>Остальные сведения ('+str(len(card["facts"])-3)+')</summary>'+''.join(_fact(f) for f in card["facts"][3:])+'</details>'
    text+='</section><section class="card"><h2>Что ещё проверить</h2><ul class="mutedlist">'+''.join('<li>'+e(MISSING.get(x,"Нужна дополнительная проверка"))+'</li>' for x in card["missing"])+'</ul>'
    for check in card["review_checks"]:
        text+='<p class="warning">'+e(MISSING.get(check["reason"],"Необходимо сопоставить противоречащие сведения"))+'</p>'+''.join('<p><a href="'+e(u)+'" rel="noreferrer">Свидетельство конфликта</a></p>' for u in check["source_urls"])
    text+='<details class="details"><summary>Хронология и источники ('+str(len(card["sources"]))+')</summary>'+''.join('<div class="fact"><a href="'+e(s["url"])+'" rel="noreferrer">Пост · '+e(s["role"])+'</a><small> '+e(s["source_date"])+'</small></div>' for s in card["sources"])+'</details>'
    if card.get("change"):
        from .reply_change_render import history_html
        text+=history_html(card)
    if card.get("followup"):
        from .reply_change_render import selected_followup_html
        text+=selected_followup_html(card)
    text+='</section>'
    text+=draft_html(draft,draft_error)+actual_context_html(observed_context)+case_reference_html(case_public_references)+plan_html(research_plan,plan_error)
    if queue_action:
        from .investigations import action_html
        text+=action_html(queue_action)
    if readiness is not None:text+=readiness_html(readiness,card)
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

def render(desk,params,*,card=None,context=None,queue=None,sources=None,review=None,diagnostics=None,analytics=None,readiness=None,presentation=None,intake=None,forum_worklist=None,draft=None,draft_error=None,observed_context=None,research_plan=None,plan_error=None,selection=None,investigations=None,queue_action=None,queue_csrf=None,observed_analytics=None,case_public_references=None,owner_mode=False):
    section=params.get("section","desk")
    title={"desk":"Сегодня","checks":"Проверки","sources":"Покрытие и сбор","analytics":"Качество и аналитика","radar":"Радар · ранние сигналы","selection":"Подборка для проверки","investigations":"Расследования"}[section]
    body='<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ARZ Pulse · '+e(title)+'</title><style>'+CSS+'</style></head><body><div class="shell">'+_nav(section)+'<main class="main"><header class="top"><div><p class="muted">Закрытый локальный стенд · публикация отключена</p><h1>'+e(title)+'</h1></div><div class="actions"><a class="button secondary" href="/editorial-workspace-v1?section=selection">Сравнить подборку</a><a class="button secondary" href="/editorial-desk">Прежний вид</a></div></header>'
    if owner_mode:
        body=body.replace("Закрытый локальный стенд · публикация отключена","Редакционная панель 0.14.0 · рабочие данные · только чтение")
        body=body.replace('<a class="button secondary" href="/editorial-desk">Прежний вид</a>','<a class="button secondary" href="/?page=feed">Прежняя админка</a>')
    if section=="investigations":
        from .investigations import html as investigations_html
        body+=investigations_html(investigations,queue_csrf)
    elif section=="selection":
        from .selection_render import selection_html
        body+=selection_html(selection)
    elif section=="radar":
        from .radar_render import radar_html
        body+=radar_html(intake)
    elif section=="checks":
        from .forum_worklist_render import html as forum_worklist_html
        body+=forum_worklist_html(forum_worklist)+checks_html(queue)+'<a class="button secondary" href="/editorial-workspace-v1?section=investigations">Локальная очередь расследований</a>'
    elif section=="sources":body+=more_sections_html()+sources_html(sources,diagnostics)
    elif section=="analytics":
        from .analytics import analytics_html
        from .observed_analytics import html as observed_analytics_html
        body+=observed_analytics_html(observed_analytics)+analytics_html(analytics)
    else:
        selected=bool(params.get("id"))
        body+=_filter(params)+'<div class="panels'+(' selected-detail' if selected else '')+'"><div class="pane listpane"><div class="sectionhead"><h2>В работе редакции</h2><small class="numbers">'+str(len(visible_rows(desk,params)))+' материалов</small></div>'+_rows(desk,params)+'</div><div class="pane">'+(_detail(card,params,context,review,readiness,presentation,draft,draft_error,observed_context,research_plan,plan_error,queue_action,case_public_references) if selected else empty("Выберите историю","Откройте карточку, чтобы увидеть основания и следующий шаг."))+'</div></div>'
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
        link_extra=""
        if target:
            state=review.get("link_states",{}).get(r["seq"],{});status=state.get("state","target_unavailable")
            stale=stale or status!="current_candidate"
            labels={"current_candidate":"Обе версии актуальны; связь не доказана","reversed":"Кандидат отозван","origin_changed":"Исходное дело изменилось","target_unavailable":"Связанное дело сейчас недоступно","target_changed":"Связанное дело изменилось"}
            link_extra='<p class="muted">'+e(target)+' · '+e(labels.get(status,"Нужна повторная проверка"))+'</p>'
            if status=="current_candidate":
                link_extra+='<a href="'+e(href({},id=state["key"],revision=state["revision"],entry="radar"))+'">Открыть актуальное дело</a>'
        out+='<div class="fact">'+badge("superseded" if stale else "unknown" if target else "done")+' <strong>'+e(action_labels.get(r["action"],"Запись"))+'</strong><p>'+e(r["payload"].get("text",r["payload"].get("reason","")))+'</p>'+link_extra+'</div>'

    case_id=card["event_id"] if "event_id" in card else ("story:"+card["key"] if card.get("kind")=="official_story" else card["key"])
    hidden=dict(csrf=review["csrf"],id=case_id,revision=card["revision"],projection=token,seq=seq)
    hidden.update({k:params[k] for k in ("q","kind","lane","entry") if k in params})
    h=''.join('<input type="hidden" name="'+e(k)+'" value="'+e(v)+'">' for k,v in hidden.items())
    out+='<form method="post" action="/editorial-workspace-review">'+h+'<label>Заметка или причина отложения<textarea name="text" required maxlength="2000"></textarea></label><div class="row"><button name="action" value="note">Сохранить заметку</button><button name="action" value="defer" class="button secondary">Отложить</button></div></form>'
    out+='<details class="details"><summary>Связи и откат</summary><p class="muted">Связь — кандидат для проверки, не объединение дел.</p><form method="post" action="/editorial-workspace-review">'+h+'<label>Точное дело и ревизия<input name="target" placeholder="forum:123@2" required maxlength="128"></label><label>Основание<textarea name="text" maxlength="300" required></textarea></label><button name="action" value="link">Предложить связь</button></form>'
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
RULE_LABELS.update({"C01":"Условия аукциона","C02":"Время до закрытия","C03":"Динамика ставок","C04":"Объявленные итоги","C05":"Переторжка и отмена","C06":"Сравнение с аналогичными торгами","C07":"Максимум за период","C08":"Связанные лоты","C09":"Освобождение объектов","C10":"Альтернативная валюта","C11":"Процедурная апелляция","C12":"Передача имущества",
"F01":"Тизер","F02":"Дорожная карта и сроки","F03":"Анонс или старт ивента","F04":"Условия участия","F05":"Изменения обновления","F06":"Сравнение версий","F07":"Аналог другого проекта","F08":"Подарок или промокод","F09":"Изменение сроков","F10":"Сверка с наблюдениями","F11":"Заявленное исправление и проверка результата","F12":"Сезонный прогресс","F13":"Окончание акции","F14":"Ответы разработчиков"})
READINESS_MISSING.update({
"lot_object_id_unverified":"Нет подтверждённого ID игрового лота","round_unverified":"Не установлен раунд торгов","authority_unverified":"Нужны полномочия автора на дату сообщения","in_game_address_unverified":"Адрес объекта не подтверждён","schedule_timezone_unverified":"Не установлен точный часовой пояс","eligibility_unverified":"Условия участия неизвестны","rarity_unverified":"Редкость объекта не установлена","opening_statement_missing":"Нет исходных условий","deadline_unverified":"Точная дата закрытия не установлена","last_extension_unverified":"Не проверено продление","sequential_valid_bid_timestamps_missing":"Нет последовательности проверенных ставок","winner_game_id_unverified":"Игровой ID победителя неизвестен","ownership_not_inferred":"Передача собственности не подтверждена","explicit_result_incomplete":"Неполный текст итогов","currency_type_unspecified":"Тип валюты неизвестен","explicit_prior_round_or_cancellation_missing":"Нет связанного раунда или акта отмены","verified_comparable_final_results_missing":"Нет сопоставимых подтверждённых итогов","bounded_period_unknown":"Границы выборки неизвестны","exact_case_relation_to_distinct_lots_missing":"Нет точной связи с отдельными лотами","explicit_return_acts_missing":"Нет актов возврата","current_and_previous_property_states_missing":"Нет двух сопоставимых состояний имущества","currency_terms_and_round_unverified":"Условия альтернативной валюты и раунд не подтверждены","exact_bid_time_and_procedure_decision_missing":"Нужны точное время ставки и решение по процедуре","explicit_asset_transfer_act_missing":"Нет прямого акта передачи",
"developer_role_unverified":"Полномочия автора не подтверждены","media_observation_unverified":"Содержание медиа не проверено","roadmap_milestone_identity_unknown":"Не установлены конкретные этапы дорожной карты","exact_deadline_timezone_unverified":"Не указаны точное время и часовой пояс","actual_event_execution_unverified":"Фактический запуск не подтверждён","exact_scope_unverified":"Точная область действия неизвестна","joint_eligibility_conditions_unverified":"Совместное выполнение условий не проверено","patchnote_individual_change_records_unavailable":"Нет отдельных утверждений патчноута","comparable_mechanic_versions_missing":"Нет сопоставимых версий механики","exact_cross_project_statement_missing":"Нет прямого заявления о связи проектов","promo_validity_platform_limit_unknown":"Срок, платформа и лимит не установлены","official_redemption_method_unknown":"Не указан точный официальный способ получения","explicit_deadline_revision_missing":"Нет прямого изменения даты","independent_matching_observations_missing":"Нет независимых сопоставимых наблюдений","versioned_patch_and_result_missing":"Нужны версия патча и результат проверки","season_points_limits_and_end_missing":"Не установлены очки, лимиты и срок","eligibility_and_no_extension_unverified":"Не подтверждены условия и отсутствие продления","full_question_answer_and_authorized_media_pointer_missing":"Нет полного вопроса, ответа и проверяемой записи","publication_date_unknown":"Дата публикации неизвестна","original_article_not_independently_checked":"Полная статья отдельно не проверена","execution_not_verified":"Фактическое внедрение не подтверждено"})
READINESS_MISSING.update({"stated_deadline_not_final":"Время из первого поста не подтверждено как окончательное","stated_object_not_independently_verified":"ID объекта указан автором, но отдельно не сверялся","stated_round_not_independently_verified":"Номер раунда указан автором, но отдельно не сверялся"})
RULE_LABELS.update({"K01":"Последующее наблюдение старого дела","K08":"Изменение заявления в первоисточнике"})
READINESS_MISSING.update({"quiet_period_not_verified":"Перерыв между наблюдениями не доказывает отсутствие событий","new_game_fact_not_verified":"Новый игровой факт не подтверждён","no_comparable_long_gap_statement_change":"Нет сопоставимого изменения после длительного интервала наблюдений","explicit_correction_relation_missing":"Прямое исправление исходного тезиса не установлено","authority_and_execution_unverified":"Полномочия и фактическое исполнение не подтверждены","no_comparable_new_typed_statement":"Нет сопоставимой новой формулировки"})
MISSING.update(READINESS_MISSING)
MISSING.update({"bounded_outline_not_exhaustive":"Показаны только извлечённые сведения","server_scope_not_independently_verified":"Сервер указан источником; независимой сверки нет","same_post_not_independent":"Два представления одного поста не являются двумя источниками","independent_confirmation_missing":"Нет независимого подтверждения","conflicting_outcomes":"Расходятся формулировки итогов","opening_terms_missing":"Условия торгов не извлечены","video_cache_not_attached":"Связанные видео ещё не проверены","original_specific_context_missing":"Не хватает исходного контекста","explicit_disposition_missing":"Нет однозначной формулировки решения"})
def readiness_html(view,card=None):
    if view.get("schema") not in ("observed_complaint_readiness.v1","observed_rule_readiness.v1") or view.get("fixture_policy_applied") is not False:return ""
    active=[r for r in view["rules"] if r["state"]!="blocked"];blocked=[r for r in view["rules"] if r["state"]=="blocked"]
    active.sort(key=lambda x:(0 if x["rule"]=="A09" and x["state"]=="conflict_review" else 1 if x["rule"]=="A12" else 2,x["rule"]))
    # Exact fact refs only, no generated or third-party search link.
    facts={f["ref"]:f for f in (card or {}).get("facts",[]) if isinstance(f.get("ref"),str)}
    def detail(r):
        out='<div class="fact"><strong>'+e(RULE_LABELS.get(r["rule"],r["rule"]))+'</strong><p>'+e("; ".join(dict.fromkeys(READINESS_MISSING.get(x,"Требуется дополнительное доказательство") for x in r["missing"])))+'</p>'
        links=sorted({facts[q]["source_url"] for q in r.get("evidence_refs",[]) if q in facts})
        for url in links[:3]:
            if re.fullmatch(r"https://(?:forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/post-[1-9][0-9]{0,19}|chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+|t\.me/arizona_rpcom/[1-9][0-9]{0,9})",url):
                out+='<a href="'+e(url)+'" rel="noreferrer">Свидетельство</a> '
        url=r.get("target_post")
        if isinstance(url,str) and re.fullmatch(r"https://forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/post-[1-9][0-9]{0,19}",url):
            out+='<a href="'+e(url)+'" rel="noreferrer">Проверить точный пост</a>'
        return out+'</div>'
    out='<section class="card"><h2>Проверки по делу</h2><p class="muted">Наблюдавшиеся признаки, а не установленные решения. '+str(len(active))+' направлений проверки; '+str(len(blocked))+' без достаточных сведений.</p>'
    out+=''.join(detail(r) for r in active[:4])
    others=active[4:]+blocked
    if others:out+='<details class="details"><summary>Остальные направления ('+str(len(others))+')</summary>'+''.join(detail(r) for r in others)+'</details>'
    return out+'</section>'


MISSING.update({"notice_g01_independent_proof_missing":"Нужна независимая сверка сведений об автомобиле","notice_i01_independent_proof_missing":"Нужна независимая сверка условий акции","notice_missing_specification":"Не указана комплектация","notice_missing_availability":"Не указана доступность","notice_missing_acquisition":"Не указан способ получения","notice_missing_scope":"Не указан сервер","notice_missing_responsible_authority":"Не указан ответственный","notice_missing_deadline":"Не указан срок","notice_missing_eligibility":"Не указаны условия","notice_missing_application_form":"Не указана форма заявки"})
MISSING.update({"notice_explicit_correction_review":"Явное связанное уточнение, действующая формулировка не проверена.",
"notice_corrections_disagree":"Несколько уточнений расходятся; ни одно не выбрано как действующее.",
"notice_correction_unresolved":"Точная ссылка на уточнение, сопоставление недоступно.",
"notice_correction_authority_and_execution_unverified":"Не подтверждены полномочия и фактическое исполнение уточнения.",
"notice_correction_scan_limited":"Более старые анонсы могут иметь уточнения за границей локальной выборки."})
READINESS_MISSING.update({"notice_correction_authority_and_execution_unverified":MISSING["notice_correction_authority_and_execution_unverified"],
"notice_correction_scan_limited":MISSING["notice_correction_scan_limited"]})
MISSING["patch_selection_unavailable"]="Метаданные отбора фрагментов патчноута недоступны"
MISSING["patch_fix_review_unavailable"]="Метаданные заявленных исправлений недоступны"
READINESS_MISSING["prior_patch_version_missing"]="Предыдущая версия исправления не указана"
SECTION_LABELS["patch_selection"]="Дополнительный приоритетный фрагмент"
SECTION_LABELS.update({"notice_announcement":"Исходный анонс","notice_correction_pointer":"Неразобранное точное уточнение"})
ITEM_NOTICE_MISSING={
    "notice_g03_independent_proof_missing":"Нужна независимая сверка изменения предмета",
    "notice_missing_version_pair":"Не указаны обе версии",
    "notice_missing_property_change":"Не указано сопоставимое свойство",
    "notice_missing_activation":"Не указана активация",
    "notice_missing_restriction":"Не указано ограничение",
    "item_comparable_versioned_observations_missing":"Нужны два сравнимых описания или наблюдения с точными версиями",
    "item_practical_result_unverified":"Практический результат не проверен",
    "item_independent_implementation_missing":"Два текста не подтверждают фактическое изменение в игре",
    "item_description_disagreement_unresolved":"Указанные описания расходятся с заявлением об изменении; нужна сверка",
}
MISSING.update(ITEM_NOTICE_MISSING)
READINESS_MISSING.update(ITEM_NOTICE_MISSING)
RULE_LABELS["G03"]="Изменение свойства предмета"
RULE_LABELS["G04"]="Список возможных наград"
FIX_MISSING={"notice_f11_independent_proof_missing":"Нужна независимая проверка исправления",
"notice_missing_fix_versions":"Не указана пара версий",
"notice_missing_fix_scenario":"Не указан сценарий",
"notice_missing_fix_problem":"Не указана ошибка",
"fix_implementation_unverified":"Фактическое внедрение не подтверждено",
"fix_independent_test_missing":"Нет независимого проверенного теста",
"fix_test_scope_unresolved":"Условия связанного отчёта не сопоставлены",
"fix_test_scan_limited":"Охват связанных отчётов ограничен",
"fix_reported_reproduction_unresolved":"В сопоставимом по формулировке отчёте сообщено о воспроизведении ошибки"}
MISSING.update(FIX_MISSING);READINESS_MISSING.update(FIX_MISSING)
READINESS_MISSING.update({"f10_independent_matching_observations_missing":"Нужны независимые сопоставимые наблюдения","f10_actual_state_unverified":"Фактическое состояние игры не проверено","f10_scope_unverified":"Применимость заявленных условий ещё не подтверждена"})

from .notice_ranking import NAMES as RANK_FIELDS
SECTION_LABELS.update({"notice_"+k:v for k,v in RANK_FIELDS.items()})
READINESS_MISSING.update({"notice_missing_"+k:"Не указано: "+v for k,v in RANK_FIELDS.items()})
READINESS_MISSING["notice_g05_independent_proof_missing"]="Нужны независимые данные об игровом рейтинге"
MISSING.update({"notice_missing_"+k:"Не указано: "+v for k,v in RANK_FIELDS.items()})
MISSING["notice_g05_independent_proof_missing"]="Нужны независимые данные об игровом рейтинге"
from .notice_speed import NAMES as SPEED_FIELDS
SECTION_LABELS.update({"notice_"+k:v for k,v in SPEED_FIELDS.items()})
READINESS_MISSING.update({"notice_missing_"+k:"Не указано: "+v for k,v in SPEED_FIELDS.items()})
READINESS_MISSING["notice_g02_independent_proof_missing"]="Нужны независимые сопоставимые замеры и прежний рекорд"
SPEED_REPORT_MISSING={"speed_actual_record_unverified":"Фактический рекорд не подтверждён","speed_independent_repeats_missing":"Нужны независимые повторы","speed_comparable_reports_missing":"Нет сопоставимых связанных сообщений","speed_report_scope_unresolved":"Условия связанного отчёта не сопоставлены","speed_report_scan_limited":"Охват связанных отчётов ограничен","speed_higher_report_requires_review":"Сообщён более высокий максимум; нужно проверить условия и показания"}
MISSING.update(SPEED_REPORT_MISSING);READINESS_MISSING.update(SPEED_REPORT_MISSING)
SECTION_LABELS.update({"notice_speed_report":"Заявленные повторные замеры","notice_speed_report_pointer":"Точный указатель на замеры"})
MISSING.update({"notice_missing_"+k:"Не указано: "+v for k,v in SPEED_FIELDS.items()})
MISSING["notice_g02_independent_proof_missing"]="Нужны независимые сопоставимые замеры и прежний рекорд"
from .notice_season import NAMES as SEASON_FIELDS
SECTION_LABELS.update({"notice_"+k:v for k,v in SEASON_FIELDS.items()})
READINESS_MISSING.update({"notice_missing_"+k:"Не указано: "+v for k,v in SEASON_FIELDS.items()})
READINESS_MISSING["notice_f12_independent_proof_missing"]="Нужна независимая сверка условий сезона"
MISSING.update({"notice_missing_"+k:"Не указано: "+v for k,v in SEASON_FIELDS.items()})
MISSING["notice_f12_independent_proof_missing"]="Нужна независимая сверка условий сезона"
SECTION_LABELS.update({"notice_fix_versions":"Заявленные версии исправления","notice_fix_scenario":"Сценарий","notice_fix_problem":"Описанная ошибка","notice_fix_test":"Сообщение о проверке","notice_fix_test_pointer":"Указатель на отчёт о проверке"})

REWARD_MISSING={"notice_g04_independent_proof_missing":"Нужна независимая сверка списка",
 "notice_missing_reward_container_id":"Не указан точный игровой ID кейса или события",
 "notice_missing_reward_version":"Не указана версия списка",
 "notice_missing_reward_list":"Не указан список возможных наград",
 "reward_list_implementation_unverified":"Доступность наград в игре не подтверждена",
 "reward_observation_missing":"Не установлены сопоставимые наблюдения выпадения",
 "reward_denominator_unverified":"Нет подтверждённого знаменателя, вероятность неизвестна",
 "reward_observation_independent_verification_missing":"Есть сообщения о наградах, но получение не подтверждено",
 "reward_list_relation_unresolved":"Не установлено точное соответствие сообщения списку",
 "reward_report_scan_limited":"Охват сообщений о наградах ограничен",
 "reward_report_disagreement_unresolved":"Сообщения об одном игровом результате расходятся",
 "reward_report_disagreement":"Разные заявленные награды для одного игрового результата"}
MISSING.update(REWARD_MISSING);READINESS_MISSING.update(REWARD_MISSING)
SECTION_LABELS.update({"notice_reward_container_id":"ID игрового кейса или события","notice_reward_version":"Заявленная версия списка","notice_reward_list":"Заявленные возможные награды","notice_correction_reward_list":"Уточнение списка возможных наград","notice_reward_observation":"Сообщение о награде","notice_reward_observation_pointer":"Указатель на сообщение о награде"})

MISSING.update({"item_same_version_independent_observations_missing":"Нужны независимые сравнимые наблюдения в той же версии","item_official_comment_missing":"Не найден официальный комментарий к расхождению","item_unannounced_status_unknown":"Не установлено, было ли изменение анонсировано"})
READINESS_MISSING.update({k:MISSING[k] for k in ("item_same_version_independent_observations_missing","item_official_comment_missing","item_unannounced_status_unknown")})

SECTION_LABELS.update({"notice_version_pair":"Заявленные версии","notice_property_change":"Заявленное изменение свойства","notice_activation":"Условия активации","notice_restriction":"Ограничение","notice_correction_property_change":"Связанное уточнение свойства","notice_item_id":"Указанный ID игрового предмета","notice_description_links":"Точные описания до и после","notice_item_description_before":"Сохранённое описание до","notice_item_description_after":"Сохранённое описание после"})

def notice_correction_html(card):
    from cases.brief.official_notice import FIELD_NAMES,field_value
    review=card.get("notice_correction_review")
    if not review or review.get("schema")!="notice_correction_review.v1":return ""
    if not review["rows"] and not review["unresolved"] and not review["scan_limited"]:return ""
    out='<section class="card"><h2>Уточнения к этому анонсу</h2><p class="warning">Черновик скрыт до проверки действующих условий. Исходная формулировка сохранена как историческое заявление, уточнения не считаются подтверждённым исполнением.</p>'
    if review["scan_limited"]:out+='<p>Граница наблюдения: не все последующие сохранённые посты вошли в проверку.</p>'
    for row in review["rows"]:
        out+='<div class="fact"><div class="row"><strong>Явное уточнение</strong><small>Ревизия '+e(row["current_revision"])+'</small></div>'
        for field in row["changed_fields"]:
            key=field["field"]
            out+='<p>'+e(FIELD_NAMES[key])+': <span class="muted">прежнее заявление — '+e(field_value(key,field["previous_value"]))+'</span><br>Связанное уточнение — '+e(field_value(key,field["current_value"]))+'</p>'
        out+='<a href="'+e(row["old_url"])+'" rel="noreferrer">Исходная публикация</a> · <a href="'+e(row["current_url"])+'" rel="noreferrer">Точное уточнение</a></div>'
    for row in review["unresolved"]:
        if row.get("via"):
            out+='<div class="fact"><p>Уточнение к уже связанному уточнению. Новые значения не присвоены; необходима сверка цепочки.</p><a href="'+e(row["via"]["url"])+'" rel="noreferrer">Промежуточный пост</a> · <a href="'+e(row["current_url"])+'" rel="noreferrer">Следующий пост</a></div>'
        else:out+='<div class="fact"><p>Точная ссылка на уточнение, сопоставимые сведения недоступны.</p><a href="'+e(row["current_url"])+'" rel="noreferrer">Проверить публикацию</a></div>'
    return out+'</section>'

def item_description_html(card):
    review=card.get("notice_item_description_review")
    if not review:return ""
    state=review["state"]
    labels={
       "missing_exact_id_or_links":"Не указаны точный игровой ID и обе прямые ссылки на описания.",
       "missing_comparison_conditions":"Не хватает двух версий, активации или ограничения.",
       "description_not_retained":"Одно из описаний ещё не сохранено локально.",
       "description_unavailable_or_stale":"Описание недоступно, устарело или его актуальная ревизия не установлена.",
       "description_shape_unsupported":"Точная ссылка есть, но структура описания не пригодна для сопоставления.",
       "description_chronology_unestablished":"Не установлены сопоставимые редакции на дату утверждения.",
       "description_scope_mismatch":"Различается игровой ID, название или сервер.",
       "description_version_mismatch":"Версии указанных описаний не совпадают с заявленными.",
       "description_property_mismatch":"Указаны разные свойства.",
       "description_conditions_mismatch":"Активация или ограничения несопоставимы.",
       "paired_statements_agree":"Два сравнимых описания согласуются с заявленными числами.",
       "description_values_disagree":"Два сравнимых описания расходятся с заявленными числами.",
    }
    out='<section class="card"><h3>Сравнение двух описаний</h3><p class="'+("warning" if state=="description_values_disagree" else "notice")+'">'+e(labels.get(state,"Сверка недоступна"))+'</p><p class="muted">Оба текста принадлежат одному публичному источнику. Это не независимая проверка и не наблюдение эффекта в игре.</p>'
    from .notice_item_descriptions import measurement_value
    for row in review["observations"]:
        label="До" if row["role"]=="before" else "После"
        out+='<div class="fact"><strong>'+e(label)+' · '+e(row["version"])+'</strong><p>'+e(measurement_value(row["property"]))+'</p><a href="'+e(row["url"])+'" rel="noreferrer">Точное описание</a> · ревизия '+e(row["revision"])+'</div>'
    if not review["observations"]:
        from .notice_item_change import parse_field
        for fact in card["facts"]:
            if fact["section"]!="notice_description_links":continue
            prefix="В публикации указано: точные описания до и после — "
            if not fact["attributed_text"].startswith(prefix):continue
            parsed=parse_field("Описания: "+fact["attributed_text"][len(prefix):-1])
            if parsed and parsed[0]=="description_links":
                for role,label in (("before","Указанное описание до"),("after","Указанное описание после")):
                    out+='<a href="'+e(parsed[1][role])+'" rel="noreferrer">'+e(label)+'</a> · '
    return out+'</section>'

def patch_change_html(card):
    review=card.get("patch_change_review")
    if not review:return ""
    out='<section class="card"><div class="row"><h3>Приоритеты проверки патчноута</h3>'+badge("research_only")+'</div><p>Выбрано '+e(len(review["selected"]))+' из '+e(review["candidate_count"])+' сохранённых пригодных фрагментов карточки. Это не число всех изменений полной статьи.</p>'
    out+='<p class="muted">Сначала разные полезные темы, затем оставшиеся фрагменты. Числа не присваиваются отдельным объектам, последствия и фактическое внедрение не подтверждены.</p>'
    if review["invalid_claim_count"] or review["duplicate_claim_count"] or review["retained_limit_reached"]:
        out+='<p class="notice">Ограничение выборки: некорректных '+e(review["invalid_claim_count"])+', точных повторов '+e(review["duplicate_claim_count"])+'. Полнота неизвестна.</p>'
    by={r["source_hash"]:r for r in review["candidate_rows"]};facts={f["ref"]:f for f in card["facts"]}
    titles={"economy":"Экономика","gameplay":"Игровые механики","service":"Работа сервиса и правила","content":"Контент"}
    for i,x in enumerate(review["selected"],1):
        f=facts[x["evidence_ref"]];r=by[x["source_hash"]]
        out+='<div class="fact"><div class="row"><strong>'+e(str(i)+". "+titles[x["focus"]])+'</strong><small>Проверить</small></div><p>'+e(f["attributed_text"])+'</p><p class="muted">'+e(x["question"])+'</p><a href="'+e(f["source_url"])+'" rel="noreferrer">Точная карточка источника</a><details class="details"><summary>Опора на фрагмент</summary><small>Ревизия '+e(review["source"]["revision"])+' · позиции '+e(r["offset"][0])+'–'+e(r["offset"][1])+' · SHA '+e(r["source_hash"][:12])+'</small></details></div>'
    if not review["selected"]:out+='<p class="muted">Пригодных фрагментов для подборки нет.</p>'
    return out+'</section>'

def reward_report_html(card):
    review=card.get("notice_reward_review")
    if not review:return ""
    from .notice_rewards import field_value
    out='<section class="card"><h3>Отдельные сообщения о наградах</h3><p class="muted">Сообщений: '+e(len(review["rows"]))+' · указанных игровых результатов: '+e(review["reported_result_id_count"])+'. Публичных каналов с отдельными отчётами: '+e(review["public_channel_count"])+'. Это не подтверждённая независимость. Получение не подтверждено. Знаменатель и вероятность неизвестны.</p>'
    rel={"listed_id_and_name":"Совпадение ID и названия со списком","same_name_id_unknown":"Совпадает название, ID в списке не указан","listed_id_name_differs":"ID совпадает, название различается","not_in_retained_list":"Нет точного совпадения в сохранённом списке"}
    if review["state"]=="conflicting_reports":out+='<p class="warning">Сообщения об одном указанном игровом результате расходятся. Черновик скрыт до сверки.</p>'
    if review["scan_limited"]:out+='<p class="notice">Охват связанных сообщений ограничен.</p>'
    for g in review["groups"]:
        out+='<div class="fact"><strong>Указанный игровой результат №'+e(g["result_id"])+'</strong><p class="muted">'+e(g["report_count"])+' сообщения; это не подтверждение отдельных получений.</p>'
        for r in review["rows"]:
            if r["result_id"]!=g["result_id"]:continue
            out+='<p>Заявлена '+e(field_value("reward_list",[r["reward"]]))+' · '+e(rel[r["list_relation"]])+'</p><small>'+e("Публичный канал, независимость неизвестна" if r["source_class"]=="public_channel_report" else "Тот же официальный источник")+'</small> <a href="'+e(r["url"])+'" rel="noreferrer">Точный отчёт</a> · ревизия '+e(r["revision"])
        out+='</div>'
    for r in review["unresolved"]:
        out+='<div class="fact"><p>Точный указатель, сопоставимость не установлена.</p><a href="'+e(r["url"])+'" rel="noreferrer">Проверить сообщение</a></div>'
    return out+'</section>'

def patch_fix_html(card):
    review=card.get("patch_fix_review")
    if not review:return ""
    out='<section class="card"><h3>Заявленные исправления · результат не проверен</h3><p class="muted">Из '+e(review["candidate_fix_count"])+' сохранённых фрагментов с формулировкой исправления выделено '+e(len(review["selected"]))+'. Ни патчноут, ни заголовок не подтверждают фактическое внедрение.</p>'
    version=review["version_claim"]
    if version:out+='<p class="notice">Версия из заголовка: '+e((version["before"]+" → " if version["before"] else "")+version["after"])+'. '+e("Предыдущая версия не указана." if version["before"] is None else "Совместимость и результат не проверены.")+'</p>'
    else:out+='<p class="notice">Точная версия в известном заголовке не указана.</p>'
    facts={f["ref"]:f for f in card["facts"]}
    for x in review["selected"]:
        f=facts[x["evidence_ref"]]
        out+='<div class="fact"><p>'+e(f["attributed_text"])+'</p><a href="'+e(f["source_url"])+'" rel="noreferrer">Точная карточка</a></div>'
    return out+'</section>'

def notice_fix_test_html(card):
    review=card["notice_fix_review"]
    out='<section class="card"><h3>Отчёты о проверке исправления</h3><p class="muted">Это заявления источников, а не наблюдения системы. Не объединяем попытки разных отчётов и не утверждаем исправление или дефект.</p>'
    if review["state"]=="reported_reproduction_after_fix_claim":out+='<p class="warning">При заявленной исправленной версии и том же описанном сценарии сообщено о воспроизведении ошибки. Итог требует проверки; черновик скрыт.</p>'
    if review["scan_limited"]:out+='<p class="notice">Охват отчётов ограничен.</p>'
    if not review["rows"]:out+='<p>Сопоставимых сообщений о тестах пока нет.</p>'
    for r in review["rows"]:
        out+='<div class="fact"><strong>'+e("Сообщено о воспроизведении" if r["failures"] else "Сообщено, что ошибка не воспроизвелась")+'</strong><p>Версия '+e(r["version"])+' · попыток '+e(r["attempts"])+' · воспроизведений '+e(r["failures"])+' (заявлено)</p><p class="muted">'+e("Публичный канал, независимость неизвестна" if r["source_class"]=="public_channel_report" else "Тот же официальный источник")+'</p><a href="'+e(r["url"])+'" rel="noreferrer">Точный отчёт</a></div>'
    for r in review["unresolved"]:out+='<div class="fact"><p>Точный указатель, условия несопоставимы или неизвестны.</p><a href="'+e(r["url"])+'" rel="noreferrer">Проверить отчёт</a></div>'
    return out+'</section>'

def statement_discrepancy_html(card):
    kinds={"item_description_comparison_disagrees","fix_reported_reproduction_unresolved"}
    refs={r for x in card.get("conflicts",[]) if x["kind"] in kinds for r in x["refs"]}
    if not refs:return ""
    left=[f for f in card["facts"] if f["ref"] in refs and not f["section"].startswith(("notice_item_description_","notice_fix_test"))]
    right=[f for f in card["facts"] if f["ref"] in refs and f["section"].startswith(("notice_item_description_","notice_fix_test"))]
    if not left or not right:return ""
    out='<section class="card"><h3>Сопоставление заявленных сведений · F10</h3><p class="warning">Различие требует проверки. Независимость, применимость и фактическое состояние игры не установлены.</p><div class="more-grid"><div><strong>Что заявлено</strong>'
    out+=''.join(_fact(f) for f in left)
    out+='</div><div><strong>Что сообщено в сопоставимых текстах</strong>'+''.join(_fact(f) for f in right)+'</div></div><p class="muted">Открытый вопрос: воспроизводится ли расхождение в той же версии и при тех же игровых условиях?</p></section>'
    return out

def ranking_table_html(card):
    from .notice_ranking import card_values,summary,field_value,NAMES
    vals=card_values(card);r=summary(vals,card["notice_source"]["source_date"])
    out='<section class="card"><h3>Опубликованный игровой рейтинг</h3><p class="muted">Игровые обозначения из одной точной публикации. Не профиль человека, не подтверждение глобального места или награды.</p>'
    if card["state"]!="research_only" or card["notice_correction_review"]["scan_limited"]:
        return out+'<p class="warning">Вывод о месте скрыт до сверки уточнений.</p></section>'
    if r["state"]=="table_statement_only":
        return out+'<p>Приведено '+e(len(vals["rank_table"]))+' строк. Для оценки положения не хватает: '+e(", ".join(NAMES[k] for k in r["missing"]))+'.</p></section>'
    if r["state"]=="stated_final_before_cutoff":
        out+='<p class="warning">Источник назвал таблицу итоговой до указанного конца периода. Итоговое место не установлено.</p>'
    elif r["state"]=="stated_final_table":out+='<p class="notice">Таблица названа итоговой, фактическое завершение не проверено.</p>'
    else:out+='<p class="notice">Таблица названа промежуточной; это не итог сезона.</p>'
    a=r["first_in_stated_table"]
    out+='<div class="more-grid"><div class="fact"><small>Первая строка опубликованной таблицы</small><h3>'+e(a["game_name"])+'</h3><p>Игровой ID '+e(a["game_id"])+' · '+e(r["metric"])+' '+e(a["value"])+'</p></div><div class="fact"><small>Заявленный охват таблицы</small><h3>'+e(r["shown"])+' из '+e(r["total_reported"])+'</h3><p>'+e("Частичная таблица." if r["shown"]<r["total_reported"] else "По словам источника, показан весь указанный объём.")+' Полнота не проверена.</p></div></div><p>Период: '+e(field_value("rank_period",vals["rank_period"]))+'</p><p class="muted">Не связываем это обозначение с другими аккаунтами, серверами или реальной личностью.</p>'
    return out+'</section>'

def speed_reports_html(card):
    from .notice_speed import number_text
    review=card["notice_speed_review"]
    out='<section class="card"><h3>Связанные сообщения о повторных замерах</h3><p class="muted">Отдельные отчёты, не подтверждённые системой измерения. Не суммируем серии и не считаем авторов независимыми.</p>'
    if review["scan_limited"]:out+='<p class="notice">Охват ограничен.</p>'
    if review["state"]=="reported_higher_maximum":out+='<p class="warning">В сопоставимом по заявленным условиям тексте сообщено о более высокой скорости. Рекорд не установлен.</p>'
    if not review["rows"]:out+='<p>Сопоставимых сообщений пока нет.</p>'
    for r in review["rows"]:
        a=r["speed_runs"]
        out+='<div class="fact"><strong>'+e(number_text(min(a)))+' – '+e(number_text(max(a)))+'</strong><p>Заявлено '+e(len(a))+' замера(ов) · '+e("публичный канал, независимость неизвестна" if r["source_class"]=="public_channel_report" else "тот же официальный источник")+'</p><p>'+e("; ".join(number_text(x) for x in a))+'</p><a href="'+e(r["url"])+'" rel="noreferrer">Точный отчёт</a></div>'
    for r in review["unresolved"]:out+='<div class="fact"><p>Условия несопоставимы или неизвестны.</p><a href="'+e(r["url"])+'" rel="noreferrer">Проверить сообщение</a></div>'
    return out+'</section>'

def speed_protocol_html(card):
    from .notice_speed import card_values,summary,number_text,field_value,NAMES
    vals=card_values(card);r=summary(vals)
    out='<section class="card"><h3>Протокол заявленного рекорда скорости</h3>'
    if card["state"]!="research_only" or card["notice_correction_review"]["scan_limited"]:
        return out+'<p class="warning">Сопоставление скрыто до сверки уточнений.</p></section>'
    out+='<p>Заявлено: <strong>'+e(number_text(r["claim"]))+'</strong>. Рекорд не подтверждён.</p>'
    if r["state"]=="claim_only":
        return out+'<p class="muted">Указано только заявление автора либо неполные условия. Для протокола не хватает: '+e(", ".join(NAMES[k] for k in r["missing"]))+'.</p></section>'
    out+='<div class="more-grid"><div class="fact"><strong>Условия из публикации</strong><dl>'
    for k in ("speed_track","speed_configuration","speed_version","speed_method"):
        out+='<dt>'+e(NAMES[k])+'</dt><dd>'+e(field_value(k,vals[k]))+'</dd>'
    out+='</dl></div><div class="fact"><small>Диапазон заявленных повторов</small><h3>'+e(number_text(r["minimum"]))+' – '+e(number_text(r["maximum"]))+'</h3><p>Замеров указано: '+e(r["run_count"])+'</p><ol>'+''.join('<li>'+e(number_text(x))+'</li>' for x in vals["speed_runs"])+'</ol></div></div>'
    if not r["exact_claim_in_runs"]:out+='<p class="notice">Заявленное значение не встречается в перечисленных повторах. Нужен оригинальный протокол; это не доказательство ошибки.</p>'
    return out+'<p class="muted">Диапазон только из текста. Не проверены реальные показания, независимость, совпадение условий и предыдущий рекорд.</p></section>'

def season_scenario_html(card):
    from .notice_season import card_values,scenario,NAMES
    out='<section class="card"><h3>Сезон · условный расчёт прогресса</h3>'
    review=card["notice_correction_review"]
    if card["state"]!="research_only" or review["scan_limited"]:
        return out+'<p class="warning">Расчёт скрыт: условия требуют сверки по текущим уточнениям.</p></section>'
    result=scenario(card_values(card),card["as_of"])
    if result["state"]=="insufficient_stated_conditions":
        return out+'<p>Для расчёта не хватает: '+e(", ".join(NAMES[k] for k in result["missing"]))+'.</p></section>'
    if result["state"]=="stated_period_ended":return out+'<p>Указанный в анонсе период уже завершён; текущий итог не установлен.</p></section>'
    out+='<p class="muted">Расчёт с нуля дополнительных очков по заявленным условиям, на момент просмотра. Фактическое начисление, доступность заданий и личный прогресс неизвестны.</p>'
    out+='<div class="more-grid"><div class="fact"><small>Оставшиеся суточные окна</small><h3>'+e(result["eligible_reset_windows"])+'</h3></div><div class="fact"><small>Добавочные уровни, теоретический предел</small><h3>0–'+e(result["additional_levels_theoretical_upper"])+'</h3></div></div>'
    out+='<p>При начислении только целых наград за задания: до '+e(result["full_awards_levels_upper"])+' уровней ('+e(result["full_awards_points_upper"])+' очков), или до '+e(result["full_awards_levels_if_first_window_used"])+' уровней, если текущий суточный лимит уже исчерпан.</p>'
    out+='<p class="muted">Допущения: одинаковая стоимость каждого уровня, ежедневный сброс по указанному фиксированному UTC-смещению, достаточно доступных заданий, нет иных ограничений; неполные сутки не означают, что весь лимит реально достижим.</p>'
    return out+'</section>'

def observed_detail(card,params,readiness=None,presentation=None,draft=None,draft_error=None,observed_context=None,research_plan=None,plan_error=None,review=None,queue_action=None,case_public_references=None):
    presentation=presentation or {}
    back=href(params,id=None,revision=None,entry=None)
    out='<a class="button secondary mobile-back" href="'+e(back)+'">← Сохранить фильтры и вернуться</a><div class="detailhead">'+badge(card["state"])+'<h2>'+e(presentation.get("headline",LABEL.get(card["kind"],"История")))+'</h2><p class="muted">Только датированные, текущие наблюдения. Итог и фактическое исполнение отдельно.</p></div>'
    if card.get("kind")=="official_notice" and card.get("notice_rule")=="G04":
        from .notice_rewards import parse_field
        for f in card["facts"]:
            if f["section"]!="notice_reward_list":continue
            prefix="В публикации указано: возможные награды — "
            if not f["attributed_text"].startswith(prefix):continue
            parsed=parse_field("Возможные награды: "+f["attributed_text"][len(prefix):-1],card["notice_reward_kind"])
            if parsed:
                out+='<section class="card"><h3>Возможные награды из списка</h3><p class="muted">Указано источником. Получение, исчерпывающий состав и вероятность неизвестны.</p><ul class="mutedlist">'+''.join('<li>'+e(r["label"])+(' · ID '+e(r["item_id"]) if r["item_id"] is not None else '')+'</li>' for r in parsed[1])+'</ul><a href="'+e(f["source_url"])+'" rel="noreferrer">Точная публикация</a></section>'
    if card.get("kind")=="official_notice" and card.get("notice_rule")=="G04":out+=reward_report_html(card)
    if card.get("kind")=="official_notice" and card.get("notice_rule")=="F11":out+=notice_fix_test_html(card)
    if card.get("kind")=="official_notice" and card.get("notice_rule")=="F12":out+=season_scenario_html(card)
    if card.get("kind")=="official_notice" and card.get("notice_rule")=="G02":out+=speed_protocol_html(card)+speed_reports_html(card)
    if card.get("kind")=="official_notice" and card.get("notice_rule")=="G05":out+=ranking_table_html(card)
    if card.get("kind")=="official_notice" and card.get("notice_rule")=="F06":
        from .notice_item_descriptions import measurement_value
        difference=card["notice_item_difference_review"];old,new=difference["observations"]
        out+='<section class="card"><h3>Два описания в одной версии</h3><p class="notice">Указанные значения различаются при одинаковом игровом ID, версии, сервере и условиях.</p><p class="muted">Оба текста одного источника. Не установлено, менялось ли свойство в игре или было ли это анонсировано.</p>'
        for row in (old,new):
            out+='<div class="fact"><strong>'+e("До" if row["role"]=="before" else "После")+' · '+e(row["version"])+'</strong><p>'+e(measurement_value(row["property"]))+'</p><a href="'+e(row["url"])+'" rel="noreferrer">Точное описание</a> · ревизия '+e(row["revision"])+'</div>'
        if difference["scan_limited"]:out+='<p class="muted">Охват сохранённых описаний ограничен.</p>'
        out+='</section>'
    if card.get("kind")=="official_notice" and card.get("notice_rule")=="G03":
        out+=item_description_html(card)
        from .notice_item_change import parse_field,practical_question
        for fact in card["facts"]:
            if fact["section"]!="notice_property_change":continue
            prefix="В публикации указано: заявленное изменение свойства — "
            if not fact["attributed_text"].startswith(prefix):continue
            parsed=parse_field(fact["attributed_text"][len(prefix):-1])
            if parsed and parsed[0]=="property_change":
                out+='<section class="card"><h3>Практический сценарий проверки</h3><p>'+e(practical_question(parsed[1]))+'</p><p class="muted">Это вопрос для проверки, не подтверждённая механика или совет игроку.</p></section>'
    if card["state"]=="conflict_review":
        title="Сопоставимые заявления расходятся." if any(x["kind"] in ("item_description_comparison_disagrees","fix_reported_reproduction_unresolved") for x in card["conflicts"]) else "Уточнение требует редакторской сверки." if card.get("kind")=="official_notice" else "Сведения противоречат друг другу."
        out+='<div class="warning" role="alert"><strong>'+e(title)+'</strong><p>Общий вывод не установлен.</p></div>'
    out+=statement_discrepancy_html(card)
    if card.get("kind")=="official_update":out+=patch_change_html(card)+patch_fix_html(card)
    if card.get("kind")=="official_notice":
        out+=notice_correction_html(card)
        if card.get("notice_rule")!="F06":out+='<p class="muted">Отсутствие действующего уточнения не подтверждает прежние условия или их исполнение.</p>'
    display_facts=[f for f in card["facts"] if f["section"] not in ("patch_selection","patch_fix_statement","patch_fix_version")]
    out+='<section class="card"><h2>Главное из источников</h2>'+''.join(_fact(f) for f in display_facts[:3])
    if len(display_facts)>3:out+='<details class="details"><summary>Остальные сведения ('+str(len(display_facts)-3)+')</summary>'+''.join(_fact(f) for f in display_facts[3:])+'</details>'
    out+='</section><section class="card"><h2>Что ещё проверить</h2><ul class="mutedlist">'+''.join('<li>'+e(MISSING.get(x,"Нужна дополнительная проверка"))+'</li>' for x in card["missing"])+'</ul>'
    for conflict in card["conflicts"]:out+='<p class="warning">'+e(MISSING.get(conflict["kind"],"Различающиеся сведения в актуальных источниках"))+'</p>'
    out+='<details class="details"><summary>Хронология и источники ('+str(len(card["timeline"]))+')</summary>'+''.join('<div class="fact"><a href="'+e(x["source_url"])+'" rel="noreferrer">Точный источник</a><small> '+e(x["source_date"])+'</small></div>' for x in card["timeline"])+'</details>'
    if card.get("video_pointers"):
        out+='<details class="details"><summary>Видео — указатели для проверки</summary>'+''.join('<div class="fact"><a href="'+e(x["url"])+'" rel="noreferrer">Перейти к ролику</a><small> Содержание и независимость не проверены.</small></div>' for x in card["video_pointers"])+'</details>'
    out+='</section>'
    out+=draft_html(draft,draft_error)+actual_context_html(observed_context)+case_reference_html(case_public_references)+plan_html(research_plan,plan_error)
    if queue_action:
        from .investigations import action_html
        out+=action_html(queue_action)
    if readiness:out+=readiness_html(readiness,card)
    if review is not None:out+=review_html(card,review,params)
    link=presentation.get("legacy_href")
    if link and only_safe_legacy(link):out+='<a class="button secondary" href="'+e(link)+'">Полная прежняя карточка</a>'
    return out
