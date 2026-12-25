"""Current read-side queue status; never trust a recorded 'done' alone."""
from cases.brief.dependencies import digest
from .observed_basis import verify_basis
from .observed_queue import EXECUTABLE,STATES,_expected_jobs_verified,valid_recorded_result
from collections import Counter
import re

def current_status(snapshot,basis,now):
    b=verify_basis(basis)
    old=snapshot.get("case");rows=snapshot.get("jobs",[])
    if not isinstance(rows,list) or len(rows)>11 or type(now) is not int or now<1:raise ValueError("queue_status_bounds")
    empty=dict(schema="case_investigation_status.v1",state="not_queued",generation=0,local_expected=None,local_completed=None,
               blocked_external_or_proof=None,invalid_records=None,extra_invalid_records=None,jobs=[],publication_ready=False,confirmed_event=False)
    if old is None:return empty
    gen=old["generation"];empty["generation"]=gen
    if type(gen) is not int or not 1<=gen<=2**31-1 or type(old.get("observed_at")) is not int or not 1<=old["observed_at"]<=now:return dict(empty,state="local_check_unavailable")
    if old["state"]!="active" or any(old.get(k)!=b[k] for k in ("case_key","revision","projection","plan_digest","fingerprint")):return dict(empty,state="basis_changed")
    expected={x["operation"]:x for x in _expected_jobs_verified(b)};by={};invalid=0
    for job in rows:
        op=job.get("operation")
        if op not in expected or op in by:
            invalid+=1;continue
        by[op]=job
    extra_invalid=invalid
    jobs=[];counts=Counter()
    for op,plan in expected.items():
        job=by.get(op);reason="missing_or_invalid_local_record";state="invalid_record";due=None;attempts=0;recorded="unknown"
        if job:
            recorded=job["state"] if job.get("state") in STATES else "unknown"
            valid=(job.get("case_key")==b["case_key"] and job.get("generation")==gen and job.get("revision")==b["revision"] and job.get("fingerprint")==b["fingerprint"] and
                   job.get("operation")==op and job.get("priority")==plan["priority"] and job.get("id")==digest([b["case_key"],gen,b["fingerprint"],op]) and
                   recorded in STATES and type(job.get("updated")) is int and 1<=job["updated"]<=now and type(job.get("attempts")) is int and 0<=job["attempts"]<=100)
            if valid:
                attempts=job["attempts"]
                if plan["state"]=="blocked":
                    if recorded=="blocked" and job.get("result") is None and job.get("due") is None and job.get("lease") is None and job.get("lease_until") is None:
                        state="blocked";reason=plan["reason"]
                elif op in EXECUTABLE:
                    if recorded=="done":
                        state="done" if job.get("due") is None and job.get("lease") is None and job.get("lease_until") is None and valid_recorded_result(job,b) else "invalid_result";reason="local_snapshot_rechecked" if state=="done" and op=="revalidate_case_projection" else "local_context_rechecked" if state=="done" else "invalid_local_result"
                    elif recorded in ("queued","retry") and type(job.get("due")) is int and 1<=job["due"]<=4102444800 and job.get("result") is None and job.get("lease") is None and job.get("lease_until") is None:
                        state=recorded;due=job["due"];reason="local_snapshot_error" if state=="retry" else plan["reason"]
                    elif recorded=="running" and type(job.get("lease_until")) is int and 1<=job["lease_until"]<=4102444800 and isinstance(job.get("lease"),str) and re.fullmatch(r"[a-f0-9]{32}",job["lease"]) and job.get("result") is None:
                        state="running" if job["lease_until"]>now else "expired_lease";reason="local_read_leased" if state=="running" else "lease_expired"
                    elif recorded=="blocked" and job.get("result") is None and job.get("due") is None and job.get("lease") is None and job.get("lease_until") is None:
                        state="blocked";reason="local_snapshot_error"
        if state in ("invalid_record","invalid_result"):invalid+=1
        counts[state]+=1
        jobs.append(dict(operation=op,state=state,recorded_state=recorded,reason=reason,due=due,attempts=attempts))
    local_expected=sum(x["state"]=="queued" for x in expected.values())
    external=sum(x["state"]=="blocked" for x in expected.values())
    return dict(empty,state="current",local_expected=local_expected,local_completed=counts["done"],blocked_external_or_proof=external,invalid_records=invalid,extra_invalid_records=extra_invalid,
                job_states=dict(sorted(counts.items())),jobs=jobs)
