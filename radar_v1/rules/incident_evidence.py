"""P38 typed incident episodes H01–H06, synthetic only.
Collector failure is independent from game availability. No live probes.
"""
from collections import defaultdict
import re
from cases.brief.dependencies import digest
FIELDS={"mode","scope","incident_id","kind","at","origin_group","source_ref","authority_ref","payload","digest"}
FIELDSETS={
 "report_down":set(),"probe_down":set(),"probe_ok":set(),"official_down":set(),
 "official_end":{"incident_ref"},"report_progress_loss":{"restart_ref"},"official_rollback":{"restart_ref","period_start","period_end"},
 "official_maintenance":{"start","end","timezone_offset_min"},
 "official_compensation":{"incident_ref","period_start","period_end","eligibility","delivery"},
 "compensation_received":{"compensation_ref"},
}
MAX_TIME=4102444800
def _int(v,lo=1,hi=MAX_TIME):return type(v) is int and lo<=v<=hi
def _fixture(x):return isinstance(x,str) and re.fullmatch(r"fixture:[A-Za-z0-9._:-]{1,110}",x) is not None
def _scope(x):return isinstance(x,str) and re.fullmatch(r"(pc|mobile):[A-Za-z0-9._:-]{1,60}",x) is not None
def _text(x):return isinstance(x,str) and 0<len(x.strip())<=200 and x==x.strip()
def _valid(r,now):
 if not isinstance(r,dict) or set(r)!=FIELDS or r["mode"]!="synthetic" or r["digest"]!=digest({k:v for k,v in r.items() if k!="digest"}):raise ValueError("unbound_incident")
 if not (_scope(r["scope"]) and _fixture(r["incident_id"]) and _fixture(r["origin_group"]) and _fixture(r["source_ref"]) and (r["authority_ref"] is None or _fixture(r["authority_ref"])) and _int(r["at"],1,now) and r["kind"] in FIELDSETS):return False
 p=r["payload"];k=r["kind"]
 if not isinstance(p,dict) or set(p)!=FIELDSETS[k]:return False
 if k.startswith("official_") and r["authority_ref"] is None:return False
 if k=="official_maintenance":return _int(p["start"]) and _int(p["end"]) and p["start"]<p["end"] and _int(p["timezone_offset_min"],-720,840)
 if k=="official_rollback":return _fixture(p["restart_ref"]) and _int(p["period_start"]) and _int(p["period_end"]) and p["period_start"]<=p["period_end"]<=r["at"]
 if k=="report_progress_loss":return p["restart_ref"] is None or _fixture(p["restart_ref"])
 if k=="official_compensation":return _fixture(p["incident_ref"]) and _int(p["period_start"]) and _int(p["period_end"]) and p["period_start"]<=p["period_end"]<=r["at"] and _text(p["eligibility"]) and _text(p["delivery"])
 if k=="official_end":return _fixture(p["incident_ref"])
 if k=="compensation_received":return _fixture(p["compensation_ref"])
 return True

