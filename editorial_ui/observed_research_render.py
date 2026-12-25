"""Current observed case context and exact next-check plan UI."""
from .tokens import e
from cases.research.observed_plan import safe_url,public_report_url
OP={
 "review_reply_change":"Сверить новую формулировку ответа","review_conflict":"Сопоставить противоречащие источники","obtain_original":"Проверить исходное заявление","obtain_reply":"Проверить точный ответ","resolve_reply_id":"Установить точный ID ответа","review_current_reply":"Распознать решение в текущем ответе","verify_authority":"Сверить полномочия автора на дату","check_rule_version":"Сверить действовавшую редакцию правила","review_local_mechanic_context":"Рассмотреть связанное изменение механики","check_local_mechanic_context":"Найти прямое описание механики в наблюдениях","verify_case_local_game_scope":"Установить точный игровой контекст дела",
 "verify_auction_result":"Сверить итог торгов","verify_transfer":"Проверить отдельный акт передачи","verify_auction_stage":"Установить текущую стадию торгов","verify_latest_deadline":"Сверить окончательный срок","verify_lot_and_round":"Подтвердить лот и раунд","verify_effective_execution":"Сверить фактическое исполнение","verify_patch_implementation":"Сверить внедрение исправления","verify_conditions":"Уточнить условия участия","verify_original_article":"Сверить оригинальную статью","review_video_pointer":"Проверить прямую ссылку на видео"
}
STATE={"manual_review":"Нужна редакторская проверка","blocked_external":"Внешняя проверка не запущена","needs_proof":"Не хватает доказательства","local_ready":"Локальный контекст найден"}
REASON={
 "historical_linked_reply_not_verified_followup":"Выбран другой ответ того же дела после длительного интервала наблюдений; итог не подтвержден",
 "new_typed_statement_not_verified_correction":"В том же посте наблюдалась новая формулировка; факт пересмотра и полномочия не подтверждены",
 "current_sources_disagree":"Противоречие не разрешено, черновик скрыт.","current_original_missing":"Нет текущего исходного сообщения.","current_reply_missing":"Нет пригодного ответа.","reply_outcome_not_recognized":"Однозначная формулировка решения не найдена.","dated_authority_not_established":"Полномочия и фактическое исполнение не подтверждены.","effective_rule_at_event_unknown":"Пункт упомянут, но действовавшая версия неизвестна.","historical_mechanic_context_not_causation":"Связанная механика не доказывает причину события.","no_matching_observed_card":"В текущих локальных сведениях нет точного совпадения.","exact_case_game_identifier_missing":"Нужна точная игровая привязка в рамках дела; поиск по одному нику не используется.",
 "result_authority_currency_and_round_unverified":"Авторство, тип валюты и раунд требуют сверки.","result_not_transfer":"Сообщение об итогах не является актом передачи.","current_stage_or_result_unknown":"Текущая стадия или итог не наблюдались.","first_post_schedule_not_final":"Время из первого поста не подтверждено как последнее.","exact_object_round_unverified":"Упоминание объекта и раунда не является независимым подтверждением.","announcement_or_effective_date_not_execution":"Дата из карточки не означает фактический запуск.","patchnote_not_execution":"Патчноут не подтверждает результат в игре.","eligibility_or_promo_validity_unknown":"Условия и актуальность не подтверждены.","listing_card_not_independent_article":"Показана карточка, а не независимо прочитанная статья.","exact_deadline_and_extension_unknown":"Точное время, перенос и условия ещё не сверены.","video_content_not_verified":"Ссылка не подтверждает содержание видео."
}
REASON.update({"item_versioned_descriptions_same_source_not_independent":"Два сохранённых описания согласуются, но относятся к одному источнику и не проверяют результат в игре.","item_description_disagreement_unresolved":"Два сравнимых описания расходятся с заявленными значениями; черновик скрыт.","item_comparable_versioned_observations_missing":"Нужны два сравнимых описания предмета с версиями; один анонс недостаточен.","item_property_statement_not_independent_observation":"Указанные числа — заявление одного источника, не два замера.","item_activation_and_scope_unverified":"Не подтверждена применимость на заявленном сервере и при данных условиях.","item_practical_result_unverified":"Сценарий требует воспроизводимой независимой проверки."})
REASON.update({"patch_shortlist_requires_editorial_verification":"Приоритетные фрагменты — направления проверки, не доказанные последствия обновления."})
REASON.update({"item_same_version_independent_observations_missing":"Нужны независимые наблюдения в одной версии и условиях.","item_same_version_text_difference_not_game_observation":"Два текста различаются, но это не измерение свойства в игре.","item_unannounced_status_unknown":"Нужен официальный комментарий и проверка анонсов; скрытое изменение не установлено."})
REASON.update({"reward_list_implementation_unverified":"Опубликованный список возможных наград не подтверждает выдачу в игре.","reward_observation_missing":"Нет сопоставимых независимых наблюдений выпадения.","reward_exact_container_and_version_unverified":"Сверить точный игровой ID и версию кейса или события.","reward_denominator_unverified":"Нет подтверждённого знаменателя и протокола выборки; вероятность не оценивается."})
REASON.update({"reward_observation_independent_verification_missing":"Есть отдельные сообщения, но факт получения и независимость не проверены.","reward_report_disagreement_unresolved":"Один указанный игровой результат связан с разными заявленными наградами."})
OP.update({"review_fix_reported_reproduction":"Сверить заявление об исправлении с сообщением о воспроизведении ошибки","verify_fix_versions":"Проверить версии исправления и теста","verify_fix_scenario":"Сверить сценарий и условия воспроизведения","verify_fix_result":"Найти независимую проверку фактического результата"})
REASON.update({"fix_reported_reproduction_unresolved":"При том же заявленном сценарии сообщено о воспроизведении; это вопрос для проверки, не доказанный дефект.","fix_independent_test_missing":"Нет независимого проверенного теста.","fix_conditions_not_independently_verified":"Совпадение формулировки не доказывает одинаковые игровые условия.","fix_implementation_unverified":"Фактическое внедрение и результат неизвестны."})
OP["verify_patch_fix_result"]="Проверить фактический результат заявленных исправлений"
REASON["patch_fix_not_independent_result"]="Формулировка исправления и версия из заголовка не являются результатом независимой проверки."
OP.update({"review_reward_report_conflict":"Сопоставить сообщения об одном игровом результате","verify_reward_list":"Проверить актуальный список возможных наград","verify_reward_observations":"Сверить отдельные сообщения о выпадении","verify_reward_scope":"Установить точный кейс или событие и версию","verify_reward_sample":"Проверить наличие пригодной выборки без вывода о шансах"})
OP.update({"verify_item_official_comment":"Проверить связанные официальные пояснения и анонсы","review_patch_selected_changes":"Проверить приоритетные изменения патчноута","review_item_description_conflict":"Сопоставить заявленное изменение и оба точных описания","verify_item_versions":"Найти сравнимые описания предмета для обеих версий","verify_item_property":"Сверить числовые свойства по независимым источникам","verify_item_conditions":"Сверить условия активации и ограничения сервера","verify_item_scenario":"Проверить практический сценарий без предположений","review_notice_correction":"Сопоставить прежний анонс и явные уточнения","verify_notice_availability":"Подтвердить доступность автомобиля","verify_notice_acquisition":"Сверить способ получения","verify_notice_specification":"Сверить комплектацию","verify_notice_scope":"Сверить сервер","verify_notice_authority":"Сверить полномочия ответственного","verify_notice_form":"Проверить назначение и доступность формы"})
REASON.update({"notice_correction_requires_verification":"Уточнение связано по точному посту, но итог и полномочия не подтверждены.","notice_correction_coverage_limited":"Не все последующие наблюдения вошли в выборку; проверьте актуальные условия.","announcement_detail_not_independently_verified":"В публикации заявлено или не указано; независимого подтверждения нет.","announcement_form_not_verified":"Точная ссылка не доказывает назначение или доступность формы."})
def context_html(view):
    if not view or view.get("schema")!="observed_case_context.v1" or view.get("publication_ready") is not False:return ""
    out='<section class="card"><h2>Игровой контекст дела</h2><p class="muted">Только сведения, относящиеся к этому делу. Связь реальных личностей не устанавливается.</p>'
    if view["state"]=="blocked_conflict":out+='<p class="warning">Контекст скрыт до сверки текущих противоречий.</p>'
    elif view["mechanic_context"]:
        out+='<h3>Ранее наблюдавшиеся изменения механики</h3>'
        for item in view["mechanic_context"]:
            out+='<div class="fact"><strong>'+e(item["mechanic_label"])+'</strong><p>В официальной карточке с датой доступности '+e(item["effective_date"])+' упомянуто '+e(item["action"])+'. Темы: '+e(", ".join(item["subject_labels"]))+'.</p>'
            for n in item["numeric_mentions"]:
                q="до " if n["qualifier"]=="upper_bound_mentioned" else ""
                out+='<small>В том же фрагменте: '+e(q+format(n["value"],",").replace(","," ")+" "+n["unit"])+'. Не присваивается конкретной механике.</small><br>'
            for label,k in (("Упоминание в деле","forum_evidence"),("Официальная карточка","official_evidence")):
                url=item[k]["url"]
                if safe_url(url):out+='<p><a href="'+e(url)+'" rel="noreferrer">'+e(label)+'</a></p>'
            out+='<p class="muted">Исторический контекст, не подтверждение причины или жалобы.</p></div>'
    else:out+='<p class="muted">Точной связанной механики в текущем наборе не установлено.</p>'
    out+='<div class="notice"><small>Игровой идентификатор, должность, имущество и игровые списки не подтверждены. Никаких выводов о принадлежности и статусе.</small></div></section>'
    return out
