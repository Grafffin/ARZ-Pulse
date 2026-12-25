"""Private evidence-linked draft rendering; no publish/copy-to-external action."""
import re
from .tokens import e,badge
GROUP_LABELS={
 "original":"Исходное заявление","current_reply":"Текущий ответ","other_reply":"Другие ответы — только контекст",
 "opening":"Условия торгов","result":"Что сообщается об итогах",
 "announced_start_date":"Заявленное начало","announced_end_date":"Заявленный срок","bonus_rule":"Условия бонуса","reward_vehicle_mentioned":"Упомянутые награды","channel_promo_teaser_level":"Анонс промокода","promo_code_issued":"Сообщение о выдаче","date":"Дата доступности","changes":"Что указано в карточке обновления"}
MODALITY={
 "reported_duration_not_execution":"Срок упомянут, исполнение не подтверждено","reported_rule_not_applicability":"Пункт упомянут, применимость не проверена","current_reply_statement_not_verified_decision":"Формулировка ответа, не проверенное решение",
 "reported_start_price":"Указанная начальная цена","reported_bid_step":"Указанный шаг ставки","reported_opening_schedule_not_final":"Время из первого поста, не итоговое расписание","reported_game_object_not_ownership":"Упомянутый объект, не принадлежность","reported_round_not_verified":"Номер раунда из поста",
 "reported_winner_not_transfer":"Указанное игровое имя, не факт передачи","reported_result_amount_not_payment":"Ставка из сообщения, не подтверждённая оплата","reported_effective_date_not_publication":"Дата доступности, не дата публикации","reported_patch_statement_not_implementation":"Изменение из карточки, не проверенное внедрение","mentioned_upper_bound_not_assigned":"Верхняя граница, связь с конкретной механикой не установлена","mentioned_numeric_not_assigned":"Число из того же фрагмента, связь не установлена",
 "announced_calendar_date_not_execution":"Дата из анонса, не факт запуска","announced_conditions_not_entitlement":"Условия из поста, не подтверждение права","announced_reward_not_received":"Награда упомянута, не получена","announced_promo_not_issued":"Обещание, не факт выдачи","reported_promo_validity_unknown":"Сообщение о выдаче, актуальность неизвестна",
}
MISSING={"authority_unverified":"Полномочия автора не подтверждены","authority_at_decision_date":"Полномочия на момент решения не подтверждены","game_character_identity":"Подтверждённый игровой ID отсутствует","rule_version_at_event":"Редакция правила не установлена","appeal_link":"Связанная апелляция не установлена","asset_or_list_context":"Игровое имущество и списки не подтверждены","currency_type_unspecified":"Тип валюты не установлен","ownership_not_inferred":"Передача собственности не подтверждена","publication_date_unknown":"Дата публикации неизвестна","original_article_not_independently_checked":"Полная статья не проверена отдельно","event_execution_not_verified":"Фактическое исполнение или запуск не подтверждены","current_reply_observation":"Нет выбранного ответа","current_reply_typed_statement":"Решение в ответе не распознано","original_observation":"Нет исходного наблюдения","independent_confirmation_missing":"Нет независимого подтверждения"}
DATE_LABELS={"source_post_date":"Дата сообщения","explicit_effective_date":"Дата доступности, указанная источником"}
URL=re.compile(r"https://(?:forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/post-[1-9][0-9]{0,19}|chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+|t\.me/arizona_rpcom/[1-9][0-9]{0,9})")
MODALITY.update({"official_notice_statement_unverified":"Формулировка анонса, исполнение не подтверждено","official_notice_field_unverified":"Сведения заявлены в анонсе, не проверены"})
def draft_html(draft,error=None):
    if not draft:
        if error=="source_conflict":return '<section class="card"><h2>Черновик для редактора</h2><div class="warning" role="alert">Сведения в текущих источниках расходятся. Черновик скрыт до проверки.</div></section>'
        if error:return '<section class="card"><h2>Черновик для редактора</h2><p class="warning">Черновик недоступен. Сначала требуется сверить текущие свидетельства.</p></section>' 
        return ""
    if draft.get("schema")!="observed_editorial_draft.v1" or draft.get("publication_ready") is not False:return ""
    out='<section class="card"><div class="row"><h2>Черновик для редактора</h2>'+badge("conflict_review" if draft["state"]=="blocked" else "research_only")+'</div><p class="muted">Только атрибутированные сведения из текущей версии. Не готово к публикации.</p>'
    if draft["state"]=="blocked":
        if "notice_correction_authority_and_execution_unverified" in draft.get("missing",[]):
            return out+'<div class="warning" role="alert">Уточнение требует сверки. Черновик скрыт, действующие условия не установлены.</div></section>'
        if "notice_correction_scan_limited" in draft.get("missing",[]) and "resolve_current_source_conflict" not in draft["missing"]:
            return out+'<div class="warning" role="alert">Охват уточнений ограничен. Черновик скрыт до сверки действующих условий.</div></section>'
        return out+'<div class="warning" role="alert">Сведения расходятся. Текст скрыт до проверки актуальных свидетельств.</div></section>'
    if not draft["sentences"]:
        return out+'<p class="muted">Пока недостаточно прямых утверждений для черновика.</p></section>'
    group=None
    for s in draft["sentences"]:
        if group!=s["group"]:
            group=s["group"];out+='<h3>'+e(GROUP_LABELS.get(group,"Сведения источника"))+'</h3>'
        out+='<div class="fact"><p>'+e(s["text"])+'</p><small>'+e(MODALITY.get(s["modality"],"Атрибутированное наблюдение"))+' · '+e(DATE_LABELS.get(s["date_kind"],"Дата источника"))+': '+e(s["source_date"])+'</small>'
        url=s["source_url"]
        if isinstance(url,str) and URL.fullmatch(url):out+='<p><a href="'+e(url)+'" rel="noreferrer">Точное свидетельство</a></p>'
        out+='</div>'
    if draft.get("unsupported_facts") or draft.get("omitted_facts"):
        out+='<p class="warning">Часть сведений не входит в этот шаблон. Сверьте полную карточку перед редактурой.</p>'
    caveats=[MISSING[k] for k in draft.get("missing",[]) if k in MISSING]
    if caveats:out+='<div class="notice"><strong>Не установлено</strong><ul class="mutedlist">'+''.join('<li>'+e(x)+'</li>' for x in dict.fromkeys(caveats))+'</ul></div>'
    out+='<p class="muted">Остальные ограничения доступны в разделе проверок. Публикация отключена.</p></section>' 
    return out
