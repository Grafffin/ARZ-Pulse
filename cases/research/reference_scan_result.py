"""Canonical bounded local citation-scan observation for a future executor.

Current case projection is bound; the retained scan is explicitly historical.
This module does not run a provider, persist anything or assert that citing
messages remain current after the scan. Reads must come from the trusted
read_case_public_references adapter inside a current local snapshot.
"""
from cases.brief.dependencies import digest
from cases.brief.observed_public_references import SOURCE,WINDOW,MAX_SCAN,MAX_ROWS,_targets
from .observed_basis import verify_basis,valid_key,valid_revision
from cases.brief.observed import FORUM,HELP,TG
from cases.brief.dependencies import TOKEN

VERSION="local_case_reference_scan.v1"
UNAVAILABLE={"no_exact_source_targets","source_selection_capped","no_current_public_sources"}
KEYS={"schema","case_key","case_revision","projection_token","state","as_of","window_seconds","scan_budget","eligible_channels",
      "inspected_rows","within_window_rows","matching_messages","exact_source_messages","thread_only_messages","channels_with_pointers",
      "per_peer_cap_reached","source_selection_limited","parse_limited","display_limited","rows","sample_complete",
      "independent_confirmation","revision_of_cited_source_at_post_date_verified","event_merge_allowed","external_calls","publication_ready"}
ROW_KEYS={"url","revision","source_date","relationship","target_urls","target_urls_limited","thread_reference","independent_confirmation","content_or_revision_agreement_verified"}
SKIPS={"withdrawn","revision_unavailable","text_unavailable","invalid_public_url"}
MAX_SAVED_POINTERS=5

def _int(v,lo,hi):return type(v) is int and lo<=v<=hi

