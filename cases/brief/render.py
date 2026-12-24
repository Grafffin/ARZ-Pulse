"""Private, escaped Russian CaseV1 fixture card. No scripts or remote assets."""
import datetime, html, json
from . import validate_packet
E=lambda v:html.escape(str(v),quote=True)
STATUS={'reported':'Слова источника','verified':'Подтверждено в тесте','disputed':'Есть расхождение','withdrawn':'Отозвано','superseded':'Заменено'}
LABEL={'sanction':'Сообщение о наказании','decision':'Формулировка ответа','appeal':'Обжалование','rule':'Правило','role':'Игровая роль','achievement':'Достижение','asset_relation':'Игровой объект','asset_valuation':'Оценка объекта','list_entry':'Игровой список','alias_change':'Смена игрового имени','community_reaction':'Реакция','video_pointer':'Указатель на видео'}
PHASE={'allegation':'Заявление','response':'Ответ','decision':'Решение / заявление о решении','appeal':'Апелляция','correction':'Уточнение','context':'Контекст','reaction':'Реакция'}
D={'ban':'блокировка','mute':'мут','jail':'деморган','warn':'предупреждение','other':'другое','unknown':'неизвестно','minutes':'мин','hours':'ч','days':'дн','permanent':'бессрочно','imposed':'назначено','upheld':'оставлено в силе','changed':'изменено','revoked':'отменено','rejected':'отклонено','accepted':'принято','partial':'частично','procedural':'процедурное','no_decision':'решение отсутствует','filed':'подана','acknowledged':'получена','reviewing':'рассматривается','resolved':'рассмотрена','withdrawn':'отозвана','owned':'владение','rented':'аренда','listed':'выставлено','bid':'ставка','won_auction':'итог аукциона','transferred':'передача'}
WHY={'novelty':'Новый сигнал','impact':'Игровые последствия','stage_change':'Изменение стадии','explainer_value':'Есть что объяснить','verified_game_context':'Подтверждённый игровой контекст','audience_signal':'Реакция аудитории','duplicate_penalty':'Повтор'}
def _ts(x):
    v=x.get('utc');return datetime.datetime.fromtimestamp(v,datetime.timezone.utc).strftime('%d.%m.%Y %H:%M UTC') if v is not None else 'дата неизвестна'
def _value(c):
    v=c['value'];p=c['predicate']
    if p=='sanction':return D.get(v['kind'],v['kind'])+(' · '+str(v['duration_value'])+' '+D.get(v['duration_unit'],'') if v['duration_value'] else ' · '+('бессрочно' if v['duration_unit']=='permanent' else 'срок не указан'))+((' · '+v['reason_game']) if v['reason_game'] else '')
    if p=='decision':return D.get(v['outcome'],v['outcome'])+' · '+('по санкции' if v['scope']=='sanction' else 'по жалобе' if v['scope']=='complaint' else 'область неизвестна')
    if p=='appeal':return D.get(v['state'],v['state'])
    if p=='role':return v['role_game']+(' · '+v['organization'] if v['organization'] else '')
    if p=='asset_relation':return str(v['asset_label'] or v['asset_type'])+' · '+D.get(v['relation'],v['relation'])
    if p=='asset_valuation' and c['state'] in ('withdrawn','superseded'):
        return 'оценка больше не используется'
    if p=='asset_valuation':return v['low']+'–'+v['high']+' '+v['currency']+' · '+v['basis']
    if p=='list_entry':return v['list_label']+' · '+v['scope']+' · '+v['state']
    if p=='rule':return v['rule_id']+' · редакция: '+str(v['version'] or 'неизвестна')
    if p=='community_reaction':return str(v['kind'])
    if p=='video_pointer':return 'Прямая ссылка / кандидат; содержание не проверено'
    if p=='alias_change':return 'Указано изменение игрового псевдонима (имена скрыты)'
    if p=='achievement':return v['label']
    return 'Контекст'

def case_card_html(packet, current_tokens):
    validate_packet(packet,current_tokens)
    ev={e['id']:e for e in packet['evidence']};cl={c['id']:c for c in packet['claims']};s=packet['scores']
    def links(refs):return ' '.join('<a href="'+E(ev[r]['source_url'])+'" target="_blank" rel="noopener noreferrer">Источник '+E(r.split(':')[-1])+'</a>' for r in refs)
    def score(x):return '—' if x is None else str(x)
    body='<!doctype html><html lang=ru><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>CaseV1 · стенд</title><style>body{background:#10151f;color:#ebf0fa;font:16px system-ui;margin:0}main{max-width:1000px;margin:auto;padding:25px}section,article{background:#192231;border:1px solid #303d52;border-radius:14px;padding:16px;margin:12px 0}h1{font-size:clamp(22px,4vw,34px);margin-bottom:6px}h2{font-size:20px}.muted{color:#aab8ce}.warn{color:#ffd08b}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px}.stat{padding:14px;background:#232f43;border-radius:10px}.stat b{display:block;font-size:25px}a{color:#8dc8ff}p{overflow-wrap:anywhere}small{color:#aab8ce}</style><main>'
    body+='<h1>Событие · проверка редактором</h1><p class="warn">Синтетический стенд CaseV1. Это не настоящая блокировка и не готовая публикация.</p>'
    body+='<p class="muted">'+E(packet['case_id'])+' · ревизия '+E(packet['revision'])+' · '+E(packet['server']['label'] if packet['server'] else 'сервер не установлен')+'</p>'
    body+='<div class="grid">'+''.join('<div class="stat">'+E(label)+'<b>'+E(score(s[k]))+'</b></div>' for label,k in [('Интерес','news_value'),('Хайп','hype'),('Уверенность','confidence')])+'</div>'
    body+='<section><h2>Что произошло и почему интересно</h2><p>Статус: '+E({'watch':'Наблюдать','research':'Нужно исследование','draft':'Черновик для редактора','skip':'Пропустить'}[packet['decision']['state']])+'</p>'
    for n in packet['news_reasons']:body+='<p>'+E(WHY.get(n['axis'],n['axis']))+' · '+E(n['weight_points'])+' баллов '+links(n['evidence_refs'])+'</p>'
    body+='</section><section><h2>Хронология</h2>'
    for t in packet['timeline']:
        body+='<article><small>'+E(_ts(t['occurred_at']))+' · '+E(PHASE[t['phase']])+'</small>'
        for r in t['claim_refs']:
            c=cl[r];body+='<p><b>'+E(LABEL[c['predicate']])+': '+E(_value(c))+'</b> · '+E(STATUS[c['state']])+'</p><p>'+links(c['evidence_refs'])+'</p>'
        body+='</article>'
    body+='</section><section><h2>Чего не хватает</h2>'
    for m in packet['missing']:body+='<p>'+E(m['field'])+' · '+E(m['reason'])+' '+links(m['evidence_refs'])+'</p>'
    for c in packet['conflicts']:body+='<p class="warn">Расхождение · '+E(c['kind'])+' '+links(c['evidence_refs'])+'</p>'
    for n in packet['next_checks']:body+='<p>'+E(n['reason'])+'</p>'
    return body+'</section></main></html>'
