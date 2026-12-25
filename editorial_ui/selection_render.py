"""Private, read-only view of the bounded P50/P51 parallel selection."""
from urllib.parse import urlencode
import re
from .tokens import e,badge,empty
LABEL={"complaint":"Жалоба","auction":"Аукцион","official_update":"Обновление","official_story":"Событие"}
WHY={"correction_review":"Новая сопоставимая формулировка выбранного ответа — перепроверить вывод",
     "followup_review":"В старом деле наблюдался другой выбранный ответ после длительного интервала — проверить новый контекст",
     "deadline_review":"В первом посте указан близкий срок — проверить актуальность",
     "conflict_review":"Источники расходятся — требуется сверка",
     "sanction_review":"В источнике упомянута санкция — установить обстоятельства",
     "reply_review":"Есть содержательные слова в ответе — проверить полномочия",
     "auction_result_review":"В источнике назван победитель и ставка — сверить итог, раунд и валюту, не подтверждение передачи",
     "announcement_review":"Указана дата официального события — проверить фактический запуск и условия",
     "ordinary_review":"Есть проверяемый фрагмент — требуется дальнейшее исследование"}
FEATURES={"impact":"Последствия","novelty":"Новизна","utility":"Практическая польза","rarity":"Редкость","context":"Контекст"}
REASONS={"actual_consequences_not_verified":"Последствия не установлены","no_compared_prior_version":"Нет сопоставимой прошлой версии",
         "no_observed_explanatory_conditions":"Нет выделенных условий","no_comparable_population":"Нет сопоставимой выборки",
         "additional_case_context_not_assessed":"Дополнительный контекст не оценён",
         "current_source_version_changed":"Зафиксирована новая формулировка источника, не решение",
         "current_linked_reply_observed_after_gap":"Новый выбранный ответ в той же теме; тишина и итог не доказаны",
         "stated_conditions_or_mechanic_not_execution":"Есть изложенные условия или изменение механики, не подтверждение реализации"}

def _current_link(row):
    return "/editorial-workspace-v1?"+urlencode(dict(id=row["event_id"],revision=row["revision"],entry="radar"))

def _notice_shelf(view):
    if not view or view.get("schema")!="official_notice_shelf.v1":return ""
    out='<section class="card"><div class="row"><h2>Официальные анонсы · отдельная подборка</h2>'+badge("research_only")+'</div><p class="muted">Свежие конкретные анонсы и снова обсуждаемые по точной ссылке. Без оценок резонанса и значимости до проверки доказательств.</p>'
    if not view["available"]:return out+empty("Источник недоступен","Число актуальных анонсов неизвестно.")+'</section>'
    out+='<p>Выбрано '+e(view["displayed_current_cases"])+' из '+e(view["eligible_local_candidates"])+' локальных указателей.</p>'
    if view["scan_limited"] or view["display_limited"]:out+='<p class="muted">Ограниченная выборка, не полный охват.</p>'
    for row in view["rows"]:
        key=row["case_key"]
        if not re.fullmatch(r"notice:[a-f0-9]{32}:[1-9][0-9]{0,9}",key) or type(row["revision"]) is not int or row["revision"]<1:continue
        title={"G01":"Новый автомобиль","I01":"Локальная акция","G03":"Изменение свойства предмета","F06":"Расхождение описаний в одной версии","G04":"Возможные награды","F11":"Заявленное исправление","F12":"Сезонный прогресс","G02":"Заявленный рекорд скорости","G05":"Игровой рейтинг"}[row["rule"]]+" · "+row["label"]
        why=[{"exact_recent_pointer":"Новая точная ссылка на сохранённое объявление","explicit_recent_correction":"Явное связанное уточнение за сутки","linked_recent_followup":"Точная цепочка уточнений за сутки","reward_report_recent":"Новое связанное сообщение о награде за сутки","direct_recent_statement":"Свежая явная формулировка объявления"}.get(k,"Нужна сверка") for k in row["reasons"]]
        if row["rule"]=="F06":why=["Свежая сопоставимая пара описаний" if x=="Свежая явная формулировка объявления" else x for x in why]
        href="/editorial-workspace-v1?"+urlencode(dict(id=key,revision=row["revision"],entry="radar"))
        if row.get("correction_review_state")=="review_required":why.append("Есть явное уточнение · черновик заблокирован")
        elif row.get("correction_review_state")=="bounded_coverage":why.append("Охват уточнений ограничен")
        out+='<div class="fact"><div class="row"><strong>'+e(title)+'</strong><small>Проверить</small></div><p>'+e("; ".join(why))+'</p><p class="muted">'+e("Указан сервер: "+row["scope_label"] if row["scope_label"] else "Сервер не указан")+' · Сведений указано: '+e(row["reported_detail_count"])+' · Не указано: '+e(row["missing_field_count"])+'. Всё требует независимой сверки.</p><a class="button secondary" href="'+e(href)+'">Открыть расследование</a></div>'
    if not view["rows"]:out+=empty("Нет точных текущих анонсов в выборке","Неполные формулировки остаются в радаре.")
    return out+'</section>'