def incident_policy(rows,*,now,collector_healthy,configured_scopes,probe_window=600):
 if not isinstance(rows,list) or len(rows)>500 or not _int(now) or type(collector_healthy) is not bool or not isinstance(configured_scopes,list) or len(configured_scopes)>100 or not all(_scope(x) for x in configured_scopes) or not _int(probe_window,60,3600):raise ValueError("bounded_incident_fixture")
 scopes=set(configured_scopes);groups=defaultdict(list);invalid=0
 for r in rows:
  if not _valid(r,now) or r["scope"] not in scopes:invalid+=1;continue
  if r not in groups[(r["incident_id"],r["scope"])]:groups[(r["incident_id"],r["scope"])].append(r)
 cards=[]
 for (incident,scope),items in sorted(groups.items()):
  refs=defaultdict(list)
  for r in items:refs[r["source_ref"]].append(r)
  conflict=any(len(v)>1 for v in refs.values())
  items=sorted(items,key=lambda r:(r["at"],r["source_ref"]))
  by=defaultdict(list)
  for r in items:by[r["kind"]].append(r)
  official=by["official_down"];probes=by["probe_down"];latest_down=max([r["at"] for r in official+probes],default=None)
  # Need a tight temporal cluster, not two old probes days apart.
  recent_down=[r for r in probes if latest_down is not None and latest_down-probe_window<=r["at"]<=latest_down]
  probe_confirmed=collector_healthy and len({r["origin_group"] for r in recent_down})>=2
  confirmed=bool(official or probe_confirmed) and not conflict
  first_down=min((r["at"] for r in official+recent_down),default=None) if confirmed else None
  matching_ends=[r for r in by["official_end"] if r["payload"]["incident_ref"]==incident and latest_down is not None and r["at"]>=latest_down]
  healthy=sorted({r["at"] for r in by["probe_ok"] if latest_down is not None and r["at"]>latest_down})
  # Latest loss resets recovery; two normal samples must occur within window.
  recovery=collector_healthy and confirmed and len(healthy)>=2 and healthy[-1]-healthy[-2]<=probe_window and (not official or bool(matching_ends))
  fresh=latest_down is not None and now-latest_down<=probe_window or bool(official and not matching_ends)
  maintenance=by["official_maintenance"][-1] if by["official_maintenance"] else None
  maint_state=None
  if maintenance:
   mp=maintenance["payload"];end=any(x["payload"]["incident_ref"]==incident and x["at"]>=mp["start"] for x in by["official_end"])
   maint_state="maintenance_ended" if end else "planned_maintenance" if now<mp["start"] else "maintenance_window" if now<mp["end"] else "maintenance_end_unconfirmed"
  if conflict:state="conflict"
  elif recovery:state="recovered"
  elif confirmed and fresh:state="outage_observed"
  elif not collector_healthy and not official:state="collector_warning"
  elif confirmed:state="outage_last_observed"
  elif maint_state:state=maint_state
  elif by["report_down"] or probes:state="watch"
  else:state="context_only"
  duration=None
  if recovery and first_down is not None:
   first_ok=healthy[0];prior_ok=max([r["at"] for r in by["probe_ok"] if r["at"]<first_down],default=None)
   duration=dict(min_seconds=max(0,latest_down-first_down),max_seconds=first_ok-prior_ok if prior_ok is not None else None,exact=False)
  rollback_refs={r["payload"]["restart_ref"] for r in by["report_progress_loss"] if r["payload"]["restart_ref"] is not None}
  rollback=[r for r in by["official_rollback"] if r["payload"]["restart_ref"] in rollback_refs and any(r["payload"]["period_start"]<=x["at"]<=r["at"] for x in by["report_progress_loss"] if x["payload"]["restart_ref"]==r["payload"]["restart_ref"])]
  comps=[r for r in by["official_compensation"] if r["payload"]["incident_ref"]==incident]
  comp=comps[-1] if comps else None
  receipt=bool(comp and any(r["payload"]["compensation_ref"]==comp["source_ref"] and r["at"]>=comp["at"] for r in by["compensation_received"]))
  rules=[]
  if not conflict:
   if by["report_down"] or probes or official:rules.append("H01")
   if recovery:rules.append("H03")
   if by["report_progress_loss"]:rules.append("H04")
   if maint_state:rules.append("H05")
   if comp:rules.append("H06")
  cards.append(dict(incident_id=incident,scope=scope,state=state,confirmed=confirmed,recovered=recovery and not conflict,
      outage_interval=[first_down,healthy[0] if recovery else now if state=="outage_observed" else latest_down] if confirmed else None,
      duration_bounds=duration if not conflict else None,report_origins=len({r["origin_group"] for r in by["report_down"]}),
      probe_origins=sorted({r["origin_group"] for r in recent_down}) if confirmed else [],
      official_confirmation=bool(official) and not conflict,rollback_reported=bool(by["report_progress_loss"]),rollback_official=bool(rollback) and not conflict,
      maintenance=dict(maintenance["payload"],state=maint_state,source_ref=maintenance["source_ref"]) if maintenance and not conflict else None,
      compensation=dict(comp["payload"],source_ref=comp["source_ref"],received_reported=receipt,global_receipt_verified=False) if comp and not conflict else None,
      rules=rules,source_refs=[r["source_ref"] for r in items],fixture_only=True,publication_ready=False))
 # H02 only overlapping active outage windows, distinct scopes; a shared
 # probe origin cannot establish independent infrastructure measurements.
 episodes=[]
 for incident in sorted({c["incident_id"] for c in cards}):
  active=[c for c in cards if c["incident_id"]==incident and c["state"]=="outage_observed"]
  pairs=[]
  for i,a in enumerate(active):
   for b in active[i+1:]:
    x,y=a["outage_interval"],b["outage_interval"]
    overlap=max(x[0],y[0])<=min(x[1],y[1])
    independent=a["official_confirmation"] and b["official_confirmation"] or len(set(a["probe_origins"])|set(b["probe_origins"]))>=4 and not(set(a["probe_origins"])&set(b["probe_origins"]))
    if overlap and independent:pairs.append((a["scope"],b["scope"]))
  if pairs:
   affected=sorted({q for pair in pairs for q in pair})
   episodes.append(dict(rule="H02",incident_id=incident,affected_scopes=affected,affected_count=len(affected),checked_count=len({c["scope"] for c in cards if c["incident_id"]==incident}),configured_count=len(scopes),project_wide_verified=False))
 return dict(cards=cards,multi_scope=episodes,collector_warning=not collector_healthy,invalid_rows=invalid,fixture_only=True,publication_ready=False)
