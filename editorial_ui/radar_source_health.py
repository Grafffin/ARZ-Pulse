"""Read-only local collector observations; does not diagnose the game.
A recent success is a freshness hint, not proof of continuous coverage.
No source names, provider error text, addresses or raw message contents.
"""
from collections import Counter

def read_source_health(c,peers,now,*,selection_limited=False):
    if not c.in_transaction or c.execute("PRAGMA query_only").fetchone()[0]!=1:raise ValueError("read_only_snapshot")
    if type(now) is not int or now<1 or not isinstance(peers,dict) or len(peers)>512 or type(selection_limited) is not bool:raise ValueError("source_health_bounds")
    counts=Counter();ages=[]
    if peers:
        marks=",".join("?" for _ in peers)
        # Exact handle/peer matching avoids attributing another alias's health.
        raw=c.execute(f"""SELECT peer,lower(name),status,success,checked,interval
            FROM sources WHERE peer IN ({marks}) ORDER BY peer,lower(name) LIMIT 1025""",tuple(sorted(peers))).fetchall()
        found={}
        for peer,handle,status,last,checked,interval in raw[:1024]:
            if isinstance(handle,str) and handle==peers.get(peer,"").casefold():
                found.setdefault(peer,[]).append((status,last,checked,interval))
        limit_hit=len(raw)>1024
        for peer in peers:
            rows=found.get(peer,[])
            if len(rows)!=1:counts["unknown_mapping"]+=1;continue
            status,last,checked,interval=rows[0]
            if type(last) is not int or not 1<=last<=now or type(checked) is not int or not 0<=checked<=now or type(interval) is not int or not 1<=interval<=86400:
                counts["unknown_stamp"]+=1;continue
            age=now-last;ages.append(age)
            if status=="Очередь: продолжение":state="partial_poll"
            elif isinstance(status,str) and status.startswith("FloodWait "):state="provider_pause"
            elif status=="Официальный канал: требуется подтверждение":state="identity_unavailable"
            elif status=="Опрос OK" and checked>last:state="unknown_stamp"
            elif status=="Опрос OK":state="fresh_recorded_success" if age<=max(900,2*interval) else "stale_success"
            elif checked>last:state="collector_error_recorded"
            else:state="unknown_status"
            counts[state]+=1
    else:limit_hit=False
    count=len(peers)
    return dict(schema="local_radar_collector_health.v1",eligible_channels=count,states=dict(sorted(counts.items())),
                freshest_success_age_seconds=min(ages) if ages else None,oldest_success_age_seconds=max(ages) if ages else None,
                all_fresh_recorded_success=bool(count and counts["fresh_recorded_success"]==count and not (selection_limited or limit_hit)),
                selection_limited=selection_limited,registry_scan_limited=limit_hit,continuous_coverage_proven=False,
                game_outage_confirmed=None,external_calls=0)
