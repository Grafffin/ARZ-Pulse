from editorial_policy import *
import json
s=[dict(type='forum_thread',date_precision='unknown',same_origin_group=1),dict(type='forum_reply_reference',date_precision='exact',same_origin_group=2)]
def packet(kind='complaint',reason='no_direct_evidence',verification='needs_review',src=s):
 return build_packet(local_event_id='forum:123',revision=2,kind=kind,reason=reason,verification=verification,topics=['инвентарь'],sources=src)['payload']
p=packet();assert 'forum:123' not in repr(p) and p['required_action']=='review_original'
result={'priority':'high','action':'review_original','topic':'инвентарь','refs':['S1','S2']}
v=validate(p,result);assert not v['publication_ready'] and not v['independent_confirmation'] and v['verification']=='needs_review'
def reject(fn):
 try:fn();raise AssertionError('unsafe output accepted')
 except ValueError:pass
reject(lambda:validate(p,dict(result,publication_ready=True)))
reject(lambda:validate(p,dict(result,refs=['https://example.com'])))
reject(lambda:validate(p,dict(result,action='review_authority')))
reject(lambda:validate(p,dict(result,topic='private actor')))
reject(lambda:packet(src=[dict(s[0],title='SECRET')]))
q=packet(reason='conflict',verification='conflict');assert q['required_action']=='check_conflict'
assert validate(q,dict(result,action='check_conflict'))['verification']=='conflict'
assert route(p,0)['model']=='z-ai/glm-5.3-flash' and route(p,.05) is None
assert verifier(p,v,0)['model']=='google/gemini-3.8-flash' and verifier(p,v,.05) is None
r=packet(reason='outside_window');assert route(r,0) is None
assert validate(r,dict(result,action='hold_archive'))['priority']=='low'
assert schema(p)['properties']['refs']['items']['enum']==['S1','S2']
print('PASS strict opaque packet, no raw title/body/URL/profile, model cannot publish or change evidence, action guard, price ceiling, daily cap, high-priority verifier')
