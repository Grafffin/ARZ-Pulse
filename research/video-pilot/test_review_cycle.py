import json, tempfile, time, unittest, hashlib
from pathlib import Path
from unittest.mock import patch
import local_queue as w
import review_cycle as r
import combined_review as c

class ReviewCycle(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.q=w.Queue(self.root/'queue');self.model=self.root/'model';self.model.mkdir()
  for n in ('model.onnx','tokenizer.json'):(self.model/n).write_bytes(b'local-fixture')
  self.calls=[]
 def tearDown(self):self.tmp.cleanup()
 def job(self,n,rights='owner',state='done'):
  job=('%032x'%n);p=self.root/('owned'+str(n));p.write_bytes(b'authorized fixture');digest=hashlib.sha256(p.read_bytes()).hexdigest()
  out=self.q.results/(job+'-1');out.mkdir();manifest=out/'panel-review.json'
  manifest.write_text(json.dumps(dict(version='0.1',rights=rights,input_sha256=digest,duration=40.,candidates=[dict(id=1,start=1,end=10,topics=['аукцион'],low_confidence=False)])))
  (out/'words.json').write_text(json.dumps([dict(start=i,end=i+.8,word='test',probability=.9) for i in range(40)]))
  with self.q.db() as db:db.execute('INSERT INTO jobs(id,source,hash,path,rights,state,attempts,result) VALUES(?,?,?,?,?,?,1,?)',(job,'local:'+str(n),digest,str(p),rights,state,str(manifest)))
  return job,p,out
 def runner(self,args,**kw):
  self.calls.append(args[:2]);assert kw['env']['HF_HUB_OFFLINE']=='1'
  job=args[args.index('--job')+1];out=Path(args[args.index('build')+1]);_,_,base=c.load_job(self.q.root,job,verify_source=True)
  sem=dict(version='0.1',model=c.MODEL_ID,rights=base['rights'],input_sha256=base['input_sha256'],duration=base['duration'],windows=1,elapsed_seconds=1.,status='requires_human_review',candidates=[dict(start=2.,end=12.,topic='аукцион',positive_similarity=.8,negative_similarity=.7,margin=.1,low_confidence=False,status='requires_review')]);s=out.parent/'fixture-semantic.json';s.write_text(json.dumps(sem));c.build(self.q.root,job,out,semantic_path=s)
  class Finished:
   pid=2147483647;returncode=0
   def poll(self):return 0
  return Finished()
 def tick(self):
  with patch.object(self.q,'resource_ok',return_value=True):return r.review_tick(self.q,self.model,runner=self.runner)
 def test_auto_local_only_and_restart(self):
  job,_,folder=self.job(1);self.job(2,'unknown');self.job(3,state='pending')
  self.assertEqual(self.tick(),'review_done');self.assertEqual(self.tick(),'review_idle');self.assertEqual(len(self.calls),1)
  self.assertEqual(r.summary(w.Queue(self.q.root)),dict(awaiting_review=0,review_states={'done':1},upload_enabled=False,publication_ready=False))
  row,b=c.load_bundle(self.q.root,job,folder/'auto-combined-1.json');self.assertEqual(b['candidates'][0]['methods'],['lexical','semantic']);self.assertEqual(b['status'],'requires_human_review');self.assertEqual(r.ready(self.q)['ready_for_human_review'],[{'job':job,'bundle':str((folder/'auto-combined-1.json').relative_to(self.q.root)),'candidates':1}]);(folder/'auto-combined-1.json').write_text('{}');self.assertEqual(r.ready(self.q)['ready_for_human_review'],[])
 def test_hash_and_rights_bypass_rejected(self):
  job,p,folder=self.job(1);p.write_bytes(b'tampered');self.assertEqual(self.tick(),'review_validation_failed');self.assertFalse(self.calls);self.assertFalse((folder/'auto-combined-1.json').exists())
 def test_shared_lease_and_recovery(self):
  job,_,_=self.job(1);self.job(2,state='pending');now=int(time.time());owned=r.claim(self.q,now);self.assertEqual(owned,(job,1));self.assertIsNone(self.q.claim(now));self.assertIsNone(r.claim(self.q,now));self.assertEqual(r.claim(self.q,now+r.REVIEW_LEASE),(job,2));self.assertFalse(r.finish(self.q,job,1,''));self.assertTrue(r.finish(self.q,job,2,''));self.assertIsNotNone(self.q.claim(now+r.REVIEW_LEASE+1))
 def test_does_not_replace_manual(self):
  job,_,folder=self.job(1);out=folder/'auto-combined-1.json';out.write_text('existing');self.assertEqual(self.tick(),'review_validation_failed');self.assertEqual(out.read_text(),'existing');self.assertFalse(self.calls)
 def test_pressure_and_cancelled(self):
  self.job(1,state='cancelled');self.assertEqual(self.tick(),'review_idle');self.job(2)
  with patch.object(self.q,'resource_ok',return_value=False):self.assertEqual(r.review_tick(self.q,self.model,runner=self.runner),'review_resources_paused')
  self.assertEqual(r.summary(self.q)['awaiting_review'],1);self.assertFalse(self.calls)
if __name__=='__main__':unittest.main()
