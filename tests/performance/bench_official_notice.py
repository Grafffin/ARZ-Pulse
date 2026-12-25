"""Local synthetic-only bounded reader benchmark; no network or production data."""
import json
import runpy
import statistics
import time
from pathlib import Path

def run():
    f=runpy.run_path("tests/test_workspace_official_notice.py")
    t=f["OfficialNotice"]();t.setUp()
    try:
        with t.m.db() as c:
            for i in range(3,5001):
                body=(f["CAR"] if i%50==0 else f["PROMO"] if i%50==1 else
                      "Возможно стартует акция Drake. " if i%13==0 else
                      "Новый автомобиль? " if i%11==0 else "Обычная публикация")
                f["F"]["message"](c,f["PEER"],i,t.now,body)
        vals=[]
        for _ in range(30):
            begin=time.perf_counter();d=t.read();vals.append((time.perf_counter()-begin)*1000)
        with t.m.db() as c:
            q=c.execute("""EXPLAIN QUERY PLAN WITH recent AS MATERIALIZED
              (SELECT chat,id,ts,substr(coalesce(text,''),1,16001) AS body
               FROM messages WHERE chat=? ORDER BY id DESC LIMIT ?)
               SELECT m.id,m.ts,m.body,l.revision,l.deleted,l.edit_ts FROM recent m
               LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id ORDER BY m.id DESC""",(f["PEER"],201)).fetchall()
        return {"fixture_rows":5000,"runs":30,"matched":d["matched"],"unresolved":d["unresolved_count"],
                "examined":d["examined"],"scan_limited":d["scan_limited"],"eligible_current_texts":d["eligible_current_texts"],
                "p50_ms":round(statistics.median(vals),3),"p95_ms":round(sorted(vals)[28],3),
                "query_plan":[r[3] for r in q],"production":False,"spend_usd":0}
    finally:t.tearDown()

if __name__=="__main__":
    print(json.dumps(run(),ensure_ascii=False,indent=2))
