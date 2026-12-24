"""One offline qualification entry point across all 126 rule families.
No data collection, storage changes, model, publication or raw records in output.
The envelope is deliberately synthetic; not a new live admission path.
"""
from collections import defaultdict
from cases.brief.dependencies import digest
from cases.context.index import LocalContextIndex
from radar_v1.rules.fixture_contract import exact,fixture,integer
from radar_v1.rules.fixture_dispatch import evaluate_batch,ROUTES
from radar_v1.rules.complaint_evidence import complaint_policy
from radar_v1.rules.context_evidence import context_policy
from radar_v1.rules.rule_documents import document_policy
from radar_v1.rules.auction_evidence import auction_policy
from radar_v1.rules.market import market_trend,compare_reissue
from radar_v1.rules.official_evidence import official_policy
from radar_v1.rules.incident_evidence import incident_policy
from radar_v1.rules.video import video_pointer
from radar_v1.rules.discussion import episode_review,correction_review,discussion_summary

def codes(prefix,n):return frozenset(f"{prefix}{i:02}" for i in range(1,n+1))
FAMILY_CODES={
 "typed":frozenset(ROUTES),"complaint":codes("A",16),"context":codes("B",12),"documents":codes("E",8),
 "auction":codes("C",5),"market_trend":frozenset({"D01"}),"market_reissue":frozenset({"D04"}),
 "official":frozenset({"F01","F03","F05"}),"incident":codes("H",6),
 "video_pointer":frozenset({"J01"}),"video_episode":frozenset({"J02"}),"correction":frozenset({"J03"}),"discussion":frozenset({"J04"})
}
def synthetic_rows(rows,max_n=500):
 return isinstance(rows,list) and len(rows)<=max_n and all(isinstance(x,dict) and x.get("mode")=="synthetic" for x in rows)
def source_fixture(record):
 return isinstance(record,dict) and isinstance(record.get("signal"),dict) and isinstance(record["signal"].get("source_id"),str) and (fixture(record["signal"]["source_id"]) or record["signal"]["source_id"].endswith(".synthetic"))
def _extract_card_rules(rows):
 return {k for x in rows for k in x.get("rules",[]) if isinstance(k,str)}
def _extract_event_rules(rows):
 return {x["rule"] for x in rows if isinstance(x.get("rule"),str)}
