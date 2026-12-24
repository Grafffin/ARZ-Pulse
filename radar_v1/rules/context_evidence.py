"""P38 B01–B12: case-bound fictional gameplay context, not player dossiers.
Only K2 validated current fixture evidence, bounded interval and explicit
structure/list/object identifiers. Never searches or merges real identities.
"""
from collections import defaultdict
import re
from cases.brief.dependencies import digest
from cases.context.index import LocalContextIndex,binding
from cases.context.temporal import roles_at,assets_at,lists_at,_rows

ROSTER_FIELDS={"mode","scope","roster_id","structure_version","filter_id","edition","at","complete","source_ref","entries","digest"}
ENTRY_FIELDS={"game_id","organization","role","status"}
EXTRA_FIELDS={"mode","kind","claim_id","source_tokens","data","digest"}
MAX=4102444800
def _fixture(x):return isinstance(x,str) and re.fullmatch(r"fixture:[A-Za-z0-9._:-]{1,110}",x) is not None
def _text(x,n=100):return isinstance(x,str) and 0<len(x.strip())<=n and x==x.strip()
def _time(x):return type(x) is int and 0<x<MAX
def _sealed(x,fields):
 return isinstance(x,dict) and set(x)==fields and x.get("mode")=="synthetic" and x.get("digest")==digest({k:v for k,v in x.items() if k!="digest"})

def _roster(x,scope,as_of):
 if not _sealed(x,ROSTER_FIELDS) or x["scope"]!=scope or not all(_fixture(x[k]) for k in ("roster_id","structure_version","filter_id","edition","source_ref")) or not _time(x["at"]) or x["at"]>as_of or x["complete"] is not True or not isinstance(x["entries"],list) or len(x["entries"])>2000:return None
 entries={}
 for r in x["entries"]:
  if not isinstance(r,dict) or set(r)!=ENTRY_FIELDS or not all(_text(r[k]) for k in ("game_id","organization","role")) or r["status"] not in ("held","acting","candidate"):return None
  key=(r["game_id"],r["organization"],r["role"])
  if key in entries:return None
  entries[key]=r["status"]
 return entries

def _extras(rows,extra,kind):
 mapping=defaultdict(list)
 for r in rows:
  for x in extra:
   if not _sealed(x,EXTRA_FIELDS) or x["kind"]!=kind or x["claim_id"]!=r["claim_id"] or x["source_tokens"]!=r["source_tokens"] or not isinstance(x["data"],dict):continue
   if x not in mapping[r["claim_id"]]:mapping[r["claim_id"]].append(x)
 return {k:v[0]["data"] for k,v in mapping.items() if len(v)==1}

