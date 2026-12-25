"""Fixture-only benchmark: same case projections with one held correction index."""
import json,runpy,statistics,time
from unittest.mock import patch
from cases.research.observed_basis import read_current_basis
from editorial_ui.official_notice import notice_key
from editorial_ui.official_notice_corrections import NoticeCorrectionIndex
F=runpy.run_path("tests/test_workspace_notice_correction_review.py")

def main():
    t=F["CorrectionReview"]();t.setUp()
    try:
        m=t.m;now=t.now;peer=F["PEER"];msg=F["MSG"]
        with m.db() as c:
            for i in range(20,40):msg(c,peer,i,now-200,F["OLD"])
            for i in range(40,52):
                target=20+(i-40)//2
                msg(c,peer,i,now-50,F["HEADER"].replace("/10\n",f"/{target}\n")+F["NEW"])
            for i in range(52,190):msg(c,peer,i,now-30,"Обычное сообщение без уточнений.")
            for i in range(31):
                F["F"]["F"]["F"]["source"](m,c,"fixture_corr_"+str(i),peer-100-i,now)
        keys=[notice_key(peer,i) for i in range(20,40)]
        p50={False:[],True:[]};counts={False:[],True:[]}
        original=NoticeCorrectionIndex._build
        for _ in range(10):
            variants=[]
            for shared in (False,True):
                builds=[]
                def count(ix):
                    builds.append(ix)
                    return original(ix)
                def read(app,c,now):
                    ix=NoticeCorrectionIndex(app,c,now) if shared else None
                    return [read_current_basis(app,c,k,now,notice_index=ix) for k in keys]
                start=time.perf_counter()
                with patch.object(NoticeCorrectionIndex,"_build",count):
                    bases=t.p.snapshot(read,now)
                p50[shared].append((time.perf_counter()-start)*1000);counts[shared].append(len(builds))
                variants.append(bases)
            assert variants[0]==variants[1]
        cases=variants[0]
        report=dict(schema="local_notice_correction_index_bench.v1",fixture_only=True,runs=10,
                    cases=len(keys),peer_messages=174,configured_public_channels=32,
                    comparable_correction_posts=12,blocked_drafts=sum(b["card"]["state"]=="conflict_review" for b in cases),
                    identical_full_bases=True,external_calls=0,model_calls=0,publication_ready=False)
        for shared,tag in ((False,"one_index_per_case"),(True,"one_index_per_snapshot")):
            data=sorted(p50[shared]);report[tag]=dict(p50_ms=round(statistics.median(data),3),p95_ms=round(data[9],3),index_builds_per_run=counts[shared])
        print(json.dumps(report,ensure_ascii=False,indent=2))
    finally:t.tearDown()

if __name__=="__main__":main()
