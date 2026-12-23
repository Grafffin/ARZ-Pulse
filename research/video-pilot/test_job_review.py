import tempfile,sqlite3,hashlib,json
from pathlib import Path
from job_review import load_job,transfer,export_clip
def rejected(fn):
 try:fn()
 except (ValueError,OSError):pass
 else:raise AssertionError('expected rejection')
with tempfile.TemporaryDirectory() as d:
 root=Path(d);job='a'*32;parent=root/'results'/(job+'-1');parent.mkdir(parents=True)
 media=root/'recording.mp4';media.write_bytes(b'owned fixture')
 digest=hashlib.sha256(media.read_bytes()).hexdigest()
 m=dict(version='0.1',rights='owner',input_sha256=digest,duration=30.0,candidates=[dict(id=1,start=1,end=10,topics=['аукцион'],low_confidence=False)])
 result=parent/'panel-review.json';result.write_text(json.dumps(m))
 with sqlite3.connect(root/'jobs.sqlite') as c:
  c.execute('CREATE TABLE jobs(id TEXT,state TEXT,rights TEXT,hash TEXT,result TEXT,attempts INTEGER,path TEXT,source TEXT)')
  c.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?)',(job,'done','owner',digest,str(result),1,str(media),'youtube:Abcdef12345'))
 assert load_job(root,job)[2]==m
 calls=[]
 def send(*args):calls.append(args);return 'imported'
 rejected(lambda:transfer(root,job,'http://127.0.0.1:8788',2,'token',False,send))
 assert transfer(root,job,'http://127.0.0.1:8788',2,'token',True,send)=='imported'
 assert calls[0][2:5]==('youtube','Abcdef12345',2) and len(calls)==1
 assert calls[0][-1]==m
 def clip(*args):calls.append(args);return {'clip':'fixture'}
 assert export_clip(root,job,1,root/'out.mp4',True,clip)=={'clip':'fixture'}
 assert calls[-1][:3]==(media,result,1)
 rejected(lambda:export_clip(root,job,9,root/'out.mp4',True,clip))
 # A manifest with raw context or arbitrary tag cannot leave the queue.
 result.write_text(json.dumps(dict(m,context='private')))
 rejected(lambda:load_job(root,job))
 result.write_text(json.dumps(m|{'candidates':[m['candidates'][0]|{'topics':['free-form text']}] }))
 rejected(lambda:load_job(root,job))
 result.write_text(json.dumps(m))
 media.write_bytes(b'changed')
 rejected(lambda:transfer(root,job,'http://127.0.0.1:8788',2,'token',True,send))
 media.write_bytes(b'owned fixture')
 with sqlite3.connect(root/'jobs.sqlite') as c:c.execute("UPDATE jobs SET source='local:sample'")
 rejected(lambda:transfer(root,job,'http://127.0.0.1:8788',2,'token',True,send))
 print('PASS exact job ID, source binding/hash/rights, local clip selection, whitelist/minimal manifest, explicit transfer and local-only rejection')
