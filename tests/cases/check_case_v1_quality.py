"""Independent CaseV1 offline QA. Structural + packet-local semantic invariants.
Does not resolve sources, verify author role, infer identities or grade claim extraction.
Optional --outputs expects {fixture_id: CaseV1 packet} for replay of assembled fixtures.
"""
from __future__ import annotations
import argparse, json, hashlib, copy
from pathlib import Path
from collections import Counter
import jsonschema

HERE = Path(__file__).resolve().parent

def canonical(packet):
    return json.dumps(packet, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

def digest(packet):
    return hashlib.sha256(canonical(packet).encode()).hexdigest()

def utc(t):
    return t.get('utc') if isinstance(t, dict) else None

def validate_packet(p, schema):
    """Return unique stable error codes. Validate shape first; no network I/O."""
    if not jsonschema.Draft202012Validator(schema).is_valid(p): return ['schema_invalid']
    errors = set(); evidence = {e['id']: e for e in p['evidence']}; claims = {c['id']: c for c in p['claims']}
    subject_ids = {s['ref'] for s in p['participants']}
    char = p['character_ref']; server = p['server']; skey = server['key'] if server else None
    if char: subject_ids.add(char['ref'])
    def add(code, cond=True):
        if cond: errors.add(code)
    add('duplicate_evidence_id', len(evidence) != len(p['evidence']))
    add('duplicate_claim_id', len(claims) != len(p['claims']))
    add('duplicate_participant', len({x['ref'] for x in p['participants']}) != len(p['participants']))
    if char and char['method'] == 'stable_game_id': add('identity_missing_scope', not skey)
    if char and char['game_id'] is not None: add('identity_unproven_method', char['method'] != 'stable_game_id')
    # An unresolved alias may be a literal hint; it cannot justify verified joins.
    # Referential integrity for every nested refs list, not merely claim support.
    def walk(x):
        if isinstance(x, dict):
            for k,v in x.items():
                if k in ('evidence_refs','authority_refs','refuting_refs'):
                    add('unknown_evidence_ref', any(i not in evidence for i in v))
                if k in ('claim_refs','supersedes'):
                    add('unknown_claim_ref', any(i not in claims for i in v))
                walk(v)
        elif isinstance(x,list):
            for v in x: walk(v)
    walk(p)
    sections={'sanction':{'sanction','decision'}, 'appeal':{'appeal'}, 'rule_version':{'rule'}, 'roles':{'role','achievement'}, 'assets':{'asset_relation','asset_valuation'}, 'list_entries':{'list_entry'}}
    for section,types in sections.items():
        for i in p[section]:
            add('unknown_claim_ref', i not in claims)
            add('wrong_section_predicate', i in claims and claims[i]['predicate'] not in types)
    def cycle(graph):
        seen=set(); active=set()
        def visit(v):
            if v in active: return True
            if v in seen: return False
            active.add(v)
            if any(visit(u) for u in graph.get(v,[]) if u in graph): return True
            active.remove(v); seen.add(v); return False
        return any(visit(k) for k in graph)
    add('authority_cycle',cycle({i:e['authority_refs'] for i,e in evidence.items()}))
    add('supersession_cycle',cycle({i:c['supersedes'] for i,c in claims.items()}))
    for e in evidence.values():
        loc=e['locator']; start,end=loc['start'],loc['end']
        if loc['kind']=='text_span': add('invalid_locator',start is None or end is None or end<=start)
        if loc['kind']=='structured_field': add('invalid_locator',not loc['field'])
        add('future_observation',e['observed_at']>p['as_of'])
        posted=utc(e['published_at']); add('future_publication',posted is not None and posted>e['observed_at'])
        if e['authority']=='attested_at_event':
            add('authority_reference_missing',not e['authority_refs'])
            add('authority_evidence_inactive',any(evidence[i]['state']!='current' for i in e['authority_refs'] if i in evidence))
    for c in claims.values():
        v=c['value']; pred=c['predicate']; active=c['state'] in ('reported','verified','disputed')
        support=[evidence[i] for i in c['evidence_refs'] if i in evidence]
        add('unknown_subject', c['subject'] not in subject_ids)
        add('server_mismatch', skey is not None and c['server_key'] is not None and c['server_key'] != skey)
        vf, vt, at = utc(c['valid_from']),utc(c['valid_to']),utc(c['occurred_at'])
        add('inverted_validity', vf is not None and vt is not None and vf>vt)
        add('future_event', at is not None and at>p['as_of'])
        if active: add('active_on_withdrawn_evidence', bool(support) and all(e['state'] in ('withdrawn','unavailable') for e in support))
        if c['state']=='verified':
            add('verified_without_current_evidence', not any(e['state']=='current' for e in support))
            add('verified_allegation', c['modality'] in ('allegation','opinion','announced','reference'))
            if pred in ('sanction','decision'):
                add('verified_sanction_without_authority', not any(e['state']=='current' and e['authority']=='attested_at_event' and e['authority_refs'] and all(i in evidence and evidence[i]['state']=='current' for i in e['authority_refs']) for e in support))
        if pred in ('role','achievement','asset_relation','asset_valuation','list_entry','alias_change') and c['state']=='verified':
            # Assertion about an identity-dependent object is not permitted on a nickname-only subject.
            add('context_without_identity',not char or char['method']=='unresolved' or (char['method']=='stable_game_id' and not char['game_id']) or c['subject']!=char['ref'] or not skey or c['server_key']!=skey)
        if pred=='sanction':
            add('invalid_duration', (v['duration_unit']=='permanent' and v['duration_value'] is not None) or (v['duration_unit'] is None and v['duration_value'] is not None) or (v['duration_unit'] in ('minutes','hours','days') and v['duration_value'] is None))
        if pred=='rule' and v['comparison'] in ('consistent','apparent_discrepancy'):
            start,end=utc(v['effective_from']),utc(v['effective_to'])
            add('rule_version_unknown',not v['version'] or at is None or start is None)
            add('rule_not_effective',at is not None and ((start is not None and start>at) or (end is not None and end<at)))
        if pred=='alias_change' and c['state']=='verified':
            add('alias_id_mismatch',not char or char['method']!='stable_game_id' or char['game_id']!=v['game_id'])
        if pred=='asset_valuation':
            add('inverted_price_range',int(v['low'])>int(v['high']))
            if c['state']=='verified':
                # Valuation of an associated asset needs a corresponding current verified ownership.
                owned=[x for x in claims.values() if x['predicate']=='asset_relation' and x['value']['asset_game_id']==v['asset_game_id'] and x['value']['asset_type']==v['asset_type'] and x['value']['relation']=='owned' and x['state']=='verified' and x['server_key']==c['server_key'] and x['subject']==c['subject']]
                def covers(x):
                    f,t,when=utc(x['valid_from']),utc(x['valid_to']),at
                    return when is not None and f is not None and f<=when and (t is None or t>=when)
                add('valuation_without_ownership',not any(covers(x) for x in owned))
                add('comparables_sample_missing',v['basis']=='comparable_completed_sale' and v['sample_count'] is None)
        if pred=='list_entry' and v['state']=='included' and c['state']=='verified':
            add('expired_list_current',vt is not None and at is not None and vt<at)
        for old_id in c['supersedes']:
            old=claims.get(old_id)
            if old and c['state']=='verified' and c['predicate'] in ('sanction','decision'):
                add('supersession_scope_mismatch', old['subject']!=c['subject'] or old['server_key']!=c['server_key'])
                add('supersession_not_retracted', old['state'] not in ('superseded','withdrawn'))
                prior=utc(old['occurred_at']); add('supersession_out_of_order',at is not None and prior is not None and at<prior)
    seq=[utc(e['occurred_at']) for e in p['timeline'] if utc(e['occurred_at']) is not None]
    add('timeline_out_of_order',seq!=sorted(seq))
    for reason in p['news_reasons']:
        add('unsupported_news_reason',reason['weight_points']>0 and not reason['claim_refs'] and not reason['evidence_refs'])
    # A research card with unresolved facts is valid; a draft must not conceal them.
    if p['decision']['state']=='draft':
        add('draft_unresolved_conflict',any(c['state']=='unresolved' for c in p['conflicts']))
        add('draft_without_verified_decision',not any(c['predicate'] in ('sanction','decision') and c['state']=='verified' for c in claims.values()))
    return sorted(errors)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--schema',type=Path,required=True);ap.add_argument('--fixtures',type=Path,default=HERE/'fixtures.json');ap.add_argument('--outputs',type=Path,help='Optional case ID to assembled packet mapping for replay');args=ap.parse_args()
    schema=json.loads(args.schema.read_text()); jsonschema.Draft202012Validator.check_schema(schema)
    fixtures=json.loads(args.fixtures.read_text())['cases']; outputs=json.loads(args.outputs.read_text()) if args.outputs else None
    assert len(fixtures)>=20 and len({x['id'] for x in fixtures})==len(fixtures)
    counts=Counter(); problems=[]
    if outputs is not None:
        missing=set(x['id'] for x in fixtures)-set(outputs)
        if missing: problems.append('missing outputs:'+','.join(sorted(missing)))
    for f in fixtures:
        p=f['packet'] if outputs is None else outputs.get(f['id'])
        if p is None: continue
        before=digest(p);e=validate_packet(p,schema); repeated=validate_packet(copy.deepcopy(p),schema)
        if e!=repeated or digest(p)!=before: problems.append(f['id']+': non-idempotent or mutated packet')
        ok=(not e)==f['expect_valid'] and set(f['expected_error_codes'])<=set(e)
        counts['passed' if ok else 'failed']+=1;counts['positive' if f['expect_valid'] else 'negative']+=1
        if not ok: problems.append(f"{f['id']}: expected {f['expected_error_codes']} got {e}")
    print(json.dumps(dict(total=len(fixtures),**counts,problems=problems,scope='packet-local only; no source verification'),ensure_ascii=False,indent=2)); return int(bool(problems))
if __name__=='__main__': raise SystemExit(main())