def make_reference_scan_result(observation,basis,now):
    b=verify_basis(basis)
    if not _int(now,1,4102444800) or not isinstance(observation,dict) or set(observation) not in (KEYS,KEYS|{"skipped"}):raise ValueError("reference_scan_shape")
    r=observation
    if r["schema"]!="case_public_reference_context.v1" or r["case_key"]!=b["case_key"] or str(r["case_revision"])!=b["revision"] or r["projection_token"]!=b["projection"] or type(r["as_of"]) is not int or r["as_of"]!=now or type(r["window_seconds"]) is not int or r["window_seconds"]!=WINDOW:
        raise ValueError("reference_scan_not_current_case")
    if any(r[k] is not False for k in ("sample_complete","independent_confirmation","revision_of_cited_source_at_post_date_verified","event_merge_allowed","publication_ready")) or type(r["external_calls"]) is not int or r["external_calls"]!=0:raise ValueError("reference_scan_authority")
    if any(type(r[k]) is not bool for k in ("source_selection_limited","parse_limited","display_limited")):raise ValueError("reference_scan_flags")
    budget=r["scan_budget"];eligible=r["eligible_channels"];inspected=r["inspected_rows"];within=r["within_window_rows"];cap=r["per_peer_cap_reached"]
    if not _int(budget,1,MAX_SCAN) or not _int(eligible,0,512) or not _int(inspected,0,budget) or not _int(within,0,inspected) or not _int(cap,0,eligible):raise ValueError("reference_scan_bounds")
    rows=r["rows"];matched,exact,weak,channels=(r[k] for k in ("matching_messages","exact_source_messages","thread_only_messages","channels_with_pointers"))
    if not isinstance(rows,list) or len(rows)>MAX_ROWS:raise ValueError("reference_scan_rows")
    if r["state"] in UNAVAILABLE:
        if rows or inspected or within or cap or any(v is not None for v in (matched,exact,weak,channels)) or "skipped" in r or r["parse_limited"] or r["display_limited"] or r["state"]=="no_current_public_sources" and eligible!=0 or r["state"]=="source_selection_capped" and not r["source_selection_limited"]:raise ValueError("reference_scan_unknown_as_zero")
    elif r["state"]=="available":
        if not eligible or not _int(matched,0,within) or not _int(exact,0,matched) or not _int(weak,0,matched) or exact+weak!=matched or not _int(channels,0,min(eligible,matched)) or bool(channels)!=bool(matched) or len(rows)!=min(matched,MAX_ROWS) or r["display_limited"]!=(matched>MAX_ROWS):
            raise ValueError("reference_scan_counts")
        skips=r.get("skipped")
        if not isinstance(skips,dict) or not set(skips)<=SKIPS or any(not _int(v,1,within) for v in skips.values()) or sum(skips.values())+matched>within:raise ValueError("reference_scan_skips")
    else:raise ValueError("reference_scan_stale_or_failed")
    urls,thread,_,official=_targets(b["card"],b["case_key"]);targets_allowed=official if b["case_key"].startswith("notice:") else urls;seen=set();pointers=[]
    for row in rows:
        if not isinstance(row,dict) or set(row)!=ROW_KEYS or not isinstance(row["url"],str) or not SOURCE.fullmatch(row["url"]) or row["url"] in seen or row["url"] in urls or not _int(row["revision"],1,2**31-1) or not _int(row["source_date"],max(1,now-WINDOW+1),now):raise ValueError("reference_scan_pointer")
        if row["independent_confirmation"] is not False or row["content_or_revision_agreement_verified"] is not False or type(row["target_urls_limited"]) is not bool or type(row["thread_reference"]) is not bool:raise ValueError("reference_scan_pointer_claim")
        targets=row["target_urls"]
        if not isinstance(targets,list) or len(targets)>8 or any(not isinstance(x,str) or x not in targets_allowed for x in targets) or len(set(targets))!=len(targets):raise ValueError("reference_scan_target")
        if row["relationship"]=="exact_current_source_url":
            if not targets:raise ValueError("reference_scan_exact_empty")
        elif row["relationship"]=="thread_only_pointer":
            if not thread or not row["thread_reference"] or targets:raise ValueError("reference_scan_weak_scope")
        else:raise ValueError("reference_scan_relationship")
        seen.add(row["url"])
        if len(pointers)<MAX_SAVED_POINTERS:pointers.append(dict(url=row["url"],revision=row["revision"],source_date=row["source_date"],relationship=row["relationship"],target_urls=sorted(targets),target_urls_limited=row["target_urls_limited"]))
    if r["state"]=="available":
        if sum(x["relationship"]=="exact_current_source_url" for x in rows)>exact or sum(x["relationship"]=="thread_only_pointer" for x in rows)>weak:raise ValueError("reference_scan_display_counts")
    summary=dict(schema=VERSION,case_key=b["case_key"],case_revision=b["revision"],projection_token=b["projection"],plan_digest=b["plan_digest"],fingerprint=b["fingerprint"],
                 observed_at=now,state=r["state"],window_seconds=WINDOW,scan_budget=budget,eligible_channels=eligible,inspected_rows=inspected,within_window_rows=within,
                 matching_messages=matched,exact_source_messages=exact,thread_only_messages=weak,channels_with_pointers=channels,per_peer_cap_reached=cap,
                 source_selection_limited=r["source_selection_limited"],parse_limited=r["parse_limited"],display_limited=r["display_limited"],
                 pointers=pointers,pointers_limited=bool(matched is not None and matched>len(pointers)),
                 historical_observation=True,current_reference_state_verified=False,sample_complete=False,independent_confirmation=False,external_calls=0,publication_ready=False)
    summary["digest"]=digest(summary);return summary

