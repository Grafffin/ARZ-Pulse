"""Read-only projection of the authenticated human brief. No model inputs."""
import re
from .complaint_desk import _lead
from .sample_plan import FORUM


def current_lead(brief, now):
    eid = brief.get('event_id', '')
    if brief.get('kind') != 'complaint' or not re.fullmatch(r'forum:[1-9][0-9]{0,19}', eid):
        return None
    tid = eid.split(':')[1]
    root = 'https://forum.arizona-rp.com/threads/' + tid + '/'
    case = brief.get('forum_case_timeline') or {}
    rev = brief['revision']
    hold = dict(url=root, revision=rev, timeline=[], next_check='revision',
                publication_ready=False, authority_verified=False, sanction_verified=False)
    if (brief.get('publication_ready') is not False or brief.get('forum_recheck_pending')
            or brief.get('truncated_sources') is not False
            or brief.get('verification') not in ('reply_available', 'needs_review')):
        return hold
    records = [r for r in brief.get('source_records', [])
               if r.get('provider') in ('forum_thread', 'forum_candidate')]
    if not records:
        return dict(hold, next_check='scope')
    for record in records:
        match = FORUM.fullmatch(record.get('url') or '')
        if not match or match[1] != tid:
            return dict(hold, next_check='scope')
    if not case:
        return dict(hold, next_check='original')
    if (case.get('method') != 'forum_case_timeline_v1' or case.get('publication_ready') is not False
            or not any(r.get('revision') == case.get('source_revision') for r in records)
            or len(case['posts']) > 4):
        return hold
    if case.get('outcome_conflict'):
        return dict(hold, next_check='conflict')
    observations = []
    selected = 0
    for post in case['posts']:
        if post.get('observed_current_revision') is not True:
            return hold
        reply = post['role'] == 'reply_statement'
        if reply and post.get('selected_reply'):
            selected += 1
        # Earlier replies provide context, never the current disposition.
        facts = post['facts']
        if reply and not post.get('selected_reply'):
            facts = [f for f in facts if f['kind'] in
                     ('rule_reference_mentioned', 'penalty_duration_mentioned')]
        observations.append(dict(url=post['url'], role=post['role'], date=post['source_date'],
            date_kind='source_post_date', source_token=post['source_token'],
            representation=post['shape'], facts=facts,
            reply_diagnostics=dict(crosscheck=post['status_crosscheck'], comparison=post['comparison'])))
    if selected > 1 or (selected and case.get('phase') != 'done'):
        return hold
    item = dict(case_revision=rev, links=[dict(url=root)], observations=observations,
                truncated=False, source_gate=brief['verification'], publication_ready=False)
    card = _lead(item, now, current_timeline=True)
    if not card:
        return dict(hold, next_check='scope')
    if card['next_check'] == 'authority' and not case.get('thread_closed'):
        return hold
    return card
