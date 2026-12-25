"""Paired local snapshot comparison: one shared scan for G02/F11 vs two scans."""
import json,runpy,statistics,time
from editorial_ui import notice_fix_tests as linked
F=runpy.run_path("tests/test_workspace_speed_reports.py")
fixture=F["Reports"]();fixture.setUp()
try:
    fixture.add();fixture.add(F["FIX"]["BODY"],20,100)
    for i in range(32):
        peer=F["PEER"]-i-1;handle="fixture_pool_"+str(i)
        fixture.public(F["REPORT"],handle,peer,1)
        fixture.public(F["FIX"]["REPORT"].replace("/10","/20"),handle,peer,2)
        with fixture.m.db() as c:
            for mid in range(3,19):F["MSG"](c,peer,mid,fixture.now-30,"Fixture unrelated game post")
    def run(app,c,now):
        def old():return [linked.collect(app,c,now,F["PEER"],kind=k) for k in ("F11","G02")]
        def new():
            pool=linked.scan_public_linked_posts(app,c,now,F["PEER"])
            return [linked.collect(app,c,now,F["PEER"],kind=k,snapshot=pool) for k in ("F11","G02")]
        assert old()==new()
        times={"two_scans":[],"one_shared":[]}
        for i in range(15):
            observations={}
            for tag,fn in (("two_scans",old),("one_shared",new)) if i%2==0 else (("one_shared",new),("two_scans",old)):
                t=time.perf_counter_ns();observations[tag]=fn();times[tag].append((time.perf_counter_ns()-t)/1e6)
            assert observations["two_scans"]==observations["one_shared"]
        p50={k:round(statistics.median(v),3) for k,v in times.items()}
        p95={k:round(sorted(v)[-1],3) for k,v in times.items()} # nearest rank ceil(.95*15)
        return dict(method="paired_synthetic_current_snapshot",channels=33,public_posts=576,paired_runs=15,identical=True,
                    scans_per_pair={"two_scans":2,"one_shared":1},p50_ms=p50,p95_ms=p95,
                    speedup_p50=round(p50["two_scans"]/p50["one_shared"],2),external_calls=0)
    print(json.dumps(fixture.p.snapshot(run,fixture.now),indent=2))
finally:fixture.tearDown()
