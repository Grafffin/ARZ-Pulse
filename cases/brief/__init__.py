"""CaseV1 private editor pilot. Pure local assembly; no network or publication.
Source-level extraction belongs to K1/K2. K4 never promotes a source claim.
"""
from __future__ import annotations
import copy
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

SCHEMA = Path(__file__).resolve().parents[2] / 'contracts' / 'case_v1.schema.json'
MAX_BYTES = 250_000
SECTION_PREDICATES = {
    'sanction': {'sanction', 'decision'}, 'appeal': {'appeal'},
    'rule_version': {'rule'}, 'roles': {'role', 'achievement'},
    'assets': {'asset_relation', 'asset_valuation'}, 'list_entries': {'list_entry'},
}

def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


def case_id(anchor):
    if not isinstance(anchor, str) or not re.fullmatch(r'[a-z][a-z0-9_.:-]{2,95}', anchor):
        raise ValueError('anchor_invalid')
    return 'case:' + digest(['case.v1', anchor])[:32]


def _unique(items, key):
    out = {}
    for item in items:
        k = item.get(key)
        if not isinstance(k, str):
            raise ValueError('invalid_id')
        if k in out and out[k] != item:
            raise ValueError('conflicting_duplicate_id:' + k)
        out[k] = copy.deepcopy(item)
    return out


def _set_refs(items):
    return sorted(set(items))


def _is_safe_url(ev, mode):
    url = ev['source_url']
    u = urlsplit(url)
    if u.scheme != 'https' or u.username is not None or u.password is not None or u.query or u.fragment:
        return False
    if mode == 'synthetic':
        return u.netloc == 'example.invalid' and u.path.startswith('/fixture/')
    h = u.netloc.lower()
    if ev['provider'] == 'forum':
        return h == 'forum.arizona-rp.com' and bool(re.fullmatch(r'/threads/[1-9][0-9]{0,19}/(?:post-[1-9][0-9]{0,19}/?)?', u.path))
    if ev['provider'] == 'telegram':
        return h == 't.me' and bool(re.fullmatch(r'/[A-Za-z][A-Za-z0-9_]{2,63}/[1-9][0-9]{0,9}', u.path))
    # Future exact YouTube (query v) / provider-specific links cannot use this
    # provisional live validator. Production adapter not enabled in K4.
    return False


def _active_refs(claim, evidence):
    return bool(claim['evidence_refs']) and all(evidence[r]['state']=='current' for r in claim['evidence_refs'])


def _attested(claim, evidence):
    # No promotion: authority evidence must itself be current and a distinct
    # source record. Whether it proves authority is decided by the source
    # adapter + editor, never by an arbitrary title or reply wording.
    for e in (evidence[r] for r in claim['evidence_refs']):
        if e['authority']=='attested_at_event' and e['authority_refs'] and all(
            q != e['id'] and evidence.get(q, {}).get('state')=='current' for q in e['authority_refs']):
            return True
    return False


def _owned_at(price, rows):
    when = price['occurred_at']['utc']
    if when is None:
        return False
    for row in rows:
        if row['predicate'] != 'asset_relation' or row['state'] != 'verified':
            continue
        if row['subject'] != price['subject'] or row['server_key'] != price['server_key']:
            continue
        value = row['value']
        if value['relation'] != 'owned' or any(
                value[k] != price['value'][k] for k in ('asset_type', 'asset_game_id')):
            continue
        start, end = row['valid_from']['utc'], row['valid_to']['utc']
        if start is not None and start <= when and (end is None or when <= end):
            return True
    return False


def _schema_check(packet):
    # Staging dependency only. Missing jsonschema or schema fails closed; do
    # not import this module from production while feature is disabled.
    from jsonschema import Draft202012Validator
    schema = json.loads(SCHEMA.read_text(encoding='utf-8'))
    Draft202012Validator(schema).validate(packet)


