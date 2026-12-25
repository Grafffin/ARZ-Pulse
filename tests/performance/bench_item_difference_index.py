"""F06 fixture, identical exact bases; no live data or model."""
import json,runpy,statistics,time
from unittest.mock import patch
from cases.research.observed_basis import read_current_basis
from editorial_ui.official_notice import notice_key
from editorial_ui.official_notice_corrections import NoticeCorrectionIndex
F=runpy.run_path("tests/test_workspace_item_differences.py")

def main():
 t=F["ItemDifferences"]();t.setUp()
 try:
  m=t.m;now=t.now;peer=F["PEER"];msg=F["MSG"]
  keys=[]
  with m.db() as c:
   for i in range(50):
    a=F["D8"].replace("321",str(500+i)).replace("Fixture Ring","Fixture Ring "+str(i))
    b=a.replace("0%","15%")
    mid=10+2*i
    msg(c,peer,mid,now-300,a);msg(c,peer,mid+1,now-100,b)
    if i<20:keys.append(notice_key(peer,mid+1))
   for i in range(110,207):msg(c,peer,i,now-10,"Fixture filler")
  durations={False:[],True:[]};counts={False:[],True:[]};original=NoticeCorrectionIndex._build
  for _ in range(10):
   variants=[]
   for shared in (False,True):
    builds=[]
    def count(ix):
     builds.append(1)
     return original(ix)
    def read(app,c,now):
     ix=NoticeCorrectionIndex(app,c,now) if shared else None
     return [read_current_basis(app,c,k,now,notice_index=ix) for k in keys]
    start=time.perf_counter()
    with patch.object(NoticeCorrectionIndex,"_build",count):bases=t.p.snapshot(read,now)
    durations[shared].append((time.perf_counter()-start)*1000);counts[shared].append(len(builds));variants.append(bases)
   assert variants[0]==variants[1] and all(x and x["card"]["notice_rule"]=="F06" for x in variants[0])
  r=dict(schema="local_item_difference_index_bench.v1",fixture_only=True,runs=10,peer_messages=200,
          exact_same_version_pairs=50,case_bases=len(keys),identical_full_bases=True,external_calls=0,model_calls=0,publication_ready=False)
  for shared,tag in ((False,"one_index_per_case"),(True,"one_index_per_snapshot")):
   data=sorted(durations[shared]);r[tag]=dict(p50_ms=round(statistics.median(data),3),p95_ms=round(data[-1],3),index_builds_per_run=counts[shared])
  print(json.dumps(r,ensure_ascii=False,indent=2))
 finally:t.tearDown()
if __name__=="__main__":main()
