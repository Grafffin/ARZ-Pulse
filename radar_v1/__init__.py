"""C1 offline synthetic radar coordinator. A1 metrics + B1 proven links.
Not a live collector, source verifier, person matcher, model, or publisher.
"""
from __future__ import annotations
import copy
import hashlib
import json
from events import EventStore
from signals import aggregate_signals
from signals.aggregate import valid_engagement

MAX_SIGNAL_OPS=20000
MAX_ENGAGEMENT=40000
MAX_LINK_OPS=20000
MAX_SNAPSHOTS=40000
WINDOWS=('1h','6h','24h')
RELATIONS={'native_reply':'native_reply','native_link':'native_link','explicit_shared_object':'scoped_object','similarity':'similar_text','same_nickname':'same_nickname'}

def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def _hash(v):return hashlib.sha256(canonical(v).encode()).hexdigest()
def _key(v):return (v['source_id'],v['message_id'])
def _ref(v):return dict(zip(('source_id','message_id','revision'),v))
def _member(v):return (*_key(v),v['revision'])

def metrics_view(summary):
    # Reporting across scopes only; no global semantic merge. Distinct
    # source/origin identifiers are unioned, copies summed within scopes.
    out={}
    for name in WINDOWS:
        windows=[s['windows'][name] for s in summary['scopes']]
        out[name]=dict(current_signal_count=sum(x['signals'] for x in windows),
            known_origin_count=len({t for x in windows for t in x['known_origin_groups']}),
            unknown_origin_count=sum(x['unknown_origin_signals'] for x in windows),
            repeated_copy_count=sum(x['exact_copy_extra_signals'] for x in windows),
            source_count=len({t for x in windows for t in x['channels']}))
    return out

