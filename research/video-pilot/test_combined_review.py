import tempfile,sqlite3,hashlib,json
from pathlib import Path
from combined_review import build,load_bundle,selected_manifest,transfer_selected,export_selected,MODEL_ID
def reject(fn):
 try:fn()
 except (ValueError,OSError):pass
 else:raise AssertionError("expected rejection")
with tempfile.TemporaryDirectory() as d:
 root=Path(d);job='a'*32;parent=root/'results'/(job+'-1');parent.mkdir(parents=True)
 media=root/'recording.mp4';media.write_bytes(b'owned fixture')
 digest=hashlib.sha256(media.read_bytes()).hexdigest()
 base=dict(version='0.1',rights='owner',input_sha256=digest,duration=40.0,candidates=[dict(id=1,start=1,end=10,topics=['аукцион'],low_confidence=False),dict(id=2,start=20,end=31,topics=['экономика'],low_confidence=False)])
 result=parent/'panel-review.json';result.write_text(json.dumps(base))
 words=[dict(start=i,end=i+.8,word='test',probability=.9) for i in range(40)]
 (parent/'words.json').write_text(json.dumps(words))
 with sqlite3.connect(root/'jobs.sqlite') as c:
  c.execute('CREATE TABLE jobs(id TEXT,state TEXT,rights TEXT,hash TEXT,result TEXT,attempts INTEGER,path TEXT,source TEXT)')
  c.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)',(job,'done','owner',digest,str(result),1,str(media),'youtube:Abcdef12345'))
 sem=dict(version='0.1',model=MODEL_ID,rights='owner',input_sha256=digest,duration=40.0,windows=3,elapsed_seconds=1.0,status='requires_human_review',candidates=[dict(start=2.,end=12.,topic='аукцион',positive_similarity=.8,negative_similarity=.7,margin=.1,low_confidence=False,status='requires_review'),dict(start=32.,end=39.,topic='проблема',positive_similarity=.75,negative_similarity=.7,margin=.05,low_confidence=False,status='requires_review')])
 side=root/'semantic.json';side.write_text(json.dumps(sem));out=root/'bundle.json'
 r=build(root,job,out,side);assert r==dict(total=3,semantic=2,lexical=2,both=1)
 row,b=load_bundle(root,job,out);assert b['candidates'][0]['methods']==['lexical','semantic']
 assert b['candidates'][0]['start']<1 and b['candidates'][0]['end']>12
 m=selected_manifest(b,[1,3]);assert set(m)=={'version','rights','input_sha256','duration','candidates'} and set(m['candidates'][0])=={'id','start','end','topics','low_confidence'}
 calls=[]
 def send(*args):calls.append(args);return 'imported'
 reject(lambda:transfer_selected(root,job,out,[1],'http://localhost:8788',2,'token',False,send))
 reject(lambda:transfer_selected(root,job,out,[1],'http://localhost:8788',2,'token','yes',send))
 assert transfer_selected(root,job,out,[1,3],'http://localhost:8788',2,'token',True,send)=='imported'
 assert calls[-1][-1]==m and calls[-1][2:5]==('youtube','Abcdef12345',2)
 def clip(path,manifest,candidate,output):
  data=json.loads(manifest.read_text());assert len(data['candidates'])==1 and data['candidates'][0]['id']==candidate
  return {'fixture':True}
 assert export_selected(root,job,out,1,root/'clip.mp4',True,clip)=={'fixture':True}
 reject(lambda:export_selected(root,job,out,99,root/'clip.mp4',True,clip))
 reject(lambda:build(root,job,out,side)) # no overwrite
 media.write_bytes(b'tampered')
 reject(lambda:load_bundle(root,job,out))
 media.write_bytes(b'owned fixture')
 out.write_text(json.dumps(b|{'context':'should not escape'}));reject(lambda:load_bundle(root,job,out))
 out.write_text(json.dumps(b))
 side.write_text(json.dumps(sem|{'input_sha256':'0'*64}));reject(lambda:build(root,job,root/'bad.json',side))
 with sqlite3.connect(root/'jobs.sqlite') as c:c.execute("UPDATE jobs SET source='local:other'")
 reject(lambda:transfer_selected(root,job,out,[1],'http://localhost:8788',2,'token',True,send))
 print('PASS merge/dedup/word edges, exact rights and source hash, reject tampering/overwrite, explicit selected-only manifest/clip, no automatic transfer')
