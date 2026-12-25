"""Editorial operational dashboard for bounded *local fixture* populations."""
from .tokens import e,empty,badge
from .observed_research_render import REASON
from datetime import datetime,timezone
def _pct(v):return "не определено" if v is None else f"{100*v:.1f}%"
def _value(v):return "неизвестно" if v is None else str(v)
def _number(title,value,note=None):
    return '<div class="fact"><small>'+e(title)+'</small><h2>'+e(_value(value))+'</h2>'+('<small>'+e(note)+'</small>' if note else '')+'</div>'
def _rows(mapping,labels):
    return ''.join('<div class="row"><span>'+e(labels.get(k,"Другая категория"))+'</span><strong>'+e(n)+'</strong></div>' for k,n in sorted(mapping.items())) or '<p class="muted">Нет записей в этой выборке.</p>'
def _stamp(ts):
    try:return datetime.fromtimestamp(ts,timezone.utc).strftime("%d.%m.%Y %H:%M UTC")
    except (ValueError,TypeError,OverflowError,OSError):return "неизвестно"

RADAR_LOSS={"invalid_message":"Некорректная запись","withdrawn":"Отозвано","no_current_revision":"Нет текущей ревизии","unsupported_or_truncated_text":"Неполный текст",
            "routine_trade":"Обычная торговая публикация","informational_guide_not_event":"Справочник, не событие","invalid_url":"Нет корректной ссылки"}
PRIORITIES={"correction_review":"Новая формулировка источника","followup_review":"Связанный новый ответ","deadline_review":"Близкий заявленный срок","conflict_review":"Противоречие","sanction_review":"Проверка санкции","reply_review":"Проверка ответа","auction_result_review":"Проверка сообщения об итогах торгов","announcement_review":"Проверка заявленной даты","ordinary_review":"Обычная проверка"}
DROPS={"not_current_or_supported":"Нет пригодной текущей карточки","no_supported_statement":"Нет поддержанных утверждений","projection_invalid":"Проекция не прошла проверку"}
CASE_STATES={"current":"Текущее основание","basis_changed":"Основание изменилось","source_unavailable":"Источник недоступен","check_unknown":"Локальная сверка не удалась"}
JOB_STATES={"queued":"Готово к локальной проверке","running":"Активная локальная аренда","retry":"Ожидание повтора","done":"Текущая локальная работа завершена","blocked":"Заблокировано","superseded":"Отозвано","expired_lease":"Истекшая аренда","invalid_record":"Некорректная запись","invalid_result":"Результат не прошёл сверку","unknown":"Неизвестный статус"}
GENRES={"complaint":"Жалобы","auction":"Аукционы","official_update":"Обновления","official_story":"Сюжеты"}
ATTENTION={"explicit_reference":"Точная ссылка","short_watch":"Короткий сигнал","topic_watch":"Тематический сигнал","question_or_uncertain":"Вопрос или предположение"}
MATCH={"current_exact_match":"Текущая точная связь","not_in_queue":"Нет в журнале","unknown":"Не удалось сверить","stale_or_different":"Иное / утраченное основание"}