def _evaluate(f,p,now,refs):
 matched=set();conflict=False;details=None
 if f=="typed" and exact(p,("rows",)):
  details=evaluate_batch(p["rows"],now=now,current_refs=refs,mode="synthetic")
  matched=_extract_event_rules([x["decision"] for x in details["results"]])
  conflict=any(x["decision"]["state"]=="conflict" for x in details["results"])
 elif f=="complaint" and exact(p,("rows","rule_events","rule_versions","current_tokens","baseline")) and synthetic_rows(p["rows"]) and isinstance(p["rule_events"],list) and len(p["rule_events"])<=200:
  # Tuple keys are reconstructed from explicit scoped keys, no fuzzy joins.
  events={}
  for x in p["rule_events"]:
   if not exact(x,("scope","case_ref","measure_ref","event")) or not all(isinstance(x[q],str) for q in ("scope","case_ref","measure_ref")):raise ValueError("rule_event_shape")
   key=(x["scope"],x["case_ref"],x["measure_ref"])
   if key in events:raise ValueError("duplicate_rule_event")
   events[key]=x["event"]
  details=complaint_policy(p["rows"],now=now,rule_events=events,rule_versions=p["rule_versions"],current_tokens=p["current_tokens"],baseline=p["baseline"])
  matched=_extract_event_rules([e for x in details["cards"] for e in x["events"]]+details["incident_summaries"]+details["surges"])
  conflict=any(x.get("state") in ("conflict","conflict_review") for x in details["cards"])
 elif f=="context" and exact(p,("snapshots","anchor","event_at","rosters","list_metadata","extra","overlap_rule")) and synthetic_rows(p["snapshots"],64) and isinstance(p["anchor"],dict) and p["anchor"].get("mode")=="synthetic":
  details=context_policy(LocalContextIndex(p["snapshots"]),p["anchor"],event_at=p["event_at"],as_of=now,rosters=p["rosters"],list_metadata=p["list_metadata"],extra=p["extra"],overlap_rule=p["overlap_rule"])
  matched=_extract_event_rules(details["events"])
 elif f=="documents" and exact(p,("rows","example","decision_samples")) and synthetic_rows(p["rows"]) and synthetic_rows(p["decision_samples"]):
  details=document_policy(p["rows"],now=now,example=p["example"],decision_samples=p["decision_samples"])
  matched=_extract_event_rules([e for x in details["cards"] for e in x["events"]]+details["trends"])
 elif f=="auction" and exact(p,("rows",)) and synthetic_rows(p["rows"]):
  details=auction_policy(p["rows"],now=now);matched=_extract_card_rules(details["cards"]);conflict=any(x["state"]=="conflict" for x in details["cards"])
 elif f=="market_trend" and exact(p,("rows","key")) and synthetic_rows(p["rows"]):
  details=market_trend(p["rows"],now=now,key=p["key"]);matched={"D01"} if details["state"]=="trend_candidate" else set();conflict=details["state"]=="conflict"
 elif f=="market_reissue" and exact(p,("rows","control_rows","key","control_key","announcement")) and synthetic_rows(p["rows"]) and synthetic_rows(p["control_rows"]):
  details=compare_reissue(p["rows"],p["control_rows"],now=now,key=p["key"],control_key=p["control_key"],announcement=p["announcement"]);matched={"D04"} if details["comparison_available"] else set()
 elif f=="official" and exact(p,("rows","player_level")) and synthetic_rows(p["rows"]):
  details=official_policy(p["rows"],now=now,player_level=p["player_level"]);matched=_extract_card_rules(details["cards"]);conflict=any(x["state"]=="conflict" for x in details["cards"])
 elif f=="incident" and exact(p,("rows","collector_healthy","configured_scopes")) and synthetic_rows(p["rows"]):
  details=incident_policy(p["rows"],now=now,collector_healthy=p["collector_healthy"],configured_scopes=p["configured_scopes"]);matched=_extract_card_rules(details["cards"])|_extract_event_rules(details["multi_scope"]);conflict=any(x["state"]=="conflict" for x in details["cards"])
 elif f in ("video_pointer","video_episode","correction") and isinstance(p,dict) and source_fixture(p.get("source")) and source_fixture(p.get("target")):
  common=(p["source"],p["target"],p["observation"])
  if f=="video_pointer" and exact(p,("source","target","observation")):
   details=video_pointer(*common,now=now);matched={"J01"} if details["state"]=="pointer_only" else set()
  elif f=="video_episode" and exact(p,("source","target","observation","episode","context")):
   details=episode_review(*common,now=now,episode=p["episode"],context=p["context"]);matched={"J02"} if details.get("rule")=="J02" else set()
  elif f=="correction" and exact(p,("source","target","observation","proof","old_claim","new_claim")):
   details=correction_review(*common,now=now,proof=p["proof"],old_claim=p["old_claim"],new_claim=p["new_claim"]);matched={"J03"} if details.get("rule")=="J03" else set()
 elif f=="discussion" and exact(p,("signals","engagement","event_members","basis_ref")):
  details=discussion_summary(p["signals"],p["engagement"],now=now,event_members=p["event_members"],basis_ref=p["basis_ref"]);matched={"J04"} if details.get("rule")=="J04" else set()
 if details is None:raise ValueError("invalid_family_payload")
 if not matched<=FAMILY_CODES[f]:raise ValueError("unexpected_rule")
 # Output only IDs & counters; content and names stay in case-local fixture.
 return dict(matched_rules=sorted(matched),state="conflict" if conflict else "research" if matched else "watch",fixture_only=True,publication_ready=False)

def evaluate_suite(packets,*,now,current_refs,mode):
 if mode!="synthetic" or not isinstance(packets,list) or len(packets)>200 or not integer(now) or not isinstance(current_refs,set) or len(current_refs)>2000 or not all(fixture(x) for x in current_refs):raise ValueError("synthetic_fixture_suite")
 groups=defaultdict(list);invalid=0
 for p in packets:
  if not isinstance(p,dict) or not isinstance(p.get("family"),str) or p.get("family") not in FAMILY_CODES or p.get("mode")!="synthetic" or not fixture(p.get("key")) or not integer(p.get("revision"),1,10**6):invalid+=1;continue
  groups[(p["family"],p["key"])].append(p)
 out=[];stale=0
 for (family,key),rows in sorted(groups.items()):
  rev=max(x["revision"] for x in rows);current=[x for x in rows if x["revision"]==rev];stale+=len(rows)-len(current)
  if any(x!=current[0] for x in current):
   result=dict(state="conflict",reason="same_revision_disagreement",matched_rules=[])
  else:
   packet=current[0]
   try:
    if not exact(packet,("mode","family","key","revision","as_of","payload","digest")) or not integer(packet["as_of"],1,now) or packet["digest"]!=digest({k:v for k,v in packet.items() if k!="digest"}):raise ValueError("envelope_digest")
    result=_evaluate(family,packet["payload"],packet["as_of"],current_refs)
   except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):result=dict(state="blocked",reason="invalid_or_unbound_fixture",matched_rules=[])
  out.append(dict(family=family,key=key,revision=rev,**result))
 covered={k for r in FAMILY_CODES.values() for k in r}
 return dict(mode="synthetic",catalogue_rule_count=len(covered),results=out,matched_rules=sorted({k for r in out for k in r["matched_rules"]}),invalid=invalid,stale=stale,main_stream_writes=0,publication_ready=False)
