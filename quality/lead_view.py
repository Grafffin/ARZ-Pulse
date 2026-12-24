"""Escaped HTML fragment for one private complaint lead. No network or raw text."""
from datetime import datetime, timezone
from html import escape

from .complaint_desk import ACTIONS, LABELS
from .sample_plan import FORUM, _date, _fact

PENALTIES = {'ban':'блокировка', 'mute':'мут', 'jail':'деморган', 'warn':'предупреждение'}
UNITS = {'days':'дн.', 'hours':'ч', 'minutes':'мин'}
REPLIES = {
    'accepted_mentioned':'жалоба принята', 'approved_mentioned':'жалоба одобрена',
    'rejected_mentioned':'жалоба отклонена', 'denied_mentioned':'отказано',
    'penalty_correct':'наказание сочли обоснованным', 'penalty_removed':'наказание сняли',
    'penalty_error':'ошибка при назначении наказания', 'staff_action':'меры в отношении сотрудника',
    'review_no_violation':'нарушений не выявили', 'partial':'частичное удовлетворение жалобы',
}


def _mention(fact, reply):
    kind, value = fact.get('kind'), fact.get('value')
    if kind not in LABELS or not _fact(kind, value):
        return ''
    if kind == 'penalty_duration_mentioned':
        penalty, amount, unit = value.split(':')
        return f'Упоминается {PENALTIES[penalty]} на {amount} {UNITS[unit]}'
    if kind == 'rule_reference_mentioned':
        return 'Пункт правил ' + value
    if reply and value in REPLIES:
        return 'Смысл ответа по тексту — ' + REPLIES[value]
    return ''


def render(card):
    root = FORUM.fullmatch(card['url'])
    if (not root or root[2] or card.get('next_check') not in ACTIONS or
            any(card.get(k) is not False for k in ('publication_ready','authority_verified','sanction_verified'))):
        raise ValueError('invalid_research_lead')
    parts = ['<section class="complaint-lead"><h3>Жалоба · <a target="_blank" rel="noopener noreferrer" href="'
             + escape(card['url']) + '">Тема №' + root[1] + ' ↗</a></h3>',
             '<p class="warn">Наказание и полномочия автора ответа не подтверждены.</p>']
    if not card['timeline']:
        parts.append('<p>Нет проверяемой хронологии.</p>')
    for row in card['timeline']:
        match = FORUM.fullmatch(row['url'])
        date = _date(row['date'])
        if (not match or match[1] != root[1] or not match[2] or not date or
                row['role'] not in ('original_statement','reply_statement')):
            raise ValueError('invalid_lead_source')
        stamp = datetime.fromisoformat(date.replace('Z','+00:00'))
        if stamp.tzinfo is None:
            raise ValueError('ambiguous_lead_date')
        reply = row['role'] == 'reply_statement'
        label = 'Ответ' if reply else 'Исходное заявление'
        formatted = stamp.astimezone(timezone.utc).strftime('%d.%m.%Y %H:%M UTC')
        notes = dict.fromkeys(filter(None, (_mention(f,reply) for f in row['mentions'])))
        parts.append('<div class="source"><a target="_blank" rel="noopener noreferrer" href="'
                     + escape(row['url']) + '">' + label + '</a> · <small>' + formatted
                     + '</small><p>' + escape(' · '.join(notes) or 'Факты пока не выделены') + '</p></div>')
    parts.append('<p><b>Дальше</b> · ' + escape(ACTIONS[card['next_check']]) + '</p>'
                 '<small>Нет данных об игровом персонаже, его статусе, имуществе и записях в ЧС или ЧСП.</small></section>')
    return ''.join(parts)
