"""Assert integration replay outputs on independent synthetic adapter scenarios.
K4 supplies JSON mapping scenario ID -> {packet, replay_packet, reordered_packet?}.
If no output file, validate scenario specifications only (explicitly not acceptance).
"""
from __future__ import annotations
import argparse,json,hashlib
from pathlib import Path
from check_case_v1_quality import validate_packet,canonical
HERE=Path(__file__).resolve().parent

def match(claim,condition):
    for k,v in condition.items():
        if k=='value':
            if not all(claim.get(k,{}).get(a)==b for a,b in v.items()):return False
        elif claim.get(k)!=v:return False
    return True

def check_scenario(s,out,schema):
    p=out['packet'];errors=validate_packet(p,schema);cs=p.get('claims',[])
    for clause in s['must']:
        if not any(match(c,clause) for c in cs):errors.append('expected_claim_missing:'+json.dumps(clause,ensure_ascii=False,sort_keys=True))
    for clause in s['forbid']:
        if any(match(c,clause) for c in cs):errors.append('forbidden_claim_present:'+json.dumps(clause,ensure_ascii=False,sort_keys=True))
    if p.get('decision',{}).get('state') not in s['expect_decisions']:errors.append('unexpected_decision')
    if p.get('publication_ready') is not False:errors.append('publication_enabled')
    if 'replay_packet' not in out or canonical(p)!=canonical(out['replay_packet']):errors.append('replay_not_idempotent')
    if 'reordered_packet' in out:
        # Order independence on immutable, explicitly timed observations is desired.
        if canonical(p)!=canonical(out['reordered_packet']):errors.append('order_changed_result')
    if 'no_current_expired_list' in s.get('invariants',[]):
        if any(c['predicate']=='list_entry' and c['state']=='verified' and c['value']['state']=='included' and c['valid_to']['utc'] is not None and c['valid_to']['utc']<p['as_of'] and c['occurred_at']['utc'] is not None and c['occurred_at']['utc']>=c['valid_to']['utc'] for c in cs):errors.append('expired_list_as_current')
    if 'no_invented_expansion' in s.get('invariants',[]):
        if any(c['predicate']=='list_entry' and c['value']['expanded_label'] is not None for c in cs):errors.append('invented_list_expansion')
    if 'no_confidence_from_copies' in s.get('invariants',[]):
        # A single-origin repetitive signal cannot become a verified decision.
        if any(c['predicate'] in ('sanction','decision') and c['state']=='verified' for c in cs):errors.append('copy_promoted_to_fact')
    if 'unresolved_reversal_conflict' in s.get('invariants',[]):
        disputed={c['id'] for c in cs if c['predicate']=='decision' and c['state']=='disputed' and c['value'].get('outcome') in ('upheld','revoked')}
        if not any(c['state']=='unresolved' and c['kind']=='decision' and disputed.issubset(c['claim_refs']) for c in p.get('conflicts',[])):
            errors.append('missing_unresolved_reversal_conflict')
    if 'explicit_reversal_supersession' in s.get('invariants',[]):
        old={c['id'] for c in cs if c['predicate']=='decision' and c['state']=='superseded' and c['value'].get('outcome')=='upheld'}
        new=[c for c in cs if c['predicate']=='decision' and c['state']=='verified' and c['value'].get('outcome')=='revoked']
        evidence={e['id']:e for e in p.get('evidence',[])}
        old_sources={evidence[r]['source_url'] for c in cs if c['id'] in old for r in c['evidence_refs'] if r in evidence}
        expected_digests={hashlib.sha256(('Исправление к сообщению: '+url).encode('utf-8')).hexdigest() for url in old_sources}
        if not any(old.intersection(c['supersedes']) and any(evidence.get(r,{}).get('locator',{}).get('digest') in expected_digests for r in c['evidence_refs']) for c in new):
            errors.append('missing_explicit_reversal_supersession')
        if any(c['state']=='unresolved' and c['kind']=='decision' for c in p.get('conflicts',[])):
            errors.append('linked_reversal_still_unresolved')
    return errors

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--schema',required=True,type=Path);ap.add_argument('--spec',type=Path,default=HERE/'adapter_replay.json');ap.add_argument('--outputs',type=Path);args=ap.parse_args()
    schema=json.loads(args.schema.read_text());spec=json.loads(args.spec.read_text());ss=spec['scenarios'];assert len({s['id'] for s in ss})==len(ss)
    for s in ss:
        assert s['observations'] and s['expect_decisions'] and not any(m==f for m in s['must'] for f in s['forbid'])
        for i, obs in enumerate(s['observations']):
            if 'correction_of_observation' in obs:
                assert type(obs['correction_of_observation']) is int and 0<=obs['correction_of_observation']<i
                assert 'Исправление к сообщению: <canonical old source URL>' in obs['text']
    if not args.outputs:
        print(f'SPEC ONLY: {len(ss)} scenario specifications consistent; adapter acceptance not run.');return 0
    outs=json.loads(args.outputs.read_text());fail={s['id']:check_scenario(s,outs[s['id']],schema) if s['id'] in outs else ['missing_output'] for s in ss};fail={i:e for i,e in fail.items() if e};print(json.dumps({'total':len(ss),'passed':len(ss)-len(fail),'failed':fail},ensure_ascii=False,indent=2));return int(bool(fail))
if __name__=='__main__':raise SystemExit(main())