class RadarSession:
    """Deterministic fixture runner. Persistence via dump/load; bounded history.
    Verified relationships only mean explicit synthetic source-native proof
    in the fixture. Never accept these assertions for untrusted live data.
    """
    def __init__(self, *, mode):
        if mode!='synthetic':raise ValueError('live_radar_not_approved')
        self._store=EventStore()
        self._engagement={}
        self._alerts={}
        self._snapshots=[]
        self._last_snapshot={}
        self._last_now=0
        self._signal_ops=0
        self._link_ops=0
    @property
    def journal(self):return self._store.journal
    @property
    def history(self):return copy.deepcopy(self._snapshots)
    def _check(self,step):
        if set(step)-{'now','signals','links','engagement','restart'}:raise ValueError('unknown_step_fields')
        now=step['now']
        if type(now) is not int or not self._last_now<=now<=4102444800:raise ValueError('invalid_step_time')
        for field in ('signals','links','engagement'):
            if not isinstance(step.get(field),list):raise ValueError('bounded_lists_required')
        if self._signal_ops+len(step['signals'])>MAX_SIGNAL_OPS or self._link_ops+len(step['links'])>MAX_LINK_OPS or len(self._engagement)+len(step['engagement'])>MAX_ENGAGEMENT:raise ValueError('radar_fixture_capacity')
        for s in step['signals']:
            if not isinstance(s,dict) or not str(s.get('source_id','')).startswith('fixture:'):raise ValueError('non_fixture_signal')
        for e in step['engagement']:
            if not isinstance(e,dict) or not str(e.get('member',{}).get('source_id','')).startswith('fixture:'):raise ValueError('non_fixture_engagement')
            if not valid_engagement(e):raise ValueError('invalid_engagement')
            if e['observed_at']>now:raise ValueError('future_engagement')
        for l in step['links']:
            if not isinstance(l,dict) or set(l)!={'left','right','kind','object_id','verified'} or l['kind'] not in RELATIONS or type(l['verified']) is not bool:raise ValueError('invalid_fixture_link')
            if any(not isinstance(q,list) or len(q)!=3 or not str(q[0]).startswith('fixture:') for q in (l['left'],l['right'])):raise ValueError('non_fixture_link')
        return now
    def _project_events(self):
        # Redirected merged anchors are kept in B1 audit, not as duplicates
        # in the visible feed. True tombstones keep a withdrawn event row.
        redirects=self._store.redirects()
        return [e for e in self._store.events() if e['event_id'] not in redirects]
    def advance(self,step):
        now=self._check(step)
        # Transaction on independent clone. Bad fixture can't partially alter
        # the previous current state or provenance. No prod I/O.
        work=RadarSession.load(self.dump())
        result=work._advance(copy.deepcopy(step),now)
        self.__dict__.update(work.__dict__)
        return result
    def _advance(self,step,now):
        for s in step['signals']:
            self._store.ingest(s,now=now)
        self._signal_ops+=len(step['signals'])
        for l in step['links']:
            current={_member(x):x for x in self._store.signals()}
            left=current.get(tuple(l['left']));right=current.get(tuple(l['right']))
            refs=sorted(set((left or {}).get('evidence_refs',[]))|set((right or {}).get('evidence_refs',[])))
            kind=RELATIONS[l['kind']]
            kwargs=dict(relationship=kind,evidence_refs=refs,verified=l['verified'],now=now)
            if kind=='scoped_object':kwargs['object_key']=l['object_id']
            self._store.merge(_ref(l['left']),_ref(l['right']),**kwargs)
        self._link_ops+=len(step['links'])
        for e in step['engagement']:
            self._engagement[_hash(e)]=e
        self._last_now=now
        current=self._store.signals();eng=[v for _,v in sorted(self._engagement.items())]
        aggregate=aggregate_signals(current,eng,now=now,sample_complete=True)
        events=self._project_events();members={_member(s):s for s in current}
        alerts=[];by_event={}
        for e in events:
            rows=[members[_member(r)] for r in e['member_keys']]
            scoped=aggregate_signals(rows,eng,now=now,sample_complete=True)
            summary=metrics_view(scoped)
            # Linked, current event & >=2 distinct supplied known origin IDs
            # in the same bounded window. This is a candidate for research,
            # not an independent corroboration or reliability score.
            is_watch=e['state']=='current' and any(
                summary[w]['current_signal_count']>=minimum and summary[w]['source_count']>=2 and summary[w]['known_origin_count']>=2
                for w,minimum in (('1h',3),('6h',5)))
            by_event[e['event_id']]=dict(windows=summary,watch_candidate=is_watch)
            if is_watch and e['event_id'] not in self._alerts:
                a=dict(event_id=e['event_id'],observed_at=now);self._alerts[e['event_id']]=a;alerts.append(a)
            snapshot=dict(event_id=e['event_id'],event_revision=e['revision'],observed_at=now,state=e['state'],windows=summary,watch_candidate=is_watch)
            signature=_hash({k:v for k,v in snapshot.items() if k!='observed_at'})
            if self._last_snapshot.get(e['event_id'])!=signature:
                if len(self._snapshots)>=MAX_SNAPSHOTS:raise ValueError('radar_snapshot_capacity')
                self._snapshots.append(snapshot);self._last_snapshot[e['event_id']]=signature
        return dict(signals=current,events=events,engagement=copy.deepcopy(eng),aggregates=metrics_view(aggregate),scope_activity=aggregate,alerts=alerts,event_activity=by_event)
    def dump(self):
        payload=dict(version='radar-session.v1',mode='synthetic',store=self._store.dump(),engagement=self._engagement,alerts=self._alerts,snapshots=self._snapshots,last_snapshot=self._last_snapshot,last_now=self._last_now,signal_ops=self._signal_ops,link_ops=self._link_ops)
        return canonical(dict(payload=payload,sha256=_hash(payload)))
    @classmethod
    def load(cls,raw):
        envelope=json.loads(raw)
        if not isinstance(envelope,dict) or set(envelope)!={'payload','sha256'} or _hash(envelope['payload'])!=envelope['sha256']:raise ValueError('radar_session_digest')
        d=envelope['payload']
        expected={'version','mode','store','engagement','alerts','snapshots','last_snapshot','last_now','signal_ops','link_ops'}
        if set(d)!=expected or d['version']!='radar-session.v1' or d['mode']!='synthetic':raise ValueError('radar_session_shape')
        x=cls(mode='synthetic');x._store=EventStore.load(d['store']);x._engagement=d['engagement'];x._alerts=d['alerts'];x._snapshots=d['snapshots'];x._last_snapshot=d['last_snapshot'];x._last_now=d['last_now'];x._signal_ops=d['signal_ops'];x._link_ops=d['link_ops']
        if len(x._engagement)>MAX_ENGAGEMENT or len(x._snapshots)>MAX_SNAPSHOTS or not 0<=x._signal_ops<=MAX_SIGNAL_OPS or not 0<=x._link_ops<=MAX_LINK_OPS:raise ValueError('radar_session_capacity')
        if any(not valid_engagement(v) or _hash(v)!=k or not v['member']['source_id'].startswith('fixture:') for k,v in x._engagement.items()):raise ValueError('radar_snapshot_digest')
        if any(not z['source_id'].startswith('fixture:') for z in x._store.signals()):raise ValueError('non_fixture_message')
        if type(x._last_now) is not int or not 0<=x._last_now<=4102444800:raise ValueError('radar_session_time')
        latest={}
        for z in x._snapshots:
            if z['observed_at']>x._last_now:raise ValueError('radar_history_future')
            latest[z['event_id']]=_hash({k:v for k,v in z.items() if k!='observed_at'})
        if latest!=x._last_snapshot:raise ValueError('radar_history_mismatch')
        # This is an internal synthetic state snapshot, not an import path
        # for user-supplied/live data. B1 independently verifies its journal.
        return x
