"""Independent fictional signal replays; deterministic and no external I/O."""
import hashlib,json
from pathlib import Path
T=1798092000
HERE=Path(__file__).parent
S={'world':'pc','key':'pc:fixture'}
O={'world':'pc','key':'pc:other'}
def sig(src,mid,t=0,*,rev=1,status='active',server=S,origin='origin:a',text='Вход не работает',published=True,score=38,modality='reported'):
    return dict(schema_version='signal.v1',source_id='fixture:'+src,message_id=str(mid),revision=rev,status=status,published_at=T+t if published else None,observed_at=T+t,server=server,origin_group=origin,text_hash=hashlib.sha256(text.casefold().encode()).hexdigest() if status!='deleted' else None,evidence_refs=['evd:'+hashlib.sha256(f'{src}:{mid}:{rev}'.encode()).hexdigest()[:24]] if status!='deleted' else [],hype_score=score if status!='deleted' else None,modality=modality)
def key(s):return [s['source_id'],s['message_id'],s['revision']]
def anchor(s):return key(s)[:2]
def link(a,b,*,kind='native_reply',object_id='fixture:incident',verified=True):
    return dict(left=key(a),right=key(b),kind=kind,object_id=object_id,verified=verified)
def ev(a,ms,state=None):
    return dict(anchor=anchor(a),members=sorted(key(m) for m in ms),state=state)
def step(t,ss=(),ls=(),expected=(),*,eligible=(),engagement=(),restart=False,metrics=None):
    return dict(now=T+t,signals=list(ss),links=list(ls),engagement=list(engagement),restart=restart,expect=dict(events=list(expected),eligible=[dict(anchor=anchor(a),since=T+t) for a in eligible],metrics=metrics))
def m(n,orig,unk,copies,sources,**extra):return dict(current_signal_count=n,known_origin_count=orig,unknown_origin_count=unk,repeated_copy_count=copies,source_count=sources,**extra)
def en(s,t,views,reactions=None,comments=None):
    return dict(schema_version='signal.engagement.v1',member=dict(zip(('source_id','message_id','revision'),key(s))),observed_at=T+t,views=views,reactions=reactions,comments=comments)
sc=[]
def scenario(id,steps,reason):sc.append(dict(id=id,reason=reason,steps=steps))
burst=[sig('b'+str(i),1,i*5,origin='origin:b'+str(i)) for i in range(6)]
scenario('short_burst',[step(30,burst,[link(burst[0],x) for x in burst[1:]], [ev(burst[0],burst)],eligible=[burst[0]],metrics={'1h':m(6,6,0,5,6),'6h':m(6,6,0,5,6),'24h':m(6,6,0,5,6)})],'Low score and short messages count before filtering; link evidence, not text, qualifies event.')
copies=[sig('c'+str(i),'post',i,origin='origin:one') for i in range(10)]
scenario('ten_copies',[step(0,[copies[0]],expected=[ev(copies[0],[copies[0]])],metrics={'1h':m(1,1,0,0,1)}),step(20,copies[1:],[link(copies[0],x,kind='explicit_shared_object') for x in copies[1:]],[ev(copies[0],copies)],metrics={'1h':m(10,1,0,9,10)})],'Ten copies increase diffusion, not independent origin count.')
unknown=[sig('u'+str(i),'post',i,origin=None) for i in range(3)]
scenario('unknown_origins',[step(10,unknown,[link(unknown[0],x) for x in unknown[1:]],[ev(unknown[0],unknown)],metrics={'1h':m(3,0,3,2,3)})],'Null origin is not independent evidence.')
a=sig('a',1);b=sig('b',1,1,server=O)
scenario('server_collision',[step(2,[a,b],[link(a,b,kind='explicit_shared_object')],[ev(a,[a]),ev(b,[b])])],'Identical text and even proposed common object cannot merge different servers.')
a=sig('d',1);d=sig('d',1,20,rev=3,status='deleted');old=sig('d',1,5,rev=2,status='edited',text='Вход работает')
scenario('deletion_late',[step(0,[a],expected=[ev(a,[a])]),step(20,[d],expected=[ev(a,[],'withdrawn')]),step(40,[old],expected=[ev(a,[],'withdrawn')],metrics={'1h':m(0,0,0,0,0)})],'Tombstone wins over out-of-order delivery; historical event retained.')
a=sig('edit',1);b=sig('edit',1,60,rev=2,status='edited',text='Исправление: часть игроков не могла войти',modality='correction')
scenario('correction',[step(0,[a],expected=[ev(a,[a])]),step(60,[b],expected=[ev(a,[b],'review')]),step(61,[a],expected=[ev(a,[b],'review')])],'No stale pointers or new event; review after material revision.')
a=sig('lead',1,score=35);b=sig('popular',2,60,score=95)
scenario('leader_change',[step(0,[a],expected=[ev(a,[a])]),step(60,[b],[link(a,b)],[ev(a,[a,b])],engagement=[en(b,60,5000,20)])],'Lead score does not rewrite anchor.')
a=sig('long',1);b=sig('follow',2,345600,text='Продолжение игрового события',origin='origin:other',score=65)
scenario('day4_followup',[step(0,[a],expected=[ev(a,[a])]),step(345600,[b],[link(a,b)],[ev(a,[a,b])],engagement=[en(b,345600,None,0)],metrics={'24h':m(1,1,0,0,1)})],'An explicit compatible follow-up can extend persistent event beyond hot-window retention.')
a=sig('persist',1);b=sig('persist',2,60,origin='origin:two')
scenario('restart_replay',[step(70,[a,b],[link(a,b)],[ev(a,[a,b])]),step(70,[a,b],[link(a,b)],[ev(a,[a,b])],restart=True)],'Restart restores exact revision journal and event anchor.')
a=sig('metric',1,published=False,origin=None);b=sig('metric',2,1,origin='origin:a')
scenario('unknown_metrics',[step(10,[a,b],[],[ev(a,[a]),ev(b,[b])],engagement=[en(a,9,None,None,None),en(b,10,0,None,0)])],'Unknown publication stays null, null engagement not converted to zero.')
a=sig('sim',1);b=sig('sim',2,1)
scenario('similarity_only',[step(2,[a,b],[link(a,b,kind='similarity',verified=False)],[ev(a,[a]),ev(b,[b])])],'Same text without verified link cannot merge.')
a=sig('single',1,score=100)
scenario('high_hype_no_authority',[step(1,[a],expected=[ev(a,[a])])],'High hype alone never creates a verified claim, draft, or publication.')
(HERE/'scenarios.json').write_text(json.dumps(dict(version='qa.signal-replay.1',scenarios=sc),ensure_ascii=False,indent=2)+'\n')
