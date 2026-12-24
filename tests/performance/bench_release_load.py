"""P61 simulated 24h downtime, priority ingress, storage and restart.
No network, no real filesystem exhaustion, no production deletion.
"""
import json,sqlite3,tempfile,time,statistics
from pathlib import Path
from storage.policy import Snapshot,Reservation,decide,retention_candidates,DATA_CAP,FREE_FLOOR,MIB,GIB

def run():
    t0=time.perf_counter_ns()
    with tempfile.TemporaryDirectory(prefix="arz-load-fixture-") as root:
        path=Path(root)/"backlog.db"
        # Source observations retained in fixture backlog while collector is
        # paused. Not a claim that providers retain unlimited real history.
        with sqlite3.connect(path) as c:
            c.execute("CREATE TABLE backlog(id INTEGER PRIMARY KEY,stamp INTEGER NOT NULL,kind TEXT NOT NULL,revision INTEGER NOT NULL,state TEXT NOT NULL)")
            c.execute("CREATE TABLE accepted(id INTEGER PRIMARY KEY, revision INTEGER NOT NULL)")
            for minute in range(1440):
                kind="correction" if minute%30==0 else "ordinary"
                c.execute("INSERT INTO backlog VALUES(?,?,?,?,?)",(minute,minute*60,kind,1,"queued"))
        high=Snapshot(DATA_CAP-16*MIB,FREE_FLOOR+4*MIB)
        reserve=Reservation(2*MIB,2*MIB,2*MIB)
        denied=decide(high,reserve)
        assert not denied["ingest_allowed"]
        # Restart during a blocked window preserves backlog. Do not lose or
        # fake success. Once resource snapshot recovers, dispatch priority and
        # oldest ordinary in a deterministic 3:1 sequence.
        with sqlite3.connect(path) as c:
            assert c.execute("SELECT count(*) FROM backlog WHERE state='queued'").fetchone()[0]==1440
            assert c.execute("SELECT count(*) FROM accepted").fetchone()[0]==0
        recovered=Snapshot(3*GIB,15*GIB)
        assert decide(recovered,reserve,previously_paused=True)["ingest_allowed"]
        now=86400;ages=[];first=[];n=0;priority_delays=[]
        while True:
            with sqlite3.connect(path) as c:
                c.execute("BEGIN IMMEDIATE")
                preferred="ordinary" if n%4==3 else "correction"
                row=c.execute("SELECT id,stamp,kind,revision FROM backlog WHERE state='queued' ORDER BY CASE WHEN kind=? THEN 0 ELSE 1 END,stamp,id LIMIT 1",(preferred,)).fetchone()
                if not row:break
                id,stamp,kind,rev=row
                c.execute("INSERT OR IGNORE INTO accepted VALUES(?,?)",(id,rev))
                c.execute("UPDATE backlog SET state='done' WHERE id=? AND revision=?",(id,rev))
            if n<12:first.append(kind)
            ages.append(now-stamp)
            if kind=="correction":priority_delays.append(now-86400)
            n+=1;now+=1
        with sqlite3.connect(path) as c:
            count=c.execute("SELECT count(*) FROM accepted").fetchone()[0]
            assert count==1440 and c.execute("SELECT count(*) FROM backlog WHERE state='queued'").fetchone()[0]==0
            assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        retention=retention_candidates([dict(archive_id="fixture:old",bytes=300*MIB,created_at=1,verified=True,backup_verified=True,backup_outside_data=True,backup_proof="fixture:verified",pinned=False),
           dict(archive_id="fixture:pinned",bytes=100*MIB,created_at=1,verified=True,backup_verified=True,backup_outside_data=True,backup_proof="fixture:verified",pinned=True)],now=86400*60,age_seconds=86400*30)
        assert not retention["deletion_allowed"]
        p95=lambda v:sorted(v)[int(.95*(len(v)-1))]
        return dict(synthetic=True,downtime_hours=24,queued=1440,priority=48,blocked_ingest=True,storage_reasons=denied["reasons"],
                    after_recovery_completed=count,duplicates=count-n,priority_dispatch_p95_seconds=p95(priority_delays),
                    backlog_age_p95_seconds=p95(ages),first_dispatch=first,simulated_drain_seconds=now-86400,
                    dry_run_retention_bytes=retention["potential_bytes"],retention_deleted_bytes=0,
                    fixture_db_bytes=path.stat().st_size,wall_test_ms=round((time.perf_counter_ns()-t0)/1e6,3))
if __name__=="__main__":
    print(json.dumps(run(),indent=2))
