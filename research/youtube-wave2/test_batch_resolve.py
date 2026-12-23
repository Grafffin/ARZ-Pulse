from batch_resolve import *
existing='UC'+'a'*22;new='UC'+'b'*22
samples={'Known':('video','12345678901'),'New':('video','abcdefghijk'),'Duplicate':('id',new),'Not game':('video','01234567890')}
calls=[]
def req(method,p):
 calls.append((method,p))
 if method=='videos':
  return [dict(id='12345678901',snippet=dict(channelId=existing,title='ARIZONA RP'),status=dict(privacyStatus='public')),
    dict(id='abcdefghijk',snippet=dict(channelId=new,title='Аризона РП',description='DO NOT STORE'),status=dict(privacyStatus='public')),
    dict(id='01234567890',snippet=dict(channelId='UC'+'c'*22,title='Other game'),status=dict(privacyStatus='public'))]
 return [dict(id=i,snippet=dict(title='Author'),contentDetails=dict(relatedPlaylists=dict(uploads='UU'+'a'*22))) for i in p['id'].split(',')]
r=batch_resolve(req,samples,{existing})
assert r['Known'][0]=='already_monitored' and r['New'][0]=='resolved' and r['Duplicate'][0]=='already_monitored' and r['Not game'][0]=='topic_unverified'
assert len(calls)==2 and 'DO NOT STORE' not in repr(r)
try:batch_resolve(lambda method,p:[{'id':'unexpected'}],samples,[]);assert False
except ValueError:pass
assert len(WAVE2)==11 and all((VID if kind=='video' else CID).fullmatch(ident) for kind,ident in WAVE2.values())
print('PASS two package calls, exact IDs, duplicates, game title, unrequested response rejected, no descriptions')
