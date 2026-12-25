"""Offline release planning only; no DB, server, scheduler or config writes.

Use known aggregate counts and explicit upper bounds, not a forecast of the
news volume. Rows and bytes are distinct; the 5 GiB/8 GiB guard is separate.
"""
import argparse,json,math
from cases.research.observed_queue import MAX_CASES,MAX_JOBS,MAX_LOG,MAX_CYCLES
from cases.research.reference_research_queue import MAX_RUNS

LIMITS={"cases":MAX_CASES,"jobs":MAX_JOBS,"log":MAX_LOG,"cycles":MAX_CYCLES,"reference_runs":MAX_RUNS}
def capacity_envelope(interval,days,counts,*,max_new_cases=None,max_new_generations=None,max_log_rows=None):
    if type(interval) is not int or not 60<=interval<=86400 or type(days) is not int or not 1<=days<=30:raise ValueError("invalid_horizon")
    if not isinstance(counts,dict) or set(counts)!=set(LIMITS) or any(v is not None and (type(v) is not int or v<0) for v in counts.values()):raise ValueError("invalid_aggregate_counts")
    for v in (max_new_cases,max_new_generations,max_log_rows):
        if v is not None and (type(v) is not int or v<0):raise ValueError("invalid_growth_bound")
    if max_new_cases is not None and max_new_generations is not None and max_new_cases>max_new_generations:raise ValueError("generations_below_new_cases")
    # Half-open window; immediate initial due pass, no manual invocations.
    scheduled=math.ceil(days*86400/interval)
    growth={"cases":max_new_cases,"jobs":None if max_new_generations is None else 11*max_new_generations,
            "log":max_log_rows,"cycles":scheduled,"reference_runs":scheduled}
    rows={}
    for name,cap in LIMITS.items():
        current=counts[name];increase=growth[name]
        total=None if current is None or increase is None else current+increase
        soft=(cap*9)//10
        rows[name]=dict(current=current,growth_upper_bound=increase,hard_limit=cap,headroom_limit=soft,
            projected_upper_bound=total,remaining_headroom=None if total is None else soft-total,
            status="unknown" if total is None else "hard_limit_exceeded" if total>=cap else "headroom_exceeded" if total>soft else "within_assumed_bound")
    states={r["status"] for r in rows.values()}
    overall="not_fit" if states&{"hard_limit_exceeded","headroom_exceeded"} else "unknown_inputs" if "unknown" in states else "within_assumed_bounds"
    return dict(schema="local_pilot_capacity_envelope.v1",days=days,interval_seconds=interval,scheduled_cycle_upper_bound=scheduled,
                max_manual_passes_assumed=0,rows=rows,state=overall,byte_limits_verified=False,
                live_counts_verified=False,production_deploy_authorized=False,publication_ready=False)

def examples():
    # An empty synthetic planning baseline, not actual installed counts.
    empty=dict.fromkeys(LIMITS,0)
    return dict(mode="synthetic_planning_only",scenarios=[capacity_envelope(i,7,empty) for i in (300,600,900)],
          bounded_example=capacity_envelope(900,7,empty,max_new_cases=28,max_new_generations=56,max_log_rows=7000),
          actual_live_envelope=capacity_envelope(900,7,dict.fromkeys(LIMITS)),external_calls=0)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.parse_args();print(json.dumps(examples(),indent=2,ensure_ascii=False))