def plan_html(plan,error=None):
    if not plan:
        return '<section class="card"><h2>Следующие проверки</h2><p class="muted">Текущий план недоступен; сначала сверить проекцию.</p></section>' if error else ""
    if plan.get("schema")!="observed_research_plan.v1" or plan.get("automatic_execution") is not False:return ""
    out='<section class="card"><h2>Следующие проверки</h2><p class="muted">План из текущих свидетельств. Внешние запросы и действия не запущены.</p>'
    def task(x):
        a='<div class="fact"><strong>'+e(OP.get(x["operation"],"Проверить основание"))+'</strong><p>'+e(REASON.get(x["reason"],"Нужно дополнительное доказательство"))+'</p><small>'+e(STATE.get(x["state"],"Нужна проверка"))+'</small>'
        for url in x.get("source_urls",[])[:4]:
            if safe_url(url) or plan.get("kind")=="official_notice" and x["operation"] in ("verify_reward_list","verify_reward_observations","verify_reward_scope","verify_reward_sample","review_reward_report_conflict","review_fix_reported_reproduction","verify_fix_versions","verify_fix_scenario","verify_fix_result") and public_report_url(url):a+='<p><a href="'+e(url)+'" rel="noreferrer">Точное свидетельство / цель</a></p>'
        return a+'</div>'
    tasks=plan["tasks"]
    if not tasks:out+='<p class="muted">Нет готовых направлений в текущем наборе.</p>'
    out+=''.join(task(t) for t in tasks[:3])
    if len(tasks)>3:out+='<details class="details"><summary>Остальные шаги ('+str(len(tasks)-3)+')</summary>'+''.join(task(t) for t in tasks[3:])+'</details>'
    return out+'</section>'
