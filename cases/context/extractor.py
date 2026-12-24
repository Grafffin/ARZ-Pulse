"""Pure, deliberately synthetic-only CaseV1 K2 adapter.

No transport, search, personal identifier joins, or wealth aggregation. Inputs
are bounded, case-linked structured fixture observations, not raw posts. A
fixture's locator binds its exact typed content; this does NOT establish how a
real provider attests a statement. K4 must validate source policy and lifecycle.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from urllib.parse import urlsplit
from typing import Any

_MAX = 4102444800
_MAX_RECORDS = 80
_MAX_EVIDENCE = 160
_ID = re.compile(r'^(?:evd|sub):[a-z0-9_-]{3,64}$')
_KEY = re.compile(r'^[a-z][a-z0-9_.:-]{2,95}$')
_SHA = re.compile(r'^[a-f0-9]{64}$')
_GAME = re.compile(r'^[A-Za-z0-9_.:-]{1,64}$')
_AMOUNT = re.compile(r'^[1-9][0-9]{0,18}$')
_UNKNOWN = {'utc': None, 'precision': 'unknown', 'basis': 'unknown'}
_CONTEXT = {'role', 'achievement', 'asset_relation', 'asset_valuation', 'list_entry', 'alias_change'}
_CASE = {'community_reaction', 'video_pointer'}
_PREDICATES = _CONTEXT | _CASE
_RECORD = {'predicate', 'value', 'subject', 'game_id', 'server_key', 'case_anchor', 'occurred_at', 'valid_from', 'valid_to', 'evidence_refs'}
_SUBJECT = {'ref', 'game_id', 'alias', 'method', 'evidence_refs'}
_EVIDENCE = {'id', 'provider', 'doc_key', 'revision_token', 'source_url', 'origin_group', 'source_scope', 'observed_at', 'published_at', 'state', 'locator', 'authority', 'authority_refs'}
_LOCATOR = {'kind', 'digest', 'start', 'end', 'field'}
# Avoid interpreting free text as an external identity or command. All values
# are still fictional fixtures. Real source text extraction is out of scope.
_TEXT_DENY = re.compile(r'https?://|@|\b(?:email|e-mail|passport|phone|паспорт|телефон|адрес проживания|реальное имя)\b|[\r\n\x00-\x1f]', re.I)
_FIELD = {
    'role': 'roles', 'achievement': 'roles', 'alias_change': 'character_ref.game_id',
    'asset_relation': 'assets', 'asset_valuation': 'assets.valuation', 'list_entry': 'list_entries',
    'community_reaction': 'community_reaction', 'video_pointer': 'video_pointer',
}


def _hash(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def context_digest(record: dict) -> str:
    """Bind typed observation content, including its scope and times, not locator IDs."""
    return _hash({k: record[k] for k in sorted(_RECORD - {'evidence_refs'})})


def identity_digest(server_key: str, case_anchor: str, subject: dict) -> str:
    """Bound fixture proof of one case-specific stable in-game object ID."""
    return _hash({'case_anchor': case_anchor, 'server_key': server_key,
                  'subject': subject['ref'], 'game_id': subject['game_id'],
                  'method': 'stable_game_id'})


def authority_digest(record: dict) -> str:
    """Separate fixture attestation of exactly this typed game-context fact."""
    return _hash({'attested_context': context_digest(record)})


def _str(v: Any, maxlen: int, *, optional=False) -> bool:
    return (optional and v is None) or (isinstance(v, str) and 0 < len(v) <= maxlen and v == v.strip() and not _TEXT_DENY.search(v))


def _integer(v: Any) -> bool:
    return type(v) is int and 0 <= v <= _MAX


def _time(t: Any) -> bool:
    if not isinstance(t, dict) or set(t) != {'utc', 'precision', 'basis'}:
        return False
    if t['utc'] is None:
        return t == _UNKNOWN
    return _integer(t['utc']) and t['precision'] in ('second', 'day', 'month') and t['basis'] in ('explicit_utc', 'explicit_zone', 'documented_zone')


def _exact(t: dict) -> int | None:
    return t['utc'] if t['precision'] == 'second' and t['basis'] != 'unknown' else None


def _refs(v: Any, prefix: str, maxn: int = 30, minimum: int = 1) -> bool:
    return (isinstance(v, list) and minimum <= len(v) <= maxn and
            all(isinstance(x, str) and x.startswith(prefix + ':') and _ID.fullmatch(x) for x in v) and len(v) == len(set(v)))


def _fictional_url(v: Any) -> bool:
    if not isinstance(v, str) or not 0 < len(v) <= 500:
        return False
    # Never return live URLs or credentials from this fixture-only adapter.
    try:
        u = urlsplit(v)
        return u.scheme == 'https' and u.netloc == 'example.invalid' and bool(u.path) and not (u.query or u.fragment)
    except ValueError:
        return False


def _evidence_shape(e: Any, as_of: int) -> bool:
    if not isinstance(e, dict) or set(e) != _EVIDENCE:
        return False
    loc = e['locator']
    return (
        isinstance(e['id'], str) and e['id'].startswith('evd:') and bool(_ID.fullmatch(e['id']))
        and e['provider'] == 'fixture' and e['source_scope'] == 'synthetic_fixture'
        and isinstance(e['doc_key'], str) and bool(_KEY.fullmatch(e['doc_key']))
        and isinstance(e['origin_group'], str) and bool(_KEY.fullmatch(e['origin_group']))
        and isinstance(e['revision_token'], str) and bool(_SHA.fullmatch(e['revision_token']))
        and _fictional_url(e['source_url'])
        and _integer(e['observed_at']) and e['observed_at'] <= as_of
        and _time(e['published_at']) and (e['published_at']['utc'] is None or e['published_at']['utc'] <= e['observed_at'])
        and e['state'] in ('current', 'historical', 'withdrawn', 'unavailable')
        and isinstance(loc, dict) and set(loc) == _LOCATOR and loc['kind'] == 'structured_field'
        and isinstance(loc['digest'], str) and bool(_SHA.fullmatch(loc['digest']))
        and loc['start'] is None and loc['end'] is None and loc['field'] in ('context', 'context_identity', 'context_authority')
        and e['authority'] in ('unverified', 'attested_at_event', 'not_applicable')
        and _refs(e['authority_refs'], 'evd', 12, 0)
        and (e['authority'] != 'attested_at_event' or bool(e['authority_refs']))
        and (e['authority'] == 'attested_at_event' or not e['authority_refs'])
    )


def _game_id(v: Any) -> bool:
    return isinstance(v, str) and bool(_GAME.fullmatch(v))


def _value_ok(p: str, v: Any) -> bool:
    if not isinstance(v, dict):
        return False
    def fields(*keys): return set(v) == set(keys)
    def s(k, n=100, optional=False): return _str(v[k], n, optional=optional)
    def game(k, optional=False): return (optional and v[k] is None) or _game_id(v[k])
    if p == 'role':
        return fields('role_game', 'organization', 'state') and s('role_game') and s('organization', optional=True) and v['state'] in ('held', 'appointed', 'left')
    if p == 'achievement':
        return fields('label', 'state') and s('label', 160) and v['state'] in ('reported', 'awarded')
    if p == 'asset_relation':
        return (fields('asset_type', 'asset_game_id', 'asset_label', 'relation') and v['asset_type'] in ('house', 'business', 'vehicle', 'item', 'other')
                and game('asset_game_id') and s('asset_label', optional=True)
                and v['relation'] in ('owned', 'rented', 'listed', 'bid', 'won_auction', 'transferred'))
    if p == 'asset_valuation':
        return (fields('asset_type', 'asset_game_id', 'currency', 'low', 'high', 'basis', 'sample_count')
                and v['asset_type'] in ('house', 'business', 'vehicle', 'item', 'other') and game('asset_game_id')
                and v['currency'] in ('SA$', 'VC$', 'AZ') and all(isinstance(v[k], str) and _AMOUNT.fullmatch(v[k]) for k in ('low', 'high'))
                and int(v['low']) <= int(v['high']) and v['basis'] in ('comparable_completed_sale', 'official_fixed_price', 'public_listed_price')
                and (v['sample_count'] is None or (type(v['sample_count']) is int and 1 <= v['sample_count'] <= 10000))
                and (v['basis'] != 'comparable_completed_sale' or v['sample_count'] is not None)
                and (v['basis'] != 'official_fixed_price' or v['low'] == v['high']))
    if p == 'list_entry':
        return (fields('list_label', 'expanded_label', 'organization', 'scope', 'state', 'reason_game')
                and s('list_label') and s('expanded_label', 160, True) and s('organization', optional=True) and s('scope')
                and v['scope'].casefold() not in ('unknown', 'неизвестно', 'не указан', '?', '-')
                and v['state'] in ('reported_included', 'included', 'excluded', 'expired') and s('reason_game', 200, True))
    if p == 'alias_change':
        return fields('from_alias', 'to_alias', 'game_id') and s('from_alias', 64) and s('to_alias', 64) and v['from_alias'] != v['to_alias'] and game('game_id')
    if p == 'community_reaction':
        return fields('kind', 'public_statement') and v['kind'] in ('discussion', 'criticism', 'support', 'question', 'report') and s('public_statement', 240, True)
    if p == 'video_pointer':
        return fields('kind', 'content_verified') and v['kind'] in ('exact_forum_link', 'exact_official_link') and v['content_verified'] is False
    return False


def _requires_current(p: str, v: dict) -> bool:
    return ((p == 'role' and v['state'] == 'held')
            or (p == 'asset_relation' and v['relation'] in ('owned', 'rented', 'listed'))
            or p == 'asset_valuation'
            or (p == 'list_entry' and v['state'] in ('included', 'reported_included')))


def extract_context(snapshot: dict) -> dict:
    """Return deterministic CaseV1 fragments from a bounded synthetic fixture.

    Inputs documented in README.md. Raises ValueError on malformed top-level or
    oversized input rather than silently dropping data. Invalid records produce
    missing slots; no unsupported fact is emitted. Never accesses real data.
    """
    if not isinstance(snapshot, dict) or set(snapshot) != {'mode', 'as_of', 'server_key', 'case_anchor', 'subject', 'evidence', 'observations'}:
        raise ValueError('invalid context snapshot fields')
    if snapshot['mode'] != 'synthetic':
        raise ValueError('K2 accepts synthetic fixtures only')
    as_of, server, anchor, subject = (snapshot[k] for k in ('as_of', 'server_key', 'case_anchor', 'subject'))
    if not _integer(as_of) or not isinstance(server, str) or not 0 < len(server) <= 64 or not _KEY.fullmatch(server) or not isinstance(anchor, str) or not _KEY.fullmatch(anchor):
        raise ValueError('invalid scope or time')
    evidence_rows, observations = snapshot['evidence'], snapshot['observations']
    if not isinstance(evidence_rows, list) or len(evidence_rows) > _MAX_EVIDENCE or not isinstance(observations, list) or len(observations) > _MAX_RECORDS:
        raise ValueError('invalid or oversized fixture')
    out = dict(claims=[], evidence=[], conflicts=[], missing=[], timeline=[], roles=[], assets=[], list_entries=[])
    missing = set()
    evidence: dict = {}
    used: set[str] = set()
    bad_ids: set[str] = set()

    def miss(field, reason, refs=()):
        refs = tuple(sorted(set(refs)))[:12]
        key = field, reason, refs
        if key not in missing:
            missing.add(key)
            used.update(refs)
            out['missing'].append(dict(field=field, reason=reason, evidence_refs=list(refs)))

    # All duplicate IDs with distinct content or competing current revisions
    # of a document are unsafe, irrespective of ordering.
    for e in evidence_rows:
        if not _evidence_shape(e, as_of):
            if isinstance(e, dict) and isinstance(e.get('id'), str):
                bad_ids.add(e['id'])
            continue
        eid = e['id']
        if eid in evidence and evidence[eid] != e:
            bad_ids.add(eid)
        else:
            evidence[eid] = copy.deepcopy(e)
    versions = {}
    for eid, e in evidence.items():
        if e['state'] == 'current':
            versions.setdefault(e['doc_key'], {}).setdefault(e['revision_token'], set()).add(eid)
    for version_map in versions.values():
        if len(version_map) > 1:
            bad_ids.update(eid for ids in version_map.values() for eid in ids)
    latest_tombstone = {}
    for e in evidence.values():
        if e['state'] in ('withdrawn', 'unavailable'):
            latest_tombstone[e['doc_key']] = max(latest_tombstone.get(e['doc_key'], -1), e['observed_at'])
    for eid, e in evidence.items():
        # Delayed current metadata cannot erase a same/later tombstone in
        # the bounded snapshot. The importer must supply authoritative latest
        # lifecycle, not resurrect the source from cached metadata.
        if e['state'] == 'current' and latest_tombstone.get(e['doc_key'], -1) >= e['observed_at']:
            bad_ids.add(eid)

    def source_ok(eid, field, digest):
        e = evidence.get(eid)
        return (e is not None and eid not in bad_ids and e['state'] == 'current' and
                e['locator']['field'] == field and e['locator']['digest'] == digest)

    subject_ok = (isinstance(subject, dict) and set(subject) == _SUBJECT and
                  isinstance(subject['ref'], str) and subject['ref'].startswith('sub:') and bool(_ID.fullmatch(subject['ref']))
                  and subject['method'] in ('stable_game_id', 'explicit_case_source', 'unresolved')
                  and _str(subject['alias'], 64, optional=True) and _refs(subject['evidence_refs'], 'evd', 20))
    bound_id = None
    identity_refs = []
    if subject_ok and subject['method'] == 'stable_game_id' and _game_id(subject['game_id']):
        digest = identity_digest(server, anchor, subject)
        if all(source_ok(eid, 'context_identity', digest) and evidence[eid]['authority'] in ('unverified', 'not_applicable') for eid in subject['evidence_refs']):
            bound_id = subject['game_id']
            identity_refs = subject['evidence_refs']
    if not bound_id:
        miss('character_ref.game_id', 'identity_unresolved')
    if not subject_ok:
        # No synthetic subject to attach case fragments to. Preserve missing.
        for field in ('roles', 'assets', 'list_entries', 'community_reaction', 'video_pointer'):
            miss(field, 'identity_unresolved')
        return out

    accepted = {}
    for r in observations:
        if not isinstance(r, dict) or not isinstance(r.get('predicate'), str) or r['predicate'] not in _PREDICATES:
            miss('context', 'ambiguous'); continue
        p = r['predicate']; field = _FIELD[p]
        if set(r) != _RECORD:
            miss(field, 'ambiguous'); continue
        if r['server_key'] != server:
            miss(field, 'different_server'); continue
        if r['case_anchor'] != anchor or r['subject'] != subject['ref']:
            miss(field, 'identity_unresolved'); continue
        if p in _CONTEXT and (not bound_id or r['game_id'] != bound_id):
            miss(field, 'identity_unresolved'); continue
        if p in _CASE and (r['game_id'] is not None and (not bound_id or r['game_id'] != bound_id)):
            miss(field, 'identity_unresolved'); continue
        if not _value_ok(p, r['value']) or (p == 'alias_change' and r['value']['game_id'] != bound_id):
            if p == 'asset_valuation' and isinstance(r['value'], dict) and r['value'].get('basis') == 'comparable_completed_sale' and r['value'].get('sample_count') is None:
                miss(field, 'insufficient_sample')
            else:
                miss(field, 'ambiguous')
            continue
        if not all(_time(r[t]) for t in ('occurred_at', 'valid_from', 'valid_to')):
            miss(field, 'ambiguous'); continue
        occurred, since, until = (_exact(r[t]) for t in ('occurred_at', 'valid_from', 'valid_to'))
        # No silently chosen date precision: context transitions require an exact
        # occurrence. Current state requires a verified interval or point as-of.
        if occurred is None or occurred > as_of or (since is not None and until is not None and since > until):
            miss(field, 'ambiguous'); continue
        if any(r[t]['utc'] is not None and _exact(r[t]) is None for t in ('valid_from', 'valid_to')):
            miss(field, 'ambiguous'); continue
        if since is not None and since > as_of:
            miss(field, 'stale'); continue
        if _requires_current(p, r['value']):
            if until is not None and until <= as_of:
                miss(field, 'stale'); continue
            if not ((since is not None and until is not None and since <= as_of < until) or occurred == as_of):
                miss(field, 'not_observed'); continue
        if not _refs(r['evidence_refs'], 'evd'):
            miss(field, 'not_observed'); continue
        digest = context_digest(r)
        if not all(source_ok(eid, 'context', digest) for eid in r['evidence_refs']):
            reason = 'stale' if any(evidence.get(eid, {}).get('state') in ('historical', 'withdrawn', 'unavailable') for eid in r['evidence_refs']) else ('conflicting' if any(eid in bad_ids for eid in r['evidence_refs']) else 'not_observed')
            miss(field, reason); continue
        if any(evidence[eid]['observed_at'] < occurred for eid in r['evidence_refs']):
            miss(field, 'ambiguous'); continue
        supported = set(r['evidence_refs'])
        # A separate attestation binds the exact typed statement. Distinct
        # origin groups are required, not used as proof merely by count.
        verified = False
        authorities = set()
        for eid in r['evidence_refs']:
            e = evidence[eid]
            ars = e['authority_refs']
            if e['authority'] == 'attested_at_event' and ars:
                if not all(source_ok(a, 'context_authority', authority_digest(r)) and
                           evidence[a]['authority'] == 'not_applicable' and evidence[a]['origin_group'] != e['origin_group'] and
                           evidence[a]['observed_at'] >= occurred for a in ars):
                    # Do not emit a malformed authority reference as evidence.
                    supported.discard(eid)
                    continue
                authorities.update(ars)
                verified = True
        if not supported:
            miss(field, 'permission_not_verified'); continue
        refs = supported | authorities | (set(identity_refs) if bound_id and p in _CONTEXT else set())
        if len(refs) > 30:
            miss(field, 'ambiguous'); continue
        if digest not in accepted:
            accepted[digest] = (copy.deepcopy(r), set(), False)
        old, old_refs, old_verified = accepted[digest]
        new_refs = old_refs | refs
        if len(new_refs) > 30:
            raise ValueError('merged context references exceed CaseV1 bounds')
        accepted[digest] = (old, new_refs, old_verified or verified)

    # Build immutable, order-independent claim fragments. Only explicit
    # synthetic authority supports verified; never turn an opinion into fact.
    for digest, (r, refs, verified) in sorted(accepted.items()):
        p = r['predicate']; v = r['value']
        state = 'verified' if verified and p not in _CASE and not (p == 'achievement' and v['state'] == 'reported') and not (p == 'list_entry' and v['state'] == 'reported_included') else 'reported'
        modality = 'opinion' if p == 'community_reaction' else ('reference' if p == 'video_pointer' else 'statement')
        cid = 'clm:k2_' + _hash([digest, sorted(refs)])[:32]
        out['claims'].append(dict(id=cid, predicate=p, subject=r['subject'], value=v, modality=modality, state=state, server_key=server,
                                  occurred_at=r['occurred_at'], valid_from=r['valid_from'], valid_to=r['valid_to'],
                                  evidence_refs=sorted(refs), refuting_refs=[], supersedes=[]))

    def conflict(kind, claims):
        refs = sorted({eid for c in claims for eid in c['evidence_refs']})
        cids = sorted({c['id'] for c in claims})
        if len(refs) > 30 or len(cids) > 30:
            raise ValueError('context conflict references exceed CaseV1 bounds')
        for c in claims:
            c['state'] = 'disputed'
        key = kind, tuple(cids)
        if key not in conflicts_seen:
            conflicts_seen.add(key)
            out['conflicts'].append(dict(kind=kind, claim_refs=cids, evidence_refs=refs, state='unresolved'))

    conflicts_seen = set()
    assets, lists, aliases = {}, {}, {}
    for c in out['claims']:
        p, v = c['predicate'], c['value']
        if p == 'asset_relation':
            assets.setdefault((v['asset_type'], v['asset_game_id']), []).append(c)
        elif p == 'list_entry':
            lists.setdefault((v['list_label'], v['organization'], v['scope']), []).append(c)
        elif p == 'alias_change':
            aliases.setdefault((v['game_id'], v['from_alias'], _exact(c['occurred_at'])), []).append(c)
    for group in assets.values():
        owned = [c for c in group if c['value']['relation'] == 'owned']
        for o in owned:
            start = _exact(o['valid_from']) or _exact(o['occurred_at'])
            incompatible = [c for c in group if c['value']['relation'] in ('rented', 'transferred') and _exact(c['occurred_at']) >= start]
            if incompatible:
                conflict('ownership', [o, *incompatible]); miss('assets', 'conflicting')
    for group in lists.values():
        included = [c for c in group if c['value']['state'] in ('included', 'reported_included')]
        for i in included:
            start = _exact(i['valid_from']) or _exact(i['occurred_at'])
            incompatible = [c for c in group if c['value']['state'] in ('excluded', 'expired') and _exact(c['occurred_at']) >= start]
            if incompatible:
                conflict('list_state', [i, *incompatible]); miss('list_entries', 'conflicting')
    for group in aliases.values():
        if len({c['value']['to_alias'] for c in group}) > 1:
            conflict('identity', group); miss('character_ref.game_id', 'conflicting')

    # No valuation of a bid, rental, unconfirmed asset, or contradictory owner.
    # A price range is still an observed quote in its own currency, not wealth.
    trimmed = []
    for c in out['claims']:
        if c['predicate'] == 'asset_valuation':
            v = c['value']; owners = assets.get((v['asset_type'], v['asset_game_id']), [])
            if not any(o['value']['relation'] == 'owned' and o['state'] == 'verified' for o in owners):
                miss('assets.valuation', 'conflicting' if any(o['state'] == 'disputed' for o in owners) else 'not_observed'); continue
        trimmed.append(c)
    out['claims'] = sorted(trimmed, key=lambda c: (_exact(c['occurred_at']), c['id']))
    # Multiple currencies are intentionally separate; no conversion/sum.
    # Absence or a rejected observation is an unknown, never a negative fact.
    for p, field in [('role', 'roles'), ('asset_relation', 'assets'), ('list_entry', 'list_entries'), ('community_reaction', 'community_reaction'), ('video_pointer', 'video_pointer')]:
        if not any(c['predicate'] == p for c in out['claims']) and not any(m['field'] == field for m in out['missing']):
            miss(field, 'not_observed' if p in _CASE or bound_id else 'identity_unresolved')
    for c in out['claims']:
        used.update(c['evidence_refs'])
        bucket = 'roles' if c['predicate'] in ('role', 'achievement') else 'assets' if c['predicate'] in ('asset_relation', 'asset_valuation') else 'list_entries' if c['predicate'] == 'list_entry' else None
        if bucket is not None: out[bucket].append(c['id'])
        out['timeline'].append(dict(phase='reaction' if c['predicate'] == 'community_reaction' else 'context', occurred_at=copy.deepcopy(c['occurred_at']), claim_refs=[c['id']]))
    # K4 need not receive unrelated fixture records. Supporting evidence only.
    out['evidence'] = [evidence[eid] for eid in sorted(used) if eid in evidence]
    out['missing'] = sorted(out['missing'], key=lambda x: (x['field'], x['reason'], x['evidence_refs']))
    if len(out['missing']) > 60 or len(out['conflicts']) > 50:
        raise ValueError('context exceeds CaseV1 output bounds')
    return out