def html(report):
    if not report or report.get("schema")!="observed_editorial_analytics.v1" or report.get("mode")!="local_fixture_snapshot":
        return empty("Локальная аналитика недоступна","Нет подтверждённого снимка. Не показываем нулевые показатели как реальные.")
    r=report["radar"];s=report["ranking"];q=report["investigations"];cov=report["source_coverage"];cost=report["cost"]
    out='<section class="card"><div class="row"><h2>Операционная аналитика</h2>'+badge("unknown")+'</div><p class="warning">Локальный стенд · не production. Снимок '+e(_stamp(report["as_of"]))+'.</p><p class="muted">Сообщения, версии дел и задания — разные единицы. Воронки ниже не смешиваются. Реальная полнота, точность распознавания событий, качество публикаций и расходы боевой системы неизвестны.</p></section>'
    ext=cov["local_external_registry"]
    out+='<section class="card"><h2>Покрытие источников</h2><p class="muted">Конфигурация локального реестра, а не процент всех сообществ игры.</p><div class="row">'+_number("Источников в реестре",ext["configured"])+_number("Включено",ext["enabled"])+_number("Успешное чтение за 24 часа",ext["enabled_success_24h"],_pct(cov["success_24h_ratio_among_enabled"]) )+_number("Без достоверной даты чтения",ext["enabled_no_valid_success"])+'</div>'
    if cov.get("registry_sample_limited"):out+='<p class="muted">Реестр ограничен выборкой до 2000 записей.</p>'
    f=cov["forum_total"];out+='<p>Форум: '+e(f["enabled"])+' включено из '+e(f["configured"])+' настроенных; '+e(f["fresh_ok"])+' свежих успешных проверок по интервалам.</p>'
    out+='<details class="details"><summary>Форум по серверам</summary><table class="table"><thead><tr><th>Сервер</th><th>Включено</th><th>Свежий успех</th></tr></thead><tbody>'
    for x in cov["forum_server_config"]:out+='<tr><td>'+e(x["server"])+'</td><td>'+e(str(x["enabled"])+"/"+str(x["configured"]))+'</td><td>'+e(x["fresh_ok"])+'</td></tr>'
    out+='</tbody></table></details><details class="details"><summary>Реестр по типам</summary><table class="table"><thead><tr><th>Площадка</th><th>Включено</th><th>Успех за 24 часа</th></tr></thead><tbody>'
    for k,x in cov["providers"].items():out+='<tr><td>'+e(k)+'</td><td>'+e(str(x["enabled"])+"/"+str(x["configured"]))+'</td><td>'+e(x["enabled_success_24h"])+'</td></tr>'
    out+='</tbody></table></details></section>'
    out+='<section class="card"><h2>Радар · сообщения за '+e(r["window_seconds"]//60)+' минут</h2>'
    if not r["available"]:out+='<p class="warning">Нет доступных текущих публичных каналов для этого снимка. Ноль просмотренных сообщений не означает отсутствия новостей.</p>'
    out+='<div class="row">'+_number("Допущено публичных каналов",r["eligible_public_channels"])+_number("Просмотрено сообщений",r["inspected_messages"])+_number("Выделено указателей",r["admitted_pointers"],_pct(r["admitted_ratio"]))+_number("Короткие сигналы",r["short_pointers"])+'</div>'
    out+='<p>Из '+e(r["displayed_pointer_count"])+' показанных указателей '+e(r["displayed_exact_reference_messages"])+' с точной текущей ссылкой ('+e(_pct(r["exact_reference_ratio_in_displayed"]))+'), '+e(r["displayed_distinct_current_case_versions"])+' различных версий дела. Повторные ссылки не являются независимыми подтверждениями.</p>'
    out+='<p>Тем в выборке: '+e(_value(r.get("observed_topic_count")))+'. Точных указателей без проверенного материала в локальном снимке: '+e(_value(r.get("missing_exact_targets"))) +'. Это цели проверки, не новые события.</p>'
    if r.get("missing_exact_skipped"):out+='<p class="muted">Не включены недоступные или не проверенные в пределах лимита цели.</p>'
    if r["bounded_scan"] or r["citation_scan_truncated"]:out+='<p class="muted">Достигнут предел выборки / сверки ссылок.</p>'
    out+='<details class="details"><summary>Типы и причины пропусков сообщений</summary>'+_rows(r["attention_counts"],ATTENTION)+_rows(r["excluded_message_reasons"],RADAR_LOSS)+'</details></section>'
    from .radar_render import topic_comparison_html,collector_health_html
    out+=topic_comparison_html(r.get("topic_comparison"))+collector_health_html(r.get("collector_health"))
    refs=r.get("official_notice_pointer_counts") or {}
    if refs.get("available"):
        out+='<section class="card"><h2>Точные упоминания анонсов</h2><p>Публикаций с точной ссылкой: '+e(refs["exact_pointer_messages"])+' · текущих анонсов: '+e(refs["distinct_current_notices"])+'. Это указатели, не оценка резонанса и не независимые подтверждения.</p>'
        if refs["scan_limited"]:out+='<p class="warning">Охват ограничен сохранённой выборкой.</p>'
        out+='</section>'
    notice=report.get("official_notice_preview")
    if notice:
        out+='<section class="card"><h2>Официальные анонсы · локальная выборка за 24 часа</h2>'
        if not notice["available"]:out+='<p class="warning">Источник или наблюдение недоступны. Число анонсов неизвестно.</p>'
        else:
            out+='<div class="row">'+_number("Актуальных текстов",notice["eligible_current_texts"])+_number("Точных формулировок",notice["matched"])+_number("Неоднозначных",notice["unresolved"])+'</div>'
            out+='<p class="muted">Доля точных формулировок среди проверенных текстов: '+e(_pct(notice["matched_ratio"]))+'. Это не точность распознавания событий и не оценка охвата.</p>'
            if notice["bounded_scan"]:out+='<p class="warning">Достигнут предел выборки.</p>'
            out+=_rows(notice["matched_rules"],{"G01":"Новые автомобили","I01":"Локальные акции","G03":"Изменения свойств предметов","F06":"Расхождения описаний в одной версии","G04":"Списки возможных наград","F11":"Заявленные исправления","F12":"Сезонный прогресс","G02":"Заявленные рекорды скорости","G05":"Игровые рейтинги"})
            out+='<p>Сопоставимых явных уточнений: '+e(_value(notice.get("correction_review_count")))+' постов / '+e(_value(notice.get("correction_case_count")))+' дел. Истинность изменений не установлена.</p>'
            out+='<p>Связанных сообщений о наградах (официальный канал): '+e(_value(notice.get("reward_report_count")))+' постов / '+e(_value(notice.get("reward_report_case_count")))+' дел. Это не число подтверждённых получений и не выборка вероятностей.</p>'
            if notice.get("reward_report_lookup_limited"):out+='<p class="warning">Достигнут предел проверки сообщений о наградах.</p>'
            if notice.get("correction_lookup_limited"):out+='<p class="warning">Достигнут предел проверки уточнений.</p>' 
        out+='<a class="button secondary" href="/editorial-workspace-v1?section=radar">Открыть анонсы</a></section>'
    out+='<section class="card"><h2>Подборка · версии дел</h2><div class="row">'+_number("Кандидатов просмотрено",s["candidate_pool"])+_number("Основание для проверки",s["qualified"],_pct(s["qualified_ratio"]))+_number("Есть типизированные сведения",s["qualified_with_typed_statements"],_pct(s["typed_support_ratio_among_qualified"]))+_number("В новой подборке",s["top_count"])+'</div>'
    out+='<p>Содержательные изменения источника: '+e(s["corrections_in_top"])+' из '+e(s["corrections_in_pool"])+' отобранных в пуле. Связанные новые ответы: '+e(s.get("followups_in_top",0))+' из '+e(s.get("followups_in_pool",0))+'. Противоречий в проверяемых карточках: '+e(s["conflict_count"])+'. Полнота C установлена: '+e(s["complete_c_count"])+'; резонанс H известен: '+e(s["known_h_count"])+'.</p><p>Старый список: '+e(s["old_desk_visible"])+' · совпадающих текущих версий в обоих пулах: '+e(s["common_current_versions"])+' · новые только в новой десятке: '+e(s["new_only_top"])+'. Это сравнение охвата локальной выборки, не точность реальных новостей.</p>'
    attention=s.get("reference_attention")
    if attention and attention["available"]:
        out+='<p>Точные указатели в локальном окне: '+e(attention["qualified_with_pointer"])+' отобранных дел; при равной оценке учтено только наличие ссылки у '+e(attention["tie_break_eligible"])+'. Полнота резонанса H не установлена.</p>'
    if any(s["pool_limited"].values()):out+='<p class="muted">Часть пула отсечена ограничениями объёма.</p>'
    out+='<details class="details"><summary>Жанры и причины отбора</summary>'+_rows(s["qualification_by_genre"],GENRES)+_rows(s["priority_counts"],PRIORITIES)+_rows(s["drop_reasons"],DROPS)+'</details><a class="button secondary" href="/editorial-workspace-v1?section=selection">Открыть подборку</a></section>'
    out+='<section class="card"><h2>Расследования · локальные задания</h2>'
    if q["state"]!="available":
        label={"disabled":"Локальная очередь отключена","not_initialized":"Очередь ещё не создана","unavailable":"Локальный журнал недоступен"}[q["state"]]
        out+='<p class="warning">'+e(label)+'. Число текущих задач и доля завершения не определены.</p>'
    else:
        sample=q["current_case_sample"];state=sample["states"]
        out+='<div class="row">'+_number("Уникальных дел в журнале",q["recorded_case_count"],"Исторический реестр, не текущие дела")+_number("Дел сверено с текущими данными",sample["sampled"])+_number("Актуальные дела",state.get("current",0))+_number("Текущие локальные работы завершены",q["current_completed_local_jobs"],_pct(q["current_local_completion_ratio"]))+'</div>'
        if sample["limited"]:out+='<p class="muted">Проверена ограниченная часть дел очереди. Результаты вне выборки не классифицированы.</p>'
        out+=_rows(state,CASE_STATES)
        match=q["selected_case_queue_match"];out+='<p><strong>Точное пересечение подборки и очереди</strong> · '+e(match["states"].get("current_exact_match",0))+' из '+e(match["total"])+' ('+e(_pct(match["current_match_ratio"]))+')</p>'+_rows(match["states"],MATCH)
        out+='<div class="notice"><strong>Текущие задания</strong>'+_rows(q["current_job_states"],JOB_STATES)+'<p class="muted">Не включено в текущий счётчик заданий с изменившейся основой: '+e(sample["noncurrent_generation_jobs_not_counted"])+'. Заблокированные внешние проверки не входят в долю локального завершения.</p></div>'
        timing=q["current_local_elapsed_seconds"];out+='<p>Время от постановки до завершения локальной работы: медиана '+e(_value(timing["median"]))+' сек. · по '+e(timing["completed_with_timestamps"])+' задачам; без корректных времён '+e(timing["completed_without_valid_timestamps"])+'. Это не время внешнего запроса и не загрузка CPU.</p>'
        if q["current_blocked_reasons"]:out+='<details class="details"><summary>Почему заблокированы текущие задачи</summary>'+_rows(q["current_blocked_reasons"],dict(REASON,local_retry_or_resource_block="Локальные повторы или ресурс недоступны",unknown="Неизвестно"))+'</details>'
        out+='<details class="details"><summary>Исторический журнал (не текущие работы)</summary><p>Записей заданий: '+e(q["recorded_job_count"])+'</p>'+_rows(q["recorded_job_states"],dict(JOB_STATES,done="Записано завершение локальной работы",running="Записана аренда",queued="Записана постановка",blocked="Записана блокировка"))+'<p>Записанных локальных циклов: '+e(_value(q["recorded_cycle_count"]))+'</p>'
        labels={"cases":"Дела","jobs":"Работы","log":"Записи журнала","cycles":"Циклы"}
        out+='<p>Заполнение локального журнала (не лимит диска VPS):</p>'
        for key,row in q["storage_capacity"].items():
            out+='<p>'+e(labels[key])+': '+e(_value(row["count"]))+' / '+e(row["limit"])+(' · предел достигнут' if row["full"] else '')+'</p>'
        cyc=q["last_recorded_cycle"]
        if cyc:out+='<p>Последний записанный цикл '+e(_stamp(cyc["timestamp"]))+': '+e(cyc["admissions"])+' постановок, '+e(cyc["done_local_steps"])+' локальных завершений, 0 внешних вызовов. Это история, не текущий результат.</p>'
        out+='</details>'
    out+='<a class="button secondary" href="/editorial-workspace-v1?section=investigations">Локальная очередь</a></section>'
    from .reference_research_render import diagnostics_html as refs_diagnostics_html
    out+=refs_diagnostics_html(q.get("reference_research"))
    out+='<section class="card"><h2>Расходы и качество</h2><p><strong>$'+e(cost["usd_in_this_analytics_read"])+'</strong> · стоимость только этого локального чтения. Вызовов моделей: '+e(cost["model_calls_in_this_analytics_read"])+'.</p><p>Расходы за 24 часа в рабочей системе: неизвестно. Точность и полнота обнаружения реальных событий: неизвестно. Аттестованная историческая выборка: отсутствует.</p><a class="button secondary" href="/editorial-workspace-v1?section=sources">Покрытие и расходы</a></section>'
    return out
