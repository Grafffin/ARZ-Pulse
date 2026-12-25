"""P28 local automatic discovery -> exact case -> plan -> bounded work.

Inputs are only already-observed current local snapshots. A reference is a
reason to investigate, never independent testimony, identity or an event merge.
No provider, new read, model, publication or production scheduler.
"""
from collections import Counter
import re,sqlite3
from cases.brief.observed import _require_snapshot
from cases.research.observed_basis import read_current_basis
from cases.research.observed_queue import work_one,refresh_cases,validate_trigger,QueueLimit,REFERENCE_SCAN_OUTCOMES
from quality.observed_ranking import read_observed_ranking,score_observed,rank_observed
from editorial_ui.radar_intake import read_radar_intake,unique_public_peers
from editorial_ui.radar_citations import CitationLookup

MAX_ADMISSIONS=8
def discover_candidates(app,c,now,excluded,limit=6):
    _require_snapshot(c,now)
    if not isinstance(excluded,set) or len(excluded)>200 or type(limit) is not int or not 1<=limit<=MAX_ADMISSIONS:raise ValueError("pilot_bounds")
    intake=read_radar_intake(app,c,now)
    snapshot=read_observed_ranking(app,c,now,include_pool=True,intake=intake)
    by={}
    for row in snapshot["internal_qualified_pool"]:
        if row["priority"]!="ordinary_review" or row["N_features"]["utility"]["points"]:
            by[row["event_id"]]=row
    triggers={};looked=set();bases={}
    # Reserve a small number of exact-reference leads, not fuzzy phrases.
    representatives=[]
    for group in intake.get("case_reference_activity",{}).get("rows",[]):
        for p in group["representatives"]:
            representatives.append(dict(url=p["source_url"],revision=p["source_revision"],citations=[dict(relationship=p["relationship"],target_url=p["target_url"],case_key=group["case_key"],case_revision=group["case_revision"])]))
    for source in ([] if intake.get("source_selection_cap") else representatives):
        for ref in source.get("citations",[]):
            if ref.get("relationship") not in ("same_known_post","exact_official_card_reference"):continue
            key,rev=ref.get("case_key"),ref.get("case_revision")
            if not isinstance(key,str) or type(rev) is not int or key in triggers:continue
            if key not in looked and len(looked)>=12:continue
            looked.add(key)
            if key not in bases:
                try:bases[key]=read_current_basis(app,c,key,now)
                except (sqlite3.Error,ValueError,TypeError,KeyError,AttributeError,OverflowError):bases[key]=None
            basis=bases[key]
            if not basis or basis["revision"]!=str(rev):continue
            trigger=dict(kind="exact_reference",source_url=source["url"],source_revision=source["revision"],target_url=ref["target_url"],target_revision=str(rev))
            try:validate_trigger(basis,trigger)
            except ValueError:continue
            row=score_observed(basis["card"],now)
            if row:
                by.setdefault(key,row);triggers[key]=trigger
    candidates=[r for r in by.values() if (r["event_id"],r["projection_token"]) not in excluded]
    # Prepare at most two new direct notices from the bounded native-ID
    # sample, independently re-reading exact revisions. Existing cases are
    # revalidated by the normal rotating refresh, not rescanned 200 times.
    notices=[]
    existing_keys={x[0] for x in excluded if isinstance(x,tuple) and len(x)==2}
    if hasattr(app,"_model_official_peer"):
        from editorial_ui.official_notice_corrections import NoticeCorrectionIndex
        from editorial_ui.official_notice import read_official_notices
        try:
            notice_index=NoticeCorrectionIndex(app,c,now)
            correction_leads=notice_index.fresh_comparisons()
            followup_leads=notice_index.fresh_followups()
            reward_leads=notice_index.fresh_reward_reports()
        except (sqlite3.Error,ValueError,TypeError,KeyError,AttributeError,OverflowError):
            notice_index=None;correction_leads=[];followup_leads=[];reward_leads=[]
        # A fresh explicit comparable correction has its own 24h exact
        # trigger, independent of the radar's 15min citation horizon. It can
        # resync an already active case immediately, without waiting behind
        # the rotating refresh. A representative is not an authoritative
        # latest outcome; all comparable sources remain in the card.
        # A chain pointer is not a comparable changed value. Retain the
        # separate trigger, current bridge token and both source revisions.
        combined=[(r,"official_notice_correction") for r in correction_leads]+[(r,"official_notice_linked_followup") for r in followup_leads]+[(r,"official_notice_reward_report") for r in reward_leads]
        combined.sort(key=lambda x:(-x[0]["current_source_date"],x[0]["current_url"]))
        for r,kind in combined:
            if len(notices)>=2:break
            key=r["case_key"]
            if any(n["case_key"]==key for n in notices):continue
            try:basis=read_current_basis(app,c,key,now,notice_index=notice_index)
            except (sqlite3.Error,ValueError,TypeError,KeyError,AttributeError,OverflowError):continue
            if (not basis or basis["revision"]!=str(r["old_revision"]) or
                (key,basis["projection"]) in excluded):continue
            trigger=dict(kind=kind,source_url=r["current_url"],source_revision=r["current_revision"],
                         target_url=r["old_url"],target_revision=str(r["old_revision"]))
            try:validate_trigger(basis,trigger)
            except ValueError:continue
            notices.append(dict(case_key=key,revision=basis["revision"],projection=basis["projection"],trigger=trigger))
        # Exact fresh cross-source pointers can surface an older still
        # retained notice (up to three days), without title/keyword joining.
        for row in ([] if notice_index is None or intake.get("source_selection_cap") else intake.get("notice_reference_activity",{}).get("representatives",[])):
            if len(notices)>=2:break
            key=row["case_key"]
            if any(n["case_key"]==key for n in notices):continue
            try:basis=read_current_basis(app,c,key,now,notice_index=notice_index)
            except (sqlite3.Error,ValueError,TypeError,KeyError,AttributeError,OverflowError):continue
            if not basis or basis["revision"]!=str(row["case_revision"]) or (key,basis["projection"]) in excluded:continue
            trigger=dict(kind="exact_reference",source_url=row["source_url"],source_revision=row["source_revision"],
                         target_url=row["target_url"],target_revision=str(row["case_revision"]))
            try:validate_trigger(basis,trigger)
            except ValueError:continue
            notices.append(dict(case_key=key,revision=basis["revision"],projection=basis["projection"],trigger=trigger))
        try:notice_scan=read_official_notices(app,c,now,include_internal_candidates=True) if notice_index is not None and len(notices)<2 else {}
        except (sqlite3.Error,ValueError,TypeError,AttributeError):notice_scan={}
        for row in notice_scan.get("internal_candidate_pointers",[]):
            if len(notices)>=2:break
            key=row["case_key"]
            if key in existing_keys or any(n["case_key"]==key for n in notices):continue
            try:basis=read_current_basis(app,c,key,now,notice_index=notice_index)
            except (sqlite3.Error,ValueError,TypeError,KeyError,AttributeError,OverflowError):continue
            if not basis or basis["revision"]!=str(row["revision"]):continue
            trigger=dict(kind="official_notice",source_url=row["url"],source_revision=row["revision"])
            try:validate_trigger(basis,trigger)
            except ValueError:continue
            notices.append(dict(case_key=key,revision=basis["revision"],projection=basis["projection"],trigger=trigger))
    # Urgent work leads. Reserve one of >=3 slots for a direct notice when
    # present; retain at least two slots for previously ranked/cited cases.
    reserve=int(bool(notices) and limit>=3)
    ranked_limit=limit-reserve
    urgent=[r for r in candidates if r["priority"] in ("correction_review","deadline_review","followup_review")]
    order=rank_observed(urgent,ranked_limit)
    used={r["event_id"] for r in order}
    if len(order)<ranked_limit:
        radar=rank_observed([r for r in candidates if r["event_id"] in triggers and r["event_id"] not in used],min(2,ranked_limit-len(order)))
        order+=radar;used.update(r["event_id"] for r in radar)
    leads=[dict(case_key=r["event_id"],revision=r["revision"],projection=r["projection_token"],
                trigger=triggers.get(r["event_id"],{"kind":"ranked_case"})) for r in order]
    leads+=notices[:max(0,limit-len(leads))]
    if len(leads)<limit:
        remaining=rank_observed([r for r in candidates if r["event_id"] not in used],limit-len(leads))
        leads += [dict(case_key=r["event_id"],revision=r["revision"],projection=r["projection_token"],
                      trigger=triggers.get(r["event_id"],{"kind":"ranked_case"})) for r in remaining]
    return leads

