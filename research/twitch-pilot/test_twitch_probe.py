import tempfile
from pathlib import Path
from twitch_probe import *
clock=[1798000000]
cid='a'*32;secret='b'*32;token='c'*32
calls=[]
mode=['ok']
def fake(method,endpoint,params,headers):
 calls.append((method,endpoint,params,headers))
 if endpoint==AUTH+'token':
  assert method=='POST' and params['grant_type']=='client_credentials'
  return 200,{},dict(access_token=token,expires_in=7200)
 if endpoint==AUTH+'validate':
  assert headers['Authorization']=='OAuth '+token
  return 200,{},dict(client_id=cid,scopes=[],expires_in=7200,**({'user_id':'100'} if mode[0]=='user_token' else {}))
 assert headers['Authorization']=='Bearer '+token and headers['Client-Id']==cid
 if mode[0]=='429':return 429,{'Ratelimit-Reset':str(clock[0]+120)},{}
 if mode[0]=='401':return 401,{},{}
 if endpoint.endswith('/users'):
  assert 'login' in params
  return 200,{},dict(data=[{'login':'arz_online','id':'12','email':'dontkeep@example.com'},{'login':'attacker','id':'13'}])
 if endpoint.endswith('/streams'):
  assert params['user_id']==['12']
  row={'id':'123','user_id':'12','type':'live','title':'Arizona RP https://bad.test @handle','started_at':'2026-12-23T12:00:00Z'}
  return 200,{},dict(data=[row,row,dict(row,user_id='13',id='124')])
 if endpoint.endswith('/videos'):
  assert params['user_id']=='12'
  row=dict(id='456',user_id='12',viewable='public',title='test VOD',created_at='2026-12-23T12:00:00Z',description='IGNORED')
  return 200,{},dict(data=[row,dict(row,id='457',viewable='private')])
 if endpoint.endswith('/clips'):
  assert params['broadcaster_id']=='12' and 'started_at' in params
  return 200,{},dict(data=[dict(id='some-clip',broadcaster_id='12',creator_id='34',creator_name='IGNORED',title='Подборка',created_at='2026-12-23T12:00:00Z')])
 raise AssertionError(endpoint)
def fails(fn,reason):
 try:fn()
 except ProbeError as e:assert reason in str(e),e
 else:raise AssertionError(reason)
p=TwitchProbe(cid,secret,fake,lambda:clock[0])
assert not calls
snapshot=p.poll(include_archive=True)
assert snapshot['resolved']==1 and snapshot['missing']==6 and len(snapshot['rows'])==3
assert {x['kind'] for x in snapshot['rows']}=={'live','vod','clip'}
assert 'bad.test' not in repr(snapshot) and 'IGNORED' not in repr(snapshot) and 'attacker' not in repr(snapshot) and token not in repr(snapshot)
assert snapshot['rows'][0]['topic']=='Arizona RP' and 'arizona' not in snapshot['rows'][1]['topic']
assert len(calls)==6 and len(calls[2][2]['login'])==7
fails(p.poll,'minimum')
clock[0]+=900
assert len(p.poll(include_candidates=True)['rows'])==1
assert len(calls[-2][2]['login'])==14
clock[0]+=3601
assert p.current() is None
mode[0]='429';fails(p.poll,'rate limited');assert p.cooldown==clock[0]+120 and p.current() is None
clock[0]+=900
mode[0]='401';fails(p.poll,'authorization rejected');assert p.disabled
c=len(calls);clock[0]+=900;fails(p.poll,'provider paused');assert len(calls)==c
mode[0]='user_token';p=TwitchProbe(cid,secret,fake,lambda:clock[0]);fails(p.poll,'not a matching app token')
assert p.disabled
with tempfile.TemporaryDirectory() as d:
 q=Path(d)/'key';q.write_text(json.dumps(dict(client_id=cid,client_secret=secret)));q.chmod(0o644)
 fails(lambda:load_credentials(q),'0600');q.chmod(0o600);assert load_credentials(q)==(cid,secret)
 link=Path(d)/'link';link.symlink_to(q);fails(lambda:load_credentials(link),'unsafe')
print('PASS: disabled by default, verified channel batch, 7+7 candidates, live/VOD/clip metadata, private content skipped, dedup, redaction, TTL, rate limit, auth stop, file permissions')