SUMMARY_KEYS={"schema","case_key","case_revision","projection_token","plan_digest","fingerprint","observed_at","state","window_seconds","scan_budget","eligible_channels","inspected_rows","within_window_rows","matching_messages","exact_source_messages","thread_only_messages","channels_with_pointers","per_peer_cap_reached","source_selection_limited","parse_limited","display_limited","pointers","pointers_limited","historical_observation","current_reference_state_verified","sample_complete","independent_confirmation","external_calls","publication_ready","digest"}
SAVED_KEYS={"url","revision","source_date","relationship","target_urls","target_urls_limited"}
def _validate_stored_summary(summary,b,urls,thread,target_allowed):
    try:
        s=summary
        if not isinstance(s,dict) or set(s)!=SUMMARY_KEYS or s["schema"]!=VERSION or s["digest"]!=digest({k:v for k,v in s.items() if k!="digest"}):return False
        if s["historical_observation"] is not True or any(s[k] is not False for k in ("current_reference_state_verified","sample_complete","independent_confirmation","publication_ready")) or type(s["external_calls"]) is not int or s["external_calls"]!=0:return False
        if not all(s[k]==b[k] for k in ("case_key","plan_digest","fingerprint")) or s["projection_token"]!=b["projection"] or s["case_revision"]!=b["revision"] or type(s["window_seconds"]) is not int or s["window_seconds"]!=WINDOW:return False
        now=s["observed_at"];budget=s["scan_budget"];eligible=s["eligible_channels"];inspected=s["inspected_rows"];within=s["within_window_rows"];cap=s["per_peer_cap_reached"]
        if not _int(now,1,4102444800) or not _int(budget,1,MAX_SCAN) or not _int(eligible,0,512) or not _int(inspected,0,budget) or not _int(within,0,inspected) or not _int(cap,0,eligible):return False
        if any(type(s[k]) is not bool for k in ("source_selection_limited","parse_limited","display_limited","pointers_limited")):return False
        matched,exact,weak,channels=(s[k] for k in ("matching_messages","exact_source_messages","thread_only_messages","channels_with_pointers"));pointers=s["pointers"]
        if not isinstance(pointers,list) or len(pointers)>MAX_SAVED_POINTERS:return False
        if s["state"] in UNAVAILABLE:
            if pointers or inspected or within or cap or s["pointers_limited"] or s["parse_limited"] or s["display_limited"] or any(v is not None for v in (matched,exact,weak,channels)) or s["state"]=="no_current_public_sources" and eligible!=0 or s["state"]=="source_selection_capped" and not s["source_selection_limited"]:return False
        elif s["state"]=="available":
            if not eligible or not _int(matched,0,within) or not _int(exact,0,matched) or not _int(weak,0,matched) or exact+weak!=matched or not _int(channels,0,min(eligible,matched)) or bool(channels)!=bool(matched) or len(pointers)!=min(matched,MAX_SAVED_POINTERS) or s["pointers_limited"]!=(matched>len(pointers)) or s["display_limited"]!=(matched>MAX_ROWS):return False
        else:return False
        seen=set();exact_saved=weak_saved=0
        for p in pointers:
            if not isinstance(p,dict) or set(p)!=SAVED_KEYS or not isinstance(p["url"],str) or not SOURCE.fullmatch(p["url"]) or p["url"] in seen or p["url"] in urls or not _int(p["revision"],1,2**31-1) or not _int(p["source_date"],max(1,now-WINDOW+1),now):return False
            targets=p["target_urls"]
            if not isinstance(targets,list) or len(targets)>8 or any(not isinstance(x,str) or not target_allowed(x) or x==p["url"] for x in targets) or len(set(targets))!=len(targets) or targets!=sorted(targets) or type(p["target_urls_limited"]) is not bool:return False
            if p["relationship"]=="exact_current_source_url" and targets:exact_saved+=1
            elif p["relationship"]=="thread_only_pointer" and thread and not targets:weak_saved+=1
            else:return False
            seen.add(p["url"])
        if matched is not None and (exact_saved>exact or weak_saved>weak):return False
        return True
    except (ValueError,TypeError,KeyError,AttributeError):return False

def same_case_projection(summary,basis):
    """Validate bounded stored observation and case version, NOT current links."""
    try:
        b=verify_basis(basis)
        urls,thread,_,official=_targets(b["card"],b["case_key"])
        targets_allowed=official if b["case_key"].startswith("notice:") else urls
        return _validate_stored_summary(summary,b,urls,thread,targets_allowed.__contains__)
    except (ValueError,TypeError,KeyError,AttributeError):return False

def historical_summary_matches_record(summary,record):
    """Archive-only check of exact recorded scope and structure, never live proof.

    Without the old verified basis we cannot re-establish full target membership.
    Only the historical identity, digest and canonical native scope are checked.
    """
    try:
        key=record["case_key"];rev=record["revision"]
        if not valid_key(key) or not valid_revision(key,rev) or any(not isinstance(record[k],str) or not TOKEN.fullmatch(record[k]) for k in ("projection","plan_digest","fingerprint")):return False
        if record["fingerprint"]!=digest([key,rev,record["projection"],record["plan_digest"]]):return False
        scope=key.split(":",1)[1]
        thread=scope if key.startswith("forum:") else None
        def target_allowed(url):
            if thread:
                f=FORUM.fullmatch(url);return bool(f and f[1]==thread)
            if key.startswith("official:"):
                h=HELP.fullmatch(url);return bool(h and h[1]==scope)
            if key.startswith("notice:"):
                return bool(TG.fullmatch(url) and url.rsplit("/",1)[1]==key.rsplit(":",1)[1])
            return bool(HELP.fullmatch(url) or TG.fullmatch(url))
        return _validate_stored_summary(summary,record,set(),thread,target_allowed)
    except (ValueError,TypeError,KeyError,AttributeError):return False
