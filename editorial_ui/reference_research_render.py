"""Historical local reference-scan progress, independent of factual completion."""
from datetime import datetime,timezone
from .tokens import e
RUN_LABELS={"observed":"Исторический снимок записан","coverage_unknown":"Покрытие не установлено","failed":"Локальное чтение не удалось",
            "expired":"Аренда истекла","superseded":"Прежнее поколение","running":"Локальная сверка","idle":"Нет работ к запуску",
            "capacity_blocked":"Предел журнала","lease_lost":"Аренда уже недействительна","local_unavailable":"Локальный журнал недоступен"}
OBS_LABELS={"available":"Сохранённое наблюдение","no_exact_source_targets":"Точные цели не установлены","source_selection_capped":"Достигнут предел сверки каналов","no_current_public_sources":"Нет разрешённых источников"}
def stamp(ts):
    try:return datetime.fromtimestamp(ts,timezone.utc).strftime("%d.%m.%Y %H:%M UTC")
    except (ValueError,TypeError,OverflowError,OSError):return "Неизвестно"
def history_html(data):
    if not data:return ""
    state=data.get("state")
    out='<div class="notice"><strong>Автоматическое локальное исследование ссылок</strong><p class="muted">Это история проверок, не актуальность ссылок и не подтверждение фактов. Текущие указатели показаны отдельно.</p>'
    if state=="not_initialized":return out+'<p>Исторический журнал пока не запускался.</p></div>'
    if state in ("case_generation_changed","not_scanned"):return out+'<p>Для этой версии ещё нет сверки. Прежние ссылки не используются.</p></div>'
    if state in ("capacity_blocked","local_unavailable"):return out+'<p class="warning">Журнал сверок недоступен или достиг предела.</p></div>'
    attempt=data.get("latest_attempt")
    if attempt:
        out+='<p>Последняя попытка: '+e(RUN_LABELS.get(attempt["state"],"Неизвестно"))+' · '+e(stamp(attempt["started"]))+'</p>'
        if attempt.get("next_due") is not None:out+='<small>Следующая допустимая сверка: '+e(stamp(attempt["next_due"]))+'</small>'
    observation=data.get("latest_observation")
    if observation:
        out+='<p><strong>'+e(OBS_LABELS.get(observation["state"],"Неизвестно"))+'</strong> · '+e(stamp(observation["observed_at"]))+'</p>'
        if observation["matching_messages"] is not None:
            out+='<p>На момент сверки: '+e(observation["exact_source_messages"])+' сообщений с точными ссылками, '+e(observation["thread_only_messages"])+' указателей только на тему. Просмотрено '+e(observation["inspected_rows"])+'.</p>'
        else:out+='<p>Количество обсуждений неизвестно, не ноль.</p>'
        if observation["source_selection_limited"] or observation["per_peer_cap_reached"] or observation["parse_limited"] or observation["display_limited"]:out+='<small>Выборка ограничена.</small>'
    elif state=="recorded_no_valid_observation":out+='<p class="muted">Пригодного сохранённого наблюдения этой версии пока нет.</p>'
    return out+'</div>'
def diagnostics_html(data):
    if not data:return ""
    out='<section class="card"><h2>Локальные исследования ссылок · история</h2><p class="muted">Отдельный журнал ограниченных сверок. Совпадение с поколением очереди не доказывает актуальность ссылок.</p>'
    if data["state"]=="not_initialized":return out+'<p>Журнал пока не запускался.</p></section>'
    if data["state"]=="local_unavailable":return out+'<p class="warning">Журнал недоступен.</p></section>'
    out+='<p>Попыток записано: '+e(data["recorded_runs"])+' / '+e(data["configured_run_limit"])+'</p>'
    if data["active_queue_generations"] is not None:
        out+='<p>В текущих поколениях очереди есть запись наблюдения у '+e(data["active_generation_with_recorded_scan"])+' из '+e(data["active_queue_generations"])+' дел. Это не число подтверждённых событий.</p>'
    for state,count in data["recorded_states"].items():out+='<div class="row"><small>'+e(RUN_LABELS.get(state,"Неизвестное состояние"))+'</small><strong>'+e(count)+'</strong></div>'
    p=data.get("retention")
    if p:
        out+='<div class="notice"><strong>Контроль локального журнала</strong>'
        if p.get("remaining_runs") is not None:out+='<p>Свободно записей: '+e(p["remaining_runs"])+'</p>'
        if p.get("attempts_last_24h") is not None:out+='<p>Попыток за последние 24 часа: '+e(p["attempts_last_24h"])+'</p>'
        else:out+='<p>Число попыток за 24 часа неизвестно.</p>'
        if p.get("estimated_hours_until_full") is not None:out+='<p>При неизменном темпе и без архивации до предела: ≈ '+e(p["estimated_hours_until_full"])+' ч. Это условная оценка локального журнала, не замер VPS.</p>'
        else:out+='<p class="muted">Прогноз заполнения пока недоступен: требуется полный актуальный суточный интервал.</p>'
        if p.get("archive_candidate_state")=="candidate_sample":
            out+='<p>Архивных кандидатов в отдельной сверке: '+('не менее ' if p.get("archive_candidate_more") else '')+e(p["archive_candidate_lower_bound"])+'.</p>'
        else:out+='<p>Архивная выборка не проверена или недоступна.</p>'
        out+='<small>Это только диагностика. Автоматическое архивирование и удаление выключены.</small></div>'
    if data["state"]=="capacity_blocked":out+='<p class="warning">Предел журнала исследований; старые записи не удаляются, основной локальный цикл доступен.</p>'
    return out+'</section>'