def validate_packet(packet, current_tokens):
    """Structural + essential semantic gates for the offline assembly.
    current_tokens is an explicit trusted snapshot mapping doc_key -> token.
    Only synthetic mode is enabled here; never accept a fixture as live data.
    """
    if len(json.dumps(packet, ensure_ascii=False, allow_nan=False).encode('utf-8')) > MAX_BYTES:
        raise ValueError('packet_too_large')
    _schema_check(packet)
    if packet['mode'] != 'synthetic':
        raise ValueError('live_adapter_not_approved')
    if not isinstance(current_tokens, dict):
        raise ValueError('current_tokens_required')
    if packet['case_id'] != case_id(packet['trigger']['anchor']):
        raise ValueError('case_anchor_mismatch')
    evidence = _unique(packet['evidence'], 'id')
    claims = _unique(packet['claims'], 'id')
    if len(evidence) != len(packet['evidence']) or len(claims) != len(packet['claims']):
        raise ValueError('duplicate_record')
    def evrefs(refs):
        if any(r not in evidence for r in refs): raise ValueError('unknown_evidence_ref')
    def clrefs(refs):
        if any(r not in claims for r in refs): raise ValueError('unknown_claim_ref')
    def reject_cycles(graph):
        done=set(); active=set()
        def walk(k):
            if k in active:raise ValueError('reference_cycle')
            if k in done:return
            active.add(k)
            for q in graph.get(k,[]):walk(q)
            active.remove(k);done.add(k)
        for k in graph:walk(k)
    reject_cycles({k:e['authority_refs'] for k,e in evidence.items()});reject_cycles({k:c['supersedes'] for k,c in claims.items()})
    for e in evidence.values():
        if not _is_safe_url(e, packet['mode']): raise ValueError('unsafe_source_url')
        if e['observed_at'] > packet['as_of'] or (e['published_at']['utc'] is not None and e['published_at']['utc'] > e['observed_at']):
            raise ValueError('source_time_conflict')
        if e['state']=='current' and current_tokens.get(e['doc_key']) != e['revision_token']:
            raise ValueError('source_revision_stale')
        evrefs(e['authority_refs'])
        if e['id'] in e['authority_refs']:raise ValueError('self_authority')
        if e['authority']=='attested_at_event' and any(evidence[r]['state']!='current' for r in e['authority_refs']):raise ValueError('authority_evidence_inactive')
        loc=e['locator']
        if loc['kind']=='text_span' and (loc['start'] is None or loc['end'] is None or loc['end']<=loc['start']):
            raise ValueError('invalid_locator')
        if loc['kind']=='structured_field' and not loc['field']:
            raise ValueError('invalid_locator')
    evrefs(packet['trigger']['evidence_refs'])
    server=packet.get('server');char=packet.get('character_ref')
    if server:evrefs(server['evidence_refs'])
    if char:evrefs(char['evidence_refs'])
    if char and char['game_id'] is not None and (not server or char['method']!='stable_game_id'):
        raise ValueError('identity_scope_unresolved')
    subjects = {x['ref'] for x in packet['participants']}
    if len(subjects)!=len(packet['participants']):raise ValueError('duplicate_participant')
    for x in packet['participants']:evrefs(x['evidence_refs'])
    if char and char['ref'] not in subjects:raise ValueError('unknown_subject')
    for c in claims.values():
        evrefs(c['evidence_refs']);evrefs(c['refuting_refs']);clrefs(c['supersedes'])
        if c['id'] in c['supersedes']:raise ValueError('self_supersession')
        if c['subject'] not in subjects:raise ValueError('unknown_subject')
        if c['server_key'] is not None and (not server or c['server_key']!=server['key']):raise ValueError('claim_server_mismatch')
        for t in ('occurred_at','valid_from','valid_to'):
            if t=='occurred_at' and c[t]['utc'] is not None and c[t]['utc']>packet['as_of']:raise ValueError('future_occurrence')
        a,b=c['valid_from']['utc'],c['valid_to']['utc']
        if a is not None and b is not None and a>b:raise ValueError('invalid_validity_period')
        if c['state'] in ('reported','verified','disputed') and all(evidence[r]['state'] in ('withdrawn','unavailable') for r in c['evidence_refs']):raise ValueError('active_on_withdrawn_evidence')
        if c['state']=='verified':
            if not _active_refs(c,evidence):raise ValueError('verified_stale_evidence')
            if c['modality'] in ('allegation','opinion','reference','announced'):raise ValueError('verified_nonfact')
            if c['predicate'] in ('sanction','decision','rule','role','achievement','asset_relation','list_entry','alias_change') and not _attested(c,evidence):
                raise ValueError('verified_authority_missing')
        if c['predicate'] in ('role','achievement','asset_relation','asset_valuation','list_entry','alias_change'):
            if not char or char['method']!='stable_game_id' or not char['game_id'] or c['subject']!=char['ref'] or not server or c['server_key']!=server['key']:
                raise ValueError('context_identity_unresolved')
        v=c['value'];pred=c['predicate'];t=c['occurred_at']['utc']
        if pred=='sanction':
            if (v['duration_unit'] in ('permanent',None) and v['duration_value'] is not None) or (v['duration_unit'] in ('minutes','hours','days') and v['duration_value'] is None):raise ValueError('duration_invalid')
        if pred=='rule' and v['comparison'] in ('consistent','apparent_discrepancy'):
            f,until=v['effective_from']['utc'],v['effective_to']['utc']
            if v['version'] is None or t is None or f is None or f>t or until is not None and until<t:raise ValueError('rule_version_not_effective')
        if pred=='alias_change' and v['game_id']!=char['game_id']:raise ValueError('alias_id_mismatch')
        if pred=='asset_valuation':
            if int(v['low'])>int(v['high']):raise ValueError('valuation_range_invalid')
            if v['basis']=='comparable_completed_sale' and v['sample_count'] is None:raise ValueError('valuation_comparables_missing')
            if c['state'] not in ('withdrawn','superseded') and not _owned_at(c,claims.values()):
                raise ValueError('valuation_without_ownership')
        if pred=='list_entry' and v['state']=='included' and c['state']=='verified' and b is not None and b<packet['as_of']:raise ValueError('expired_list_current')
        if c['state']=='verified' and pred in ('sanction','decision'):
            for prior in c['supersedes']:
                old=claims[prior]
                if old['subject']!=c['subject'] or old['server_key']!=c['server_key'] or old['state'] not in ('superseded','withdrawn') or (t is not None and old['occurred_at']['utc'] is not None and t<old['occurred_at']['utc']):raise ValueError('supersession_invalid')
    for section,predicates in SECTION_PREDICATES.items():
        clrefs(packet[section]);
        if any(claims[x]['predicate'] not in predicates for x in packet[section]):raise ValueError('section_predicate_mismatch')
    timeline_refs=[];last=-1;unknown=False
    for t in packet['timeline']:
        clrefs(t['claim_refs']);timeline_refs.extend(t['claim_refs']);stamp=t['occurred_at']['utc']
        if stamp is None:unknown=True
        elif unknown or stamp<last:raise ValueError('timeline_order')
        elif stamp is not None:last=stamp
    if len(set(timeline_refs))!=len(timeline_refs) or set(timeline_refs)!=set(claims):raise ValueError('timeline_claim_coverage')
    for c in packet['conflicts']:clrefs(c['claim_refs']);evrefs(c['evidence_refs'])
    for m in packet['missing']:evrefs(m['evidence_refs'])
    for n in packet['news_reasons']:
        clrefs(n['claim_refs']);evrefs(n['evidence_refs'])
        if n['weight_points']>0 and not (n['claim_refs'] or n['evidence_refs']):raise ValueError('unsupported_news_reason')
    for n in packet['next_checks']:evrefs(n['evidence_refs'])
    if packet['decision']['state']=='draft':
        if any(c['state']=='unresolved' for c in packet['conflicts']):raise ValueError('draft_conflicts')
        if any(evidence[r]['state']!='current' for r in packet['trigger']['evidence_refs']):raise ValueError('draft_stale_anchor')
        if not any(c['predicate']=='decision' and c['state']=='verified' and c['value']['scope']=='sanction' and c['value']['outcome'] in ('imposed','upheld','changed','revoked') for c in claims.values()):raise ValueError('draft_unverified_decision')
    return packet


