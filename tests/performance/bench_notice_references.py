"""Synthetic source references: bounded retro lookup with real SQLite and local pilot."""
import json,runpy,statistics,time
from unittest.mock import patch
from editorial_ui.radar_intake import read_radar_intake
from editorial_ui.official_notice import current_source

def run():
    f=runpy.run_path("tests/test_workspace_official_notice_pilot.py")
    t=f["NoticePilot"]();t.setUp()
    try:
        # All 12 targets retained but outside initial 24h admission; recent
        # exact blog links across 128 configured public fixture sources.
        with t.m.db() as c:
            c.execute("UPDATE messages SET ts=? WHERE chat=? AND id IN (1,2)",(t.now-36*3600,f["PEER"]))
            targets=[1,2]+list(range(10,20))
            for mid in targets[2:]:f["F"]["F"]["message"](c,f["PEER"],mid,t.now-36*3600,f["CAR"])
            for i in range(128):
                peer=f["PEER"]-100-i
                f["F"]["F"]["source"](t.m,c,"fixture_blog_"+str(i),peer,t.now)
                for j in range(4):
                    target=targets[(i*4+j)%12]
                    f["F"]["F"]["message"](c,peer,j+1,t.now-j,"https://t.me/arizona_rpcom/"+str(target))
        radar=[];pilot=[];gate_calls=[]
        for _ in range(20):
            with patch("editorial_ui.official_notice.current_source",wraps=current_source) as spy:
                start=time.perf_counter();r=t.snapshot(read_radar_intake,t.now);radar.append((time.perf_counter()-start)*1000)
                gate_calls.append(spy.call_count)
            start=time.perf_counter();leads=t.discovery(set(),t.now,6);pilot.append((time.perf_counter()-start)*1000)
        a=r["notice_reference_activity"]
        return dict(fixture_channels=129,fixture_pointer_messages=512,fixture_target_notices=12,
                    pointer_messages=a["exact_pointer_messages"],distinct_current_notices=a["distinct_current_notices"],
                    representatives=len(a["representatives"]),display_rows=len(a["rows"]),scan_limited=a["scan_limited"],
                    source_proof_gates_per_radar=max(gate_calls),leads=len(leads),runs=20,
                    radar_p50_ms=round(statistics.median(radar),3),radar_p95_ms=round(sorted(radar)[18],3),
                    pilot_discovery_p50_ms=round(statistics.median(pilot),3),pilot_discovery_p95_ms=round(sorted(pilot)[18],3),
                    production=False,external_calls=0,spend_usd=0)
    finally:t.tearDown()

if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
