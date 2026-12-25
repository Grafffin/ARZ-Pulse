"""Bounded public reward reports, identical local basis benchmark."""
import json,runpy,statistics,time
from unittest.mock import patch
from cases.research.observed_basis import read_current_basis
from editorial_ui.official_notice import notice_key
from editorial_ui.official_notice_corrections import NoticeCorrectionIndex
from editorial_ui import notice_reward_public
F=runpy.run_path("tests/test_workspace_reward_public_reports.py")
def main():
 t=F["RewardPublicReports"]();t.setUp()
 try:
  m=t.m;now=t.now;peer=F["PEER"];msg=F["MSG"];source=F["SOURCE"];keys=[]
  with m.db() as c:
   for i in range(20):
    mid=20+i;case=F["BODY"].replace("Fixture Case","Fixture Case "+str(i)).replace("123",str(200+i))
    msg(c,peer,mid,now-300,case);keys.append(notice_key(peer,mid))
   for i in range(32):
    ph=peer-i-1;source(m,c,"fixture_reward_"+str(i),ph,now)
    for j in range(6):msg(c,ph,j+2,now-50,"Fixture ordinary post")
    if i<12:
     report=F["REPORT"].replace("/10\n",f"/{20+i}\n").replace("Fixture Case","Fixture Case "+str(i)).replace("123",str(200+i))
     msg(c,ph,1,now-10,report)
  runs=8;dur={False:[],True:[]};cnt={False:[],True:[]};original=notice_reward_public.collect_public_reports
  for _ in range(runs):
   variants=[]
   for shared in (False,True):
    hits=[]
    def count(*args,**kwargs):hits.append(1);return original(*args,**kwargs)
    def read(app,c,now):
     ix=NoticeCorrectionIndex(app,c,now) if shared else None
     return [read_current_basis(app,c,k,now,notice_index=ix) for k in keys]
    start=time.perf_counter()
    with patch.object(notice_reward_public,"collect_public_reports",count):bases=t.p.p.p.snapshot(read,now)
    dur[shared].append((time.perf_counter()-start)*1000);cnt[shared].append(len(hits));variants.append(bases)
   assert variants[0]==variants[1] and all(x and x["card"]["notice_rule"]=="G04" for x in variants[0])
  r=dict(schema="local_reward_public_index_bench.v1",fixture_only=True,runs=runs,configured_public_channels=33,case_bases=20,public_posts=204,exact_reports=12,identical_full_bases=True,external_calls=0,model_calls=0,publication_ready=False)
  for shared,tag in ((False,"one_index_per_case"),(True,"one_index_per_snapshot")):
   a=sorted(dur[shared]);r[tag]=dict(p50_ms=round(statistics.median(a),3),p95_ms=round(a[-1],3),public_passes_per_run=cnt[shared])
  print(json.dumps(r,ensure_ascii=False,indent=2))
 finally:t.tearDown()
if __name__=="__main__":main()