def read_admission_basis(app,c,lead,now):
    """Repeat the current case AND exact citing-message revision check before admission."""
    _require_snapshot(c,now)
    basis=read_current_basis(app,c,lead["case_key"],now)
    if not basis or (basis["revision"],basis["projection"])!=(lead["revision"],lead["projection"]):return None
    trigger=validate_trigger(basis,lead["trigger"])
    if trigger["kind"]=="official_notice":
        return basis if now-86400 < basis["card"]["notice_source"]["source_date"] <= now else None
    if trigger["kind"]=="official_notice_correction":
        return basis if any(r["current_url"]==trigger["source_url"] and r["current_revision"]==trigger["source_revision"]
                            and now-86400<r["current_source_date"]<=now
                            for r in basis["card"]["notice_correction_review"]["rows"]) else None
    if trigger["kind"]=="official_notice_reward_report":
        return basis if any(r["url"]==trigger["source_url"] and r["revision"]==trigger["source_revision"] and now-86400<r["source_date"]<=now for r in basis["card"]["notice_reward_review"]["rows"]) else None
    if trigger["kind"]=="official_notice_linked_followup":
        return basis if any(r["current_url"]==trigger["source_url"] and r["current_revision"]==trigger["source_revision"]
                            and now-86400<r["current_source_date"]<=now and r.get("via")
                            for r in basis["card"]["notice_correction_review"]["unresolved"]) else None
    if trigger["kind"]!="exact_reference":return basis
    m=re.fullmatch(r"https://t\.me/([A-Za-z][A-Za-z0-9_]{3,31})/([1-9][0-9]{0,9})",trigger["source_url"])
    if not m:return None
    peers=[peer for peer,handle in unique_public_peers(app,c).items() if handle==m[1]]
    if len(peers)!=1:return None
    peer=peers[0]
    row=c.execute("""SELECT m.ts,substr(coalesce(m.text,''),1,16001),l.revision,l.deleted,l.edit_ts
       FROM messages m JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
       WHERE m.chat=? AND m.id=?""",(peer,int(m[2]))).fetchone()
    if not row:return None
    ts,body,rev,deleted,edit=row
    if type(ts) is not int or not now-900<ts<=now or rev!=trigger["source_revision"] or type(deleted) is not int or deleted!=0 or type(edit) is not int or not 0<=edit<=now or type(rev) is not int or edit and edit<ts or rev>1 and edit==0 or not isinstance(body,str) or not 1<=len(body)<=16000:return None
    relationships=("exact_official_notice_reference",) if basis["card"].get("kind")=="official_notice" else ("same_known_post","exact_official_card_reference")
    if not any(r.get("relationship") in relationships and r.get("target_url")==trigger["target_url"] and r.get("case_key")==lead["case_key"] and str(r.get("case_revision"))==lead["revision"] for r in CitationLookup(app,c,now).extract(body)):
        return None
    return basis

