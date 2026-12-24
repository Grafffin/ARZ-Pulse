"""Private, offline leads from bounded Q2 snapshots. No app, DB or network."""
import datetime as dt
import json
import sys
from collections import Counter
from pathlib import Path

from .sample_plan import FORUM, TOKEN, _date, _fact

LABELS = {
    'penalty_duration_mentioned': 'Упомянут срок наказания',
    'rule_reference_mentioned': 'Указан пункт правил',
    'outcome_phrase_mentioned': 'Есть формулировка результата жалобы',
    'administrative_statement_mentioned': 'Есть формулировка ответа администрации',
}
ACTIONS = {
    'scope': 'Сверить тему и версии сообщений',
    'revision': 'Перепроверить текущую ревизию и расхождения',
    'original': 'Получить исходное заявление',
    'reply': 'Найти прямой ответ в теме',
    'extract': 'Сверить текст и видимую версию ответа',
    'conflict': 'Сверить противоречащие сведения и проверить возможный пересмотр',
    'authority': 'Проверить полномочия на дату ответа, апелляцию и отмену',
}


def _lead(item, now, *, current_timeline=False):
    links = item['links']
    observations = item['observations']
    if not links or len(links)>6 or len(observations)>4:
        return None
    roots = [FORUM.fullmatch(x['url']) for x in links + observations]
    if not all(roots) or len({m[1] for m in roots}) != 1:
        return None
    url = 'https://forum.arizona-rp.com/threads/' + roots[0][1] + '/'
    revision = item['case_revision']
    if type(revision) is not int or revision < 1:
        raise ValueError('bad_revision')
    card = dict(url=url, revision=revision, timeline=[], next_check='revision',
                publication_ready=False, authority_verified=False, sanction_verified=False)
    if (item.get('truncated') is not False or item['source_gate'] not in
            ('needs_review','reply_available') or item.get('publication_ready') is not False):
        return card
    rows = {}
    for o in observations:
        role = o['role']
        date = _date(o['date'])
        if (role not in ('original_statement','reply_statement') or
                not FORUM.fullmatch(o['url'])[2] or o['url'] in rows or
                not TOKEN.fullmatch(o['source_token'])):
            return dict(card, next_check='scope')
        if not date or o['date_kind']!='source_post_date':
            return card
        parsed = dt.datetime.fromisoformat(date.replace('Z','+00:00'))
        # The live transaction binds each post to the current source revision.
        # It provides no fetch timestamp. Only enforce the source-date window
        # there. Offline exports must additionally pass the observation bound.
        seen = now if current_timeline else o['observed_at']
        if (parsed.tzinfo is None or type(seen) is not int or
                not now-604800 <= parsed.timestamp() <= seen <= now):
            return card
        reply = role=='reply_statement'
        diag = o.get('reply_diagnostics', {})
        if reply and (diag.get('crosscheck') in ('changed','invalid') or
                      diag.get('comparison')=='conflicting_labels'):
            return card
        facts = []
        if o['representation']=='both':
            for f in o['facts']:
                kind = f['kind']
                if kind not in LABELS or not _fact(kind,f['value']):
                    continue
                if kind in ('outcome_phrase_mentioned','administrative_statement_mentioned'):
                    if not reply or diag.get('crosscheck')!='same' or diag.get('comparison')!='same_label':
                        continue
                facts.append(dict(kind=kind, label=LABELS[kind], value=f['value']))
        rows[o['url']] = dict(url=o['url'], token=o['source_token'], role=role,
                              at=parsed.timestamp(), date=date, mentions=facts)
    timeline = sorted(rows.values(),key=lambda x:(x['at'],x['url']))
    originals = [x for x in timeline if x['role']=='original_statement']
    replies = [x for x in timeline if x['role']=='reply_statement']
    if len(originals)>1 or (originals and replies and replies[0]['at']<originals[0]['at']):
        return card
    # Offline exports lack a selected reply and a reliable listing prefix.
    # Never resolve competing statements by iteration order or recency.
    terms={f['value'] for x in replies for f in x['mentions'] if f['kind'] in
           ('outcome_phrase_mentioned','administrative_statement_mentioned')}
    if ((terms & {'accepted_mentioned','approved_mentioned','partial'} and
         terms & {'rejected_mentioned','denied_mentioned'}) or
            ('penalty_correct' in terms and terms & {'penalty_removed','penalty_error'})):
        return dict(card,next_check='conflict')
    decision = any(f['kind'] in ('outcome_phrase_mentioned','administrative_statement_mentioned')
                   for x in replies for f in x['mentions'])
    card.update(timeline=timeline, next_check='original' if not originals else
                'reply' if not replies else 'authority' if decision else 'extract')
    return card


def desk(pages):
    if not 1<=len(pages)<=5:
        raise ValueError('page_count')
    # One snapshot per thread, even across sampling seeds. Never backfill
    # a gap from an older revision or resolve ties by input order.
    current = {}
    excluded_at = {}
    skipped = 0
    now = max(p['as_of'] for p in pages)
    for page in pages:
        stamp = page['as_of']
        if (type(stamp) is not int or not 0<stamp<4102444800 or
                page.get('publication_ready') is not False or len(page['items'])>60 or
                page['method'] not in ('q2_bounded_read_only_sample_v1','q2_bounded_read_only_sample_v2')):
            raise ValueError('invalid_page')
        for item in page['items']:
            if item['kind']!='complaint':
                continue
            card = _lead(item,stamp)
            if card is None:
                # A malformed new observation must not resurrect an older
                # decision. Only explicit thread links can revoke a card.
                for link in item['links']:
                    match = FORUM.fullmatch(link['url'])
                    if match and not match[2]:
                        root = match[0]
                        excluded_at[root] = max(stamp, excluded_at.get(root, 0))
                skipped += 1
                continue
            url = card['url']
            card['as_of'] = stamp
            if stamp < now-604800 or any(x['at']<now-604800 for x in card['timeline']):
                card.update(timeline=[],next_check='revision')
            old = current.get(url)
            if old and old['as_of'] == stamp and old != card:
                card.update(timeline=[],next_check='revision',revision=None)
            if not old or stamp>=old['as_of']:
                current[url] = card
    for c in current.values():
        if excluded_at.get(c['url'], 0) >= c['as_of']:
            c.update(as_of=excluded_at[c['url']], timeline=[], revision=None, next_check='scope')
        c['action'] = ACTIONS[c['next_check']]
        kinds = {m['kind'] for x in c['timeline'] for m in x['mentions']}
        c['reasons'] = [LABELS[k] for k in sorted(kinds)]
    cards = sorted(current.values(),key=lambda c:(
        c['next_check']!='authority', -len(c['reasons']), -c['as_of'], c['url']))
    return dict(cards=cards, checks=dict(Counter(c['next_check'] for c in cards)),
                excluded_scope=skipped, publication_ready=False, model_used=False)


if __name__ == '__main__':
    if not 1<=len(sys.argv[1:])<=5:
        raise SystemExit('python -m quality.complaint_desk PAGE.json [PAGE2.json ...]')
    print(json.dumps(desk([json.loads(Path(p).read_text(encoding='utf8'))
                           for p in sys.argv[1:]]), ensure_ascii=False, indent=2))
