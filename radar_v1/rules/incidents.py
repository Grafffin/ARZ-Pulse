"""H01–H06 synthetic incident coverage, collector failure distinct from outage."""
from collections import defaultdict
from cases.brief.dependencies import digest
FIELDS={"scope","origin","kind","at","source_ref","mode","digest"}
KINDS={"report_down","probe_down","probe_ok","official_down","official_maintenance","official_end","report_progress_loss","official_rollback","official_compensation","compensation_received"}
def incidents(rows,*,now,collector_healthy,configured_scopes):
    if not isinstance(rows,list) or len(rows)>500 or type(now) is not int or type(collector_healthy) is not bool or not isinstance(configured_scopes,list) or len(configured_scopes)>100:raise ValueError("bounded_incidents_fixture")
    scopes=set(configured_scopes);group=defaultdict(list)
    for r in rows:
        if not isinstance(r,dict) or set(r)!=FIELDS or r["mode"]!="synthetic" or r["digest"]!=digest({k:v for k,v in r.items() if k!="digest"}):raise ValueError("unbound_incident")
        if r["scope"] not in scopes or r["kind"] not in KINDS or type(r["at"]) is not int or not 0<r["at"]<=now:continue
        if not isinstance(r["origin"],str) or not r["origin"] or not isinstance(r["source_ref"],str) or not r["source_ref"]:continue
        if r not in group[r["scope"]]:group[r["scope"]].append(r)
    cards=[]
    for scope,items in sorted(group.items()):
        kinds=defaultdict(list)
        for r in sorted(items,key=lambda r:(r["at"],r["source_ref"])):kinds[r["kind"]].append(r)
        # Shared copy origin does not multiply independent observations.
        down=kinds["probe_down"];official=kinds["official_down"];maint=kinds["official_maintenance"]
        last_down=max((r["at"] for r in down+official),default=None)
        ok=sorted({r["at"] for r in kinds["probe_ok"] if last_down is not None and r["at"]>last_down})
        last_end=max((r["at"] for r in kinds["official_end"]),default=None)
        confirmed=bool(official or collector_healthy and len({r["origin"] for r in down})>=2)
        recovered=bool(collector_healthy and confirmed and len(ok)>=2 and (not official or last_end is not None and last_end>=last_down))
        if maint and not confirmed:state="planned_maintenance" if last_end is None or last_end<maint[-1]["at"] else "maintenance_ended"
        elif not collector_healthy and not official:state="collector_warning"
        elif recovered:state="recovered"
        elif confirmed:state="outage_observed"
        elif kinds["report_down"] or down:state="watch"
        else:state="context_only"
        cards.append(dict(scope=scope,state=state,confirmed=confirmed,recovered=recovered,
                          report_origins=len({r["origin"] for r in kinds["report_down"]}),healthy_probe_origins=len({r["origin"] for r in kinds["probe_ok"]}),
                          rollback_reported=bool(kinds["report_progress_loss"]),rollback_official=bool(kinds["official_rollback"]),
                          compensation_announced=bool(kinds["official_compensation"]),compensation_received_reported=bool(kinds["compensation_received"]),
                          source_refs=[r["source_ref"] for r in items],duration_bounds=None,publication_ready=False))
    return dict(collector_warning=not collector_healthy,configured=len(scopes),observed=len(group),
                affected=sum(x["state"]=="outage_observed" for x in cards),cards=cards,project_wide_verified=False,publication_ready=False)