def pilot_cycle(queue,discover,read_current,clock,admission_limit=6,worker_limit=2,refresh_limit=5,*,read_admission=None,reference_worker=None):
    if type(admission_limit) is not int or not 1<=admission_limit<=MAX_ADMISSIONS or type(worker_limit) is not int or not 1<=worker_limit<=5 or type(refresh_limit) is not int or not 1<=refresh_limit<=20:raise ValueError("pilot_limits")
    cap=queue.capacity()
    if cap["cycles"]["full"]:raise QueueLimit("fixture_cycle_limit")
    if cap["log"]["full"]:raise QueueLimit("fixture_log_limit")
    refresh=refresh_cases(queue,read_current,clock,refresh_limit)
    leads=discover(queue.exclusions(),clock(),admission_limit)
    if not isinstance(leads,list) or len(leads)>admission_limit:raise ValueError("pilot_leads")
    outcomes=Counter();seen=set();admitted=0
    for lead in leads:
        if set(lead)!={"case_key","revision","projection","trigger"} or lead["case_key"] in seen:raise ValueError("pilot_lead")
        key=lead["case_key"];seen.add(key);now=clock()
        try:
            if read_admission is not None:current=read_admission(lead,now)
            elif lead["trigger"]["kind"] in ("exact_reference","official_notice_correction","official_notice_linked_followup","official_notice_reward_report"):current=None
            else:current=read_current(key,now)
            if not current or (current["revision"],current["projection"])!=(lead["revision"],lead["projection"]):
                outcomes["source_changed_before_admission"]+=1;continue
            queue_current=queue.current(key);generation=queue_current["generation"] if queue_current else 0
            result=queue.sync(current,now,generation,lead["trigger"])
            outcomes[result["state"]]+=1;admitted+=result["state"]=="queued"
        except QueueLimit:outcomes["capacity_blocked"]+=1
        except (sqlite3.Error,ValueError,TypeError,KeyError,AttributeError,OverflowError):
            outcomes["local_admission_rejected"]+=1
    work=Counter()
    for _ in range(worker_limit):
        r=work_one(queue,read_current,clock);work[r["state"]]+=1
        if r["state"] in ("idle","capacity_blocked"):break
    summary=dict(schema="local_investigation_cycle.v1",discovered=len(leads),examined=len(seen),admitted=admitted,
                 admission_states=dict(sorted(outcomes.items())),worker_states=dict(sorted(work.items())),
                 refresh_states=refresh["counts"],external_calls=0,publication_ready=False)
    if reference_worker is not None:
        try:
            r=reference_worker()
            state=r.get("state") if isinstance(r,dict) and set(r)=={"state","external_calls","publication_ready"} and type(r["external_calls"]) is int and r["external_calls"]==0 and r["publication_ready"] is False else None
            summary["reference_scan_state"]=state if state in REFERENCE_SCAN_OUTCOMES else "local_unavailable"
        except (sqlite3.Error,OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):summary["reference_scan_state"]="local_unavailable"
    queue.record_cycle(summary,clock());return summary