def selection_html(view):
    if not view or view.get("schema")!="observed_selection_snapshot.v1":
        return empty("Подборка недоступна","Нет текущего локального снимка.")
    out='<section class="card"><div class="row"><h2>Параллельная подборка · до 10 дел</h2>'+badge("research_only")+'</div><p class="muted">Сравнение с прежней лентой на одном локальном снимке. Основная выдача не изменена. Баллы — нижние границы поддержанных признаков, не вероятность истинности и не прогноз просмотров.</p><div class="row"><div><small>Проверено кандидатов</small><h2>'+e(view["candidate_pool"])+'</h2></div><div><small>Есть основание для проверки</small><h2>'+e(view["qualified"])+'</h2></div><div><small>Общие с прежней лентой</small><h2>'+e(view["legacy_common_count"])+'</h2></div><div><small>Изменения источника</small><h2>'+e(view["selected_corrections"])+'/'+e(view["correction_count"])+'</h2></div><div><small>Связанные новые ответы</small><h2>'+e(view.get("selected_followups",0))+'/'+e(view.get("followup_count",0))+'</h2></div></div>'
    if any(view["pool_limited"].values()):out+='<p class="warning">Достигнут предел проверки части кандидатов. Полнота базы и всех исправлений не установлена.</p>'
    if not view["video_cache_available"]:out+='<p class="muted">Локальный кэш видео недоступен; официальные объявления анализируются отдельно.</p>'
    out+='<p class="muted">Резонанс неизвестен: недостаточно нормированных независимых наблюдений; количество ссылок не считается доказательством.</p></section>'
    old={(x["event_id"],x["revision"]):x for x in view["legacy_visible"]}
    if not view["top"]:out+=empty("Нет текущих проверяемых кандидатов","Это не означает, что в игре нет событий.")
    for i,row in enumerate(view["top"],1):
        previous=old.get((row["event_id"],row["revision"]))
        out+='<section class="card"><div class="row"><h3>'+e(str(i)+". "+LABEL[row["kind"]])+'</h3>'+badge("conflict_review" if row["conflict"] else "research_only")+'</div><p><strong>'+e(WHY[row["priority"]])+'</strong></p>'
        out+='<p class="muted">'+('Прежняя выдача: '+e("приоритет" if previous["lane"]=="primary" else "проверка")+' №'+e(previous["position"]) if previous else "Не показано в прежнем ограниченном списке")+'</p><div class="row"><div><small>Ценность N, нижняя граница</small><h2>'+e("≥ "+str(row["N_lower_bound"]))+'</h2></div><div><small>Доказательства C, неполно</small><h2>'+e("≥ "+str(row["C_lower_bound"]) if row["C_lower_bound"] is not None else "—")+'</h2></div><div><small>Резонанс H</small><h2>Неизвестен</h2></div></div>'
        attention=row.get("reference_attention")
        if attention:
            out+='<div class="notice"><strong>Точные ссылки в локальном окне</strong><p>'+e(attention["message_count"])+' сообщений · '+e(attention["channel_count"])+' каналов · '+e(attention["distinct_exact_text_count"])+' различных текстов.</p><small>'+("Учитывается только наличие связи с опорой при равной оценке, не число копий." if attention["eligible_for_tie_break"] else "Контекст для проверки, не влияет на порядок.")+' Резонанс и независимость не установлены.</small></div>'
        out+='<details class="details"><summary>Почему такие баллы</summary><ul class="mutedlist">'
        for key,data in row["N_features"].items():
            out+='<li>'+e(FEATURES[key])+' · '+e(data["points"] if data["points"] is not None else "не оценено")+' — '+e(REASONS[data["reason"]])+'</li>'
        out+='</ul><p class="muted">Тезисы с текущими ссылками: '+e(row["typed_statement_count"])+'. Полномочия, субъект, применимость во времени и независимость не доказаны.</p></details>'
        out+='<div class="row"><a class="button secondary" href="'+e(_current_link(row))+'">Открыть дело и план проверки</a><small>Не для публикации</small></div></section>'
    out+=_notice_shelf(view.get("official_notice_shelf"))
    out+='<section class="card"><h2>Сопоставление списков</h2><p>Прежняя лента: '+e(view["legacy_visible_all"])+' · Новая подборка: '+e(len(view["top"]))+' · В новой, но не в прежнем ограниченном списке: '+e(len(view["new_only_top"]))+'</p><p class="muted">Разница состава не является оценкой точности. Прежний порядок сохранён доступным.</p><a class="button secondary" href="/editorial-workspace-v1">Обычная лента</a></section>'
    return out
