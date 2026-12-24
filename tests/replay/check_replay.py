"""Independent acceptance harness; no network, actual runtime supplied separately."""
import argparse,hashlib,json,math
from pathlib import Path
import jsonschema
HERE=Path(__file__).parent
def canonical(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def eid(a):return 'event:'+hashlib.sha256(canonical(['event.v1',*a]).encode()).hexdigest()[:32]
def k(s):return (s['source_id'],s['message_id'])
def mk(s):return (*k(s),s['revision'])
def current_expected(steps):
    seen={}
    for st in steps:
        for s in st['signals']:
            if k(s) not in seen or seen[k(s)]['revision']<s['revision']:seen[k(s)]=s
    return seen
def schema_ok(schema,x):return jsonschema.Draft202012Validator(schema).is_valid(x)
def check_spec(scenarios,schemas):
    assert len({s['id'] for s in scenarios})==len(scenarios)
    for s in scenarios:
        assert s['steps']
        for i,st in enumerate(s['steps']):
            assert not i or s['steps'][i-1]['now']<=st['now']
            for x in st['signals']:assert schema_ok(schemas['signal'],x) and x['observed_at']<=st['now']
            for x in st['engagement']:assert schema_ok(schemas['engagement'],x) and x['observed_at']<=st['now']
            seen=current_expected(s['steps'][:i+1]);active={mk(v) for v in seen.values() if v['status']!='deleted'}
            expected=st['expect']['events'];members=[tuple(m) for e in expected for m in e['members']]
            assert len(members)==len(set(members)) and set(members)==active
            assert all(tuple(e['anchor']) in seen for e in expected)
            assert len({eid(e['anchor']) for e in expected})==len(expected)
            assert all(eid(a['anchor']) in {eid(e['anchor']) for e in expected} for a in st['expect']['eligible'])
            for window,metrics in (st['expect']['metrics'] or {}).items():
                lo=st['now']-{'1h':3600,'6h':21600,'24h':86400}[window]
                selected=[v for v in seen.values() if v['status']!='deleted' and v['published_at'] is not None and lo<=v['published_at']<=st['now']]
                assert metrics==dict(current_signal_count=len(selected),known_origin_count=len({v['origin_group'] for v in selected if v['origin_group'] is not None}),unknown_origin_count=sum(v['origin_group'] is None for v in selected),repeated_copy_count=len([v for v in selected if v['text_hash'] is not None])-len({v['text_hash'] for v in selected if v['text_hash'] is not None}),source_count=len({v['source_id'] for v in selected})), (s['id'],window)
def check_scenario(s,output,schemas):
    errors=[];stats=dict(eligible=0,detected=0,false_merge_pairs=0,false_split_pairs=0,duplicate_events=0,latency_seconds=[])
    def add(code,i):errors.append(f'step{i}:{code}')
    outs=output.get('steps',[]);prev={};prior_alerts={}
    if len(outs)!=len(s['steps']):return ['step_count'],stats
    eligible={}
    for i,(st,o) in enumerate(zip(s['steps'],outs)):
        ss=o.get('signals',[]);es=o.get('events',[]);ex=st['expect'];now=st['now']
        if not all(schema_ok(schemas['signal'],v) for v in ss) or not all(schema_ok(schemas['event'],v) for v in es):
            add('invalid_schema',i);continue
        accepted=current_expected(s['steps'][:i+1]);got={k(v):v for v in ss}
        if len(got)!=len(ss):add('duplicate_signal',i)
        if canonical(sorted(got.values(),key=k))!=canonical(sorted(accepted.values(),key=k)):add('stale_or_missing_signal',i)
        actual_events={v['event_id']:v for v in es}
        dup=len(es)-len(actual_events);stats['duplicate_events']+=dup
        if dup:add('duplicate_event_id',i)
        exp_events={eid(v['anchor']):v for v in ex['events']}
        if set(actual_events)!=set(exp_events):add('incorrect_event_ids',i)
        memberships={}
        for v in es:
            event_id=v['event_id'];anchor=k(v['anchor'])
            if event_id!=eid(anchor):add('unstable_event_id',i)
            if not 0<=v['first_seen']<=v['last_changed']<=now:add('event_timestamp',i)
            if v['publication_ready'] or v['new_claim_refs'] or v['decision']=='draft':add('unsupported_fact_or_publication',i)
            members={mk(m) for m in v['member_keys']}
            for mem in members:
                if mem in memberships:add('duplicate_membership',i)
                memberships[mem]=event_id
                if mem[:2] not in accepted or accepted[mem[:2]]['revision']!=mem[2] or accepted[mem[:2]]['status']=='deleted':add('stale_member_or_tombstone',i)
            refs={r for m in members if m[:2] in accepted for r in accepted[m[:2]]['evidence_refs']}
            if not set(v['evidence_refs']).issubset(refs):add('stale_or_unbound_evidence',i)
            if v['event_id'] in exp_events:
                target=exp_events[v['event_id']]
                if members!={tuple(m) for m in target['members']}:add('wrong_member_set',i)
                if target['state'] and v['state']!=target['state']:add('wrong_event_state',i)
            if event_id in prev:
                old=prev[event_id]
                if s['id']=='ten_copies' and old['confidence_score']!=v['confidence_score']:add('copies_inflated_confidence',i)
                if old['first_seen']!=v['first_seen'] or v['revision']<old['revision']:add('history_rewritten',i)
                if canonical(old)!=canonical(v) and v['revision']<=old['revision']:add('revision_not_incremented',i)
            if st['restart'] and event_id in prev and canonical(prev[event_id])!=canonical(v):add('restart_changed_event',i)
        target_member={tuple(m):eid(v['anchor']) for v in ex['events'] for m in v['members']}
        keys=sorted(set(target_member)&set(memberships))
        for j,a in enumerate(keys):
            for b in keys[j+1:]:
                should=target_member[a]==target_member[b];actual=memberships[a]==memberships[b]
                if actual and not should:stats['false_merge_pairs']+=1
                if should and not actual:stats['false_split_pairs']+=1
        if set(memberships)!=set(target_member):add('incomplete_membership',i)
        for window,target in (ex['metrics'] or {}).items():
            observed=o.get('aggregates',{}).get(window,{})
            if any(observed.get(field)!=value for field,value in target.items()):add('incorrect_window:'+window,i)
        # Projection must preserve every provided engagement snapshot exactly,
        # not replace unknowns with zero or manufacture absent metrics.
        expected_samples={canonical(v) for q in s['steps'][:i+1] for v in q['engagement']}
        samples=o.get('engagement',[])
        if not all(schema_ok(schemas['engagement'],x) for x in samples) or set(map(canonical,samples))!=expected_samples:add('metric_null_or_snapshot_changed',i)
        for a in ex['eligible']:eligible[eid(a['anchor'])]=a['since']
        for a in o.get('alerts',[]):
            if a['event_id'] not in eligible:add('unsupported_alert',i)
            if a['event_id'] not in actual_events or not 0<=a['observed_at']<=now:add('invalid_alert',i)
            prior_alerts.setdefault(a['event_id'],a['observed_at'])
        prev=actual_events
    for id,since in eligible.items():
        stats['eligible']+=1
        if id in prior_alerts and prior_alerts[id]>=since:
            stats['detected']+=1;stats['latency_seconds'].append(prior_alerts[id]-since)
        else:errors.append('eligible_alert_missing:'+id)
    if stats['false_merge_pairs']:errors.append('false_merges')
    if stats['false_split_pairs']:errors.append('false_splits')
    if 'replay_steps' not in output or canonical(outs)!=canonical(output['replay_steps']):errors.append('not_idempotent_replay')
    return errors,stats
def main():
    p=argparse.ArgumentParser();p.add_argument('--contracts',type=Path,required=True);p.add_argument('--spec',type=Path,default=HERE/'scenarios.json');p.add_argument('--outputs',type=Path);a=p.parse_args()
    schemas={k:json.loads((a.contracts/f'{name}.schema.json').read_text()) for k,name in [('signal','signal_v1'),('event','event_v1'),('engagement','signal_engagement_v1')]};ss=json.loads(a.spec.read_text())['scenarios']
    check_spec(ss,schemas)
    if not a.outputs:print(f'SPEC ONLY: {len(ss)} scenarios, {sum(len(s["steps"]) for s in ss)} steps, consistent expectations. No integration run.');return 0
    outputs=json.loads(a.outputs.read_text());fail={};tot={};lat=[]
    for s in ss:
        if s['id'] not in outputs:fail[s['id']]=['missing_output'];continue
        errors,metrics=check_scenario(s,outputs[s['id']],schemas)
        if errors:fail[s['id']]=errors
        for k,v in metrics.items():
            if k=='latency_seconds':lat.extend(v)
            else:tot[k]=tot.get(k,0)+v
    ls=sorted(lat)
    def percentile(p):return ls[math.ceil(p*len(ls))-1] if ls else None
    print(json.dumps(dict(total=len(ss),passed=len(ss)-len(fail),failures=fail,metrics=tot,eligible_recall=tot.get('detected',0)/tot.get('eligible',1) if tot.get('eligible',0) else None,synthetic_latency_seconds=dict(samples=len(ls),p50=percentile(.5),p90=percentile(.9))),indent=2,ensure_ascii=False))
    return bool(fail)
if __name__=='__main__':raise SystemExit(main())