def context_policy(index,anchor,*,event_at,as_of,rosters=(),list_metadata=(),extra=(),overlap_rule=None):
 if not isinstance(index,LocalContextIndex) or not _time(event_at) or not _time(as_of) or not 0<=as_of-event_at<366*86400 or not isinstance(rosters,(list,tuple)) or len(rosters)>2 or not isinstance(extra,(list,tuple)) or len(extra)>100:raise ValueError("bounded_context_fixture")
 proof,_=binding(anchor)
 def base(events,**kw):return dict(events=events,fixture_only=True,publication_ready=False,**kw)
 if not proof:return base([dict(rule="B09",state="identity_unresolved",merge_allowed=False)],state="identity_unresolved")
 case,scope,subject,game=proof["key"]
 roles=roles_at(index,anchor,event_at=event_at,as_of=as_of)
 assets=assets_at(index,anchor,event_at=event_at,as_of=as_of)
 lists=lists_at(index,anchor,list(list_metadata),event_at=event_at,as_of=as_of)
 rr=_rows(index,anchor,"role",as_of);aa=_rows(index,anchor,"asset_relation",as_of);ll=_rows(index,anchor,"list_entry",as_of);aliases=_rows(index,anchor,"alias_change",as_of);achievements=_rows(index,anchor,"achievement",as_of)
 if any(x is None for x in (rr,aa,ll,aliases,achievements)):return base([],state="incomplete_context")
 events=[]
 def add(code,refs=(),**kwargs):events.append(dict(rule=code,claim_refs=sorted(set(refs)),**kwargs,publication_ready=False))
 held=[x for x in roles["roles"] if x["at_event"]["state"]=="verified_at_date_fixture"]
 for x in held:
  add("B01",x["at_event"]["refs"],state="role_at_event_fixture",organization=x["organization"],role=x["role"],at_as_of=x["at_as_of"]["state"])
 # Complete comparable snapshots; no claims about real people from them.
 if len(rosters)==2:
  a,b=rosters;old=_roster(a,scope,as_of);new=_roster(b,scope,as_of)
  comparable=old is not None and new is not None and a["at"]<b["at"] and a["edition"]!=b["edition"] and all(a[k]==b[k] for k in ("roster_id","structure_version","filter_id"))
  if comparable:
   added=set(new)-set(old);removed=set(old)-set(new);changed={k for k in set(new)&set(old) if new[k]!=old[k]}
   if len(added)+len(removed)+len(changed)>=3:
    add("B12",state="aggregate_roster_difference_fixture",added=len(added),removed=len(removed),changed=len(changed),source_refs=[a["source_ref"],b["source_ref"]],no_dismissal_inferred=True)
   for key in sorted(added|changed):
    if key[0]!=game:continue
    status=new[key]
    appointed=[r for r in rr if r["candidate_claim_state"]=="verified" and r["candidate"]["value"]["state"]=="appointed" and r["candidate"]["value"]["organization"]==key[1] and r["candidate"]["value"]["role_game"]==key[2] and a["at"]<r["candidate"]["occurred_at"]["utc"]<=b["at"]]
    if status=="held" and appointed:
     add("B02",[r["claim_id"] for r in appointed],state="appointment_statement_fixture",organization=key[1],role=key[2],role_status=status,source_refs=[a["source_ref"],b["source_ref"]])
    elif status in ("acting","candidate"):
     add("B02",state="roster_status_only",organization=key[1],role=key[2],role_status=status,source_refs=[a["source_ref"],b["source_ref"]],appointment_verified=False)
   for key in sorted(removed):
    if key[0]!=game:continue
    left=[r for r in rr if r["candidate_claim_state"]=="verified" and r["candidate"]["value"]["state"]=="left" and r["candidate"]["value"]["organization"]==key[1] and r["candidate"]["value"]["role_game"]==key[2] and a["at"]<r["candidate"]["occurred_at"]["utc"]<=b["at"]]
    add("B03",[r["claim_id"] for r in left],state="explicit_departure_fixture" if left else "row_absent_departure_unknown",organization=key[1],role=key[2],source_refs=[a["source_ref"],b["source_ref"]],dismissal_inferred=False)
 # Two exact disjoint bounded periods, not a rename or a point observation.
 periods=defaultdict(list)
 for r in rr:
  c=r["candidate"];v=c["value"];start=c["valid_from"]["utc"];end=c["valid_to"]["utc"]
  if r["candidate_claim_state"]=="verified" and v["state"] in ("held","appointed") and start is not None and end is not None and start<end:
   periods[(v["organization"],v["role_game"])].append((start,end,r["claim_id"]))
 for (org,role),p in periods.items():
  p.sort()
  for a,b in zip(p,p[1:]):
   if a[1]<b[0] and b[0]<=as_of:
    add("B04",[a[2],b[2]],state="two_periods_fixture",organization=org,role=role,periods=[a[:2],b[:2]])
 row_by_id={r["claim_id"]:r for r in ll}
 for x in lists.get("entries",[]):
  refs=x["at_event"]["refs"]
  candidates=[row_by_id[k] for k in refs if k in row_by_id]
  if x["at_event"]["state"]=="verified_at_date_fixture":
   if x["list_kind"]=="ЧС":
    add("B05",refs,state="scoped_list_entry_fixture",list_kind="ЧС",scope=x["scope"],organization=x["organization"],restrictions=x["restrictions"])
   elif x["list_kind"]=="ЧСП" and any(_text(r["candidate"]["value"].get("expanded_label")) for r in candidates):
    add("B06",refs,state="scoped_list_entry_fixture",list_kind="ЧСП",scope=x["scope"],organization=x["organization"],expanded_labels=sorted({r["candidate"]["value"]["expanded_label"] for r in candidates if _text(r["candidate"]["value"].get("expanded_label"))}))
   if x["at_as_of"]["state"]!="verified_at_date_fixture":
    add("B07",refs+x["at_as_of"]["refs"],state="no_current_affirmation",reason="explicit_end_or_current_evidence_missing",removal_inferred=False)
 rare=_extras(aa,extra,"rare_asset")
 for a in assets["assets"]:
  refs=a["at_event"]["refs"]
  if a["at_event"]["state"]=="verified_at_date_fixture" and any(rare.get(k)=={"rare":True,"asset_game_id":a["asset_game_id"]} for k in refs):
   add("B08",refs,state="case_asset_context_fixture",asset_type=a["asset_type"],asset_game_id=a["asset_game_id"],at_event=a["at_event"]["state"],at_as_of=a["at_as_of"]["state"],loss_inferred=False)
 for r in aliases:
  if r["candidate_claim_state"]=="verified":
   c=r["candidate"];add("B09",[r["claim_id"]],state="explicit_alias_transition_fixture",occurred_at=c["occurred_at"]["utc"],merge_allowed=False)
 season=_extras(achievements,extra,"season_result")
 for r in achievements:
  v=r["candidate"]["value"];p=season.get(r["claim_id"],{})
  if r["candidate_claim_state"]=="verified" and v["state"]=="awarded" and set(p)=={"season_ref","result","table_ref"} and _fixture(p["season_ref"]) and _fixture(p["table_ref"]) and _text(p["result"]):
   add("B10",[r["claim_id"]],state="dated_result_fixture",season_ref=p["season_ref"],result=p["result"],table_ref=p["table_ref"])
 if overlap_rule is not None:
  fields={"mode","scope","roles","effective_from","effective_to","exception","source_ref","digest"}
  if _sealed(overlap_rule,fields) and overlap_rule["scope"]==scope and isinstance(overlap_rule["roles"],list) and len(overlap_rule["roles"])==2 and len(set(overlap_rule["roles"]))==2 and all(_text(x) for x in overlap_rule["roles"]) and _time(overlap_rule["effective_from"]) and _time(overlap_rule["effective_to"]) and overlap_rule["effective_from"]<=event_at<overlap_rule["effective_to"] and overlap_rule["exception"] in ("applies","not_applies","unknown") and _fixture(overlap_rule["source_ref"]):
   matches=[x for x in held if x["role"] in overlap_rule["roles"]]
   if len({x["role"] for x in matches})==2:
    add("B11",[q for x in matches for q in x["at_event"]["refs"]],state="review_exception_unknown" if overlap_rule["exception"]=="unknown" else "role_overlap_review",rule_source_ref=overlap_rule["source_ref"],exception=overlap_rule["exception"],violation_verified=False)
 return base(events,state="fixture_only")
