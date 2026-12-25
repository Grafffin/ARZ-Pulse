"""Private current complaint history: typed observations, never a verdict."""
from datetime import datetime,timezone
from cases.brief.reply_change import valid_reply_change,PRIORITY_WINDOW
from .tokens import e
LABELS={
"outcome_accepted":"Упомянуто принятие жалобы","outcome_rejected":"Упомянуто отклонение жалобы",
"penalty_correct":"Указано, что наказание выдано верно","penalty_removed":"Указано снятие наказания",
"penalty_error":"Упомянута ошибка в наказании","staff_action":"Упомянута мера в отношении сотрудника",
"review_closed":"Упомянуто закрытие проверки","partial":"Упомянуто частичное решение",
"procedural_review":"Упомянута дальнейшая проверка","review_no_violation":"Упомянуто отсутствие нарушения"}
def _stamp(ts):return datetime.fromtimestamp(ts,timezone.utc).strftime("%d.%m.%Y %H:%M UTC")
def history_html(card):
    x=card.get("change")
    if not valid_reply_change(x,card):return ""
    state=x["semantic_state"]
    out='<div class="notice"><strong>История выбранного ответа</strong><p>Предыдущая версия — только история. Фактическое решение не подтверждено.</p>'
    if state=="not_comparable":return out+'<p class="muted">Наблюдавшийся источник изменился, но сопоставимая новая формулировка не установлена.</p></div>'
    labels={"typed_statement_changed":"Наблюдается новая формулировка","same_typed_statement":"Типизированная формулировка осталась прежней","typed_statement_removed_only":"Часть прежних формулировок больше не извлечена"}
    out+='<p><strong>'+e(labels[state])+'</strong></p>'
    for title,ts,groups in (("Предыдущее наблюдение",x["previous_observed_at"],x["before_groups"]),("Последнее наблюдение",x["current_observed_at"],x["after_groups"])):
        out+='<div class="fact"><small>'+e(title)+' · '+e(_stamp(ts))+'</small><p>'+e("; ".join(LABELS[g] for g in groups))+'</p></div>'
    if card["as_of"]-x["current_observed_at"]>=PRIORITY_WINDOW:
        out+='<p class="muted">Последняя сопоставимая смена наблюдалась более суток назад: история сохраняется, приоритет свежей правки не начисляется.</p>'
    if x["long_observation_gap"]:
        out+='<p class="muted">Между сохранёнными наблюдениями прошло не менее суток. Это не доказательство отсутствия событий или момента правки.</p>'
    return out+'<a href="'+e(x["source_url"])+'" rel="noreferrer">Текущий точный пост</a> <small>Дата наблюдения не равна дате исправления.</small></div>'