def assemble_case(*, metadata, parts, current_tokens, revision=1):
    """Combine K1/K2 results. Strict fixture-only mode; no input promotion.
    Current token map and all evidence supplied by explicit caller.
    """
    if metadata.get('mode')!='synthetic':raise ValueError('live_adapter_not_approved')
    p = {k: copy.deepcopy(metadata[k]) for k in ('mode','as_of','server','character_ref','participants','trigger')}
    p.update(schema_version='case.v1',case_id=case_id(p['trigger']['anchor']),revision=revision,publication_ready=False)
    evidence=_unique([*metadata.get('evidence',[]),*[e for r in parts for e in r.get('evidence',[])]],'id')
    claims=_unique([c for r in parts for c in r.get('claims',[])],'id')
    # A formerly supported price may lose its ownership proof independently
    # of the price source. Never silently accept a price supplied without proof.
    supported = [c for c in claims.values() if c['predicate']=='asset_valuation'
                 and c['state'] in ('verified','reported','disputed')
                 and _owned_at(c, claims.values())]
    for e in evidence.values():
        if e['state']=='current' and current_tokens.get(e['doc_key'])!=e['revision_token']:e['state']='withdrawn'
    for e in evidence.values():
        if e['authority']=='attested_at_event' and (not e['authority_refs'] or any(evidence.get(r,{}).get('state')!='current' for r in e['authority_refs'])):
            e['authority']='unverified';e['authority_refs']=[]
    for c in claims.values():
        if any(evidence.get(r,{}).get('state')!='current' for r in c['evidence_refs']):c['state']='withdrawn'
        elif c['state']=='verified' and c['predicate'] in ('sanction','decision','rule','role','achievement','asset_relation','list_entry','alias_change') and not _attested(c,evidence):c['state']='reported'
    for price in supported:
        if not _owned_at(price, claims.values()):
            price['state'] = 'withdrawn'
    p['evidence']=list(sorted(evidence.values(),key=lambda x:x['id']));p['claims']=list(sorted(claims.values(),key=lambda x:x['id']))
    for section,predicates in SECTION_PREDICATES.items():p[section]=sorted(c['id'] for c in p['claims'] if c['predicate'] in predicates)
    phases={'sanction':'allegation','decision':'decision','appeal':'appeal','community_reaction':'reaction'}
    p['timeline']=[]
    for c in sorted(p['claims'],key=lambda x:(x['occurred_at']['utc'] is None,x['occurred_at']['utc'] or 0,x['id'])):
        phase='correction' if c['modality']=='correction' else 'allegation' if c['modality']=='allegation' else phases.get(c['predicate'],'context')
        p['timeline'].append(dict(phase=phase,occurred_at=c['occurred_at'],claim_refs=[c['id']]))
    def union(field):
        found={digest(row):copy.deepcopy(row) for r in parts for row in r.get(field,[])}
        return [found[k] for k in sorted(found)]
    p['missing']=union('missing');p['conflicts']=union('conflicts')
    if any(price['state']=='withdrawn' for price in supported):
        p['missing'].append(dict(field='assets.valuation', reason='stale', evidence_refs=[]))
    live=[c for c in p['claims'] if c['state'] in ('reported','verified','disputed')]
    actual=[c for c in live if c['predicate']=='decision' and c['state']=='verified' and c['value']['scope']=='sanction' and c['value']['outcome'] in ('imposed','upheld','changed','revoked')]
    unresolved=any(x['state']=='unresolved' for x in p['conflicts'])
    reasons=[]
    def reason(axis,points,cs):
        if cs:reasons.append(dict(axis=axis,weight_points=points,claim_refs=sorted(c['id'] for c in cs)[:12],evidence_refs=_set_refs(r for c in cs for r in c['evidence_refs'])[:12]))
    reason('stage_change',15,[c for c in live if c['predicate']=='decision' and c['value']['outcome'] in ('changed','revoked')])
    reason('explainer_value',10,[c for c in live if c['predicate'] in ('appeal','rule')])
    reason('novelty',10,[c for c in live if c['predicate']=='sanction'])
    reason('verified_game_context',10,[c for c in live if c['predicate'] in ('role','achievement','asset_relation') and c['state']=='verified'])
    p['news_reasons']=reasons;p['scores']=dict(news_value=sum(x['weight_points'] for x in reasons) if reasons else None,hype=None,confidence=None)
    if unresolved:state='research';codes=['unresolved_conflict']
    elif actual and all(evidence.get(r,{}).get('state')=='current' for r in p['trigger']['evidence_refs']):state='draft';codes=['verified_current_decision_private_review']
    elif live:state='research';codes=['no_verified_decision']
    else:state='watch';codes=['no_current_claim']
    p['decision']=dict(state=state,reason_codes=codes)
    from cases.research.plan import research_checks
    p['next_checks']=research_checks(p,capabilities=("local_index",))
    p['input_digest']=digest({k:v for k,v in p.items() if k not in ('as_of','revision','input_digest')})
    return validate_packet(p,current_tokens)
