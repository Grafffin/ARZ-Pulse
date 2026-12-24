"""P38 E01–E08 typed fictional rule documents and comparisons.

No retrieval, legal advice, judgement of real players, or inferred authority.
Dates, scope, source proof and exact version links are required.
"""
from collections import defaultdict,Counter
from html import unescape
import re
from cases.brief.dependencies import digest
FIELDS={"mode","scope","document_id","rule_key","clause_id","version","kind","announced_at","effective_from","effective_to","authority_ref","source_ref","previous_ref","payload","digest"}
FIELDS_BY_KIND={
 "rule_text":{"text","transition_end"},
 "exception":{"category","conditions","example_level","example_account_days"},
 "clarification":{"target_ref","text","status"},
 "application":{"min_level","min_account_days","region","deadline","application_ref"},
 "procedure":{"fields","deadline_days","section_ref"},
}
MAX=4102444800
def _int(v,lo=1,hi=MAX):return type(v) is int and lo<=v<=hi
def _fixture(v):return isinstance(v,str) and re.fullmatch(r"fixture:[A-Za-z0-9._:-]{1,110}",v) is not None
def _scope(v):return isinstance(v,str) and re.fullmatch(r"(pc|mobile|global):[A-Za-z0-9._:-]{1,60}",v) is not None
def _text(v,n=400):return isinstance(v,str) and 0<len(v.strip())<=n
def _sealed(x,fields):return isinstance(x,dict) and set(x)==fields and x.get("mode")=="synthetic" and x.get("digest")==digest({k:v for k,v in x.items() if k!="digest"})
def _norm(s):
 # Only harmless fixture formatting. Unknown markup is ambiguous, not ignored.
 s=re.sub(r"</?(?:b|strong|i|em|p|br)\s*/?>"," ",s,flags=re.I)
 s=unescape(s)
 if "<" in s or ">" in s:return None
 return " ".join(s.split())
def _condition(x):return isinstance(x,dict) and set(x)=={"op","value"} and x["op"] in (">",">=") and _int(x["value"],0,100000)
def _eligible(x,value):return None if value is None else value>=x["value"] if x["op"]==">=" else value>x["value"]
def _valid(r,now):
 if not _sealed(r,FIELDS):raise ValueError("unbound_rule_document")
 if not (_scope(r["scope"]) and all(_fixture(r[k]) for k in ("document_id","rule_key","version","source_ref","authority_ref")) and (r["previous_ref"] is None or _fixture(r["previous_ref"])) and isinstance(r["clause_id"],str) and re.fullmatch(r"[1-9][0-9]{0,2}(?:\.[0-9]{1,3}){1,3}",r["clause_id"]) and r["kind"] in FIELDS_BY_KIND and _int(r["announced_at"],1,now) and _int(r["effective_from"]) and (r["effective_to"] is None or _int(r["effective_to"]) and r["effective_to"]>r["effective_from"])):return False
 p=r["payload"];k=r["kind"]
 if not isinstance(p,dict) or set(p)!=FIELDS_BY_KIND[k]:return False
 if k=="rule_text":return _text(p["text"]) and _norm(p["text"]) is not None and (p["transition_end"] is None or _int(p["transition_end"]) and p["transition_end"]>=r["effective_from"])
 if k=="exception":return _text(p["category"]) and isinstance(p["conditions"],dict) and set(p["conditions"])=={"level","account_days"} and all(_condition(x) for x in p["conditions"].values()) and all(x is None or _int(x,0,100000) for x in (p["example_level"],p["example_account_days"]))
 if k=="clarification":return _fixture(p["target_ref"]) and _text(p["text"]) and p["status"] in ("interpretation","amendment_announced")
 if k=="application":return _condition(p["min_level"]) and _condition(p["min_account_days"]) and _scope(p["region"]) and _int(p["deadline"]) and _fixture(p["application_ref"])
 return isinstance(p["fields"],list) and 1<=len(p["fields"])<=20 and all(_text(x,80) for x in p["fields"]) and len(set(p["fields"]))==len(p["fields"]) and _int(p["deadline_days"],1,365) and _fixture(p["section_ref"])

def document_policy(rows,*,now,example=None,decision_samples=()):
 if not isinstance(rows,list) or len(rows)>200 or not _int(now) or not isinstance(decision_samples,(list,tuple)) or len(decision_samples)>500:raise ValueError("bounded_rule_fixture")
 groups=defaultdict(list);invalid=0
 for r in rows:
  if not _valid(r,now):invalid+=1;continue
  if r not in groups[(r["scope"],r["rule_key"])]:groups[(r["scope"],r["rule_key"])].append(r)
 cards=[]
 for (scope,key),items in sorted(groups.items()):
  refs=defaultdict(list);versions=defaultdict(list)
  for r in items:refs[r["source_ref"]].append(r);versions[(r["document_id"],r["version"])].append(r)
  conflict=any(len(v)>1 for v in refs.values()) or any(len(v)>1 for v in versions.values())
  items=sorted(items,key=lambda r:(r["announced_at"],r["effective_from"],r["source_ref"]))
  byref={r["source_ref"]:r for r in items};events=[];replaced=set()
  def add(code,rs,**kw):events.append(dict(rule=code,source_refs=sorted(set(rs)),**kw,publication_ready=False))
  for r in items:
   p=r["payload"];k=r["kind"];prior=byref.get(r["previous_ref"])
   exact=bool(prior and prior["kind"]==k and prior["document_id"]==r["document_id"] and prior["announced_at"]<=r["announced_at"] and prior["effective_from"]<r["effective_from"])
   if k=="rule_text" and exact:
    if _norm(p["text"])!=_norm(prior["payload"]["text"]):
     add("E01",[prior["source_ref"],r["source_ref"]],state="changed_text_fixture",before=_norm(prior["payload"]["text"]),after=_norm(p["text"]),effective_from=r["effective_from"],harsher_inferred=False)
    # Exact explicit replacement takes effect only at the new effective time.
    if r["effective_from"]<=now:replaced.add(prior["source_ref"])
   if k=="exception" and r["effective_from"]<=now and (r["effective_to"] is None or now<r["effective_to"]):
    values=[_eligible(p["conditions"]["level"],p["example_level"]),_eligible(p["conditions"]["account_days"],p["example_account_days"])]
    eligible=False if False in values else True if all(v is True for v in values) else None
    add("E02",[r["source_ref"]],state="fixture_exception_review",category=p["category"],eligible=eligible,violation_verified=False)
   if k=="clarification":
    target=byref.get(p["target_ref"])
    if target and target["kind"]=="rule_text" and target["announced_at"]<=r["announced_at"]:
     add("E03",[target["source_ref"],r["source_ref"]],state="interpretation_only" if p["status"]=="interpretation" else "amendment_announced",rule_replaced=False)
   if k=="application" and r["effective_from"]<=now<p["deadline"] and (r["effective_to"] is None or now<r["effective_to"]):
    ex=example or {}
    vals=[_eligible(p["min_level"],ex.get("level")) if _int(ex.get("level"),0,100000) else None,_eligible(p["min_account_days"],ex.get("account_days")) if _int(ex.get("account_days"),0,100000) else None,ex.get("region")==p["region"] if ex.get("region") is not None else None]
    qualify=False if False in vals else True if all(v is True for v in vals) else None
    add("E04",[r["source_ref"]],state="application_requirements_fixture",eligible=qualify,deadline=p["deadline"],application_ref=p["application_ref"])
   if k=="rule_text" and r["effective_from"]>now:
    add("E05",[r["source_ref"]],state="announced_future_rule",announced_at=r["announced_at"],effective_from=r["effective_from"],transition_end=p["transition_end"],reminder_key=digest([scope,key,r["version"],r["effective_from"]]))
   if k=="procedure" and exact and p!=prior["payload"]:
    add("E07",[prior["source_ref"],r["source_ref"]],state="active_procedure_fixture" if r["effective_from"]<=now else "announced_procedure",fields=p["fields"],deadline_days=p["deadline_days"],section_ref=p["section_ref"],effective_from=r["effective_from"])
  active=[r for r in items if r["kind"]=="rule_text" and r["source_ref"] not in replaced and r["effective_from"]<=now and (r["effective_to"] is None or now<r["effective_to"])]
  if len({_norm(r["payload"]["text"]) for r in active})>1:
   conflict=True
  if conflict:
   events=[e for e in events if e["rule"]=="E05"]
   add("E06",[r["source_ref"] for r in active] or [r["source_ref"] for r in items],state="conflict_review",effective_rule_unknown=True)
  cards.append(dict(scope=scope,rule_key=key,events=events,state="conflict_review" if conflict else "observed_fixture",active_refs=[] if conflict else [r["source_ref"] for r in active],publication_ready=False))
 trends=[]
 sample_fields={"mode","scope","rule_key","version","case_ref","conditions_key","at","outcome","independent_origin","source_ref","digest"}
 grouped=defaultdict(list)
 for r in decision_samples:
  if not _sealed(r,sample_fields) or not _scope(r["scope"]) or not all(_fixture(r[k]) for k in ("rule_key","version","case_ref","conditions_key","independent_origin","source_ref")) or not _int(r["at"],1,now) or r["outcome"] not in ("upheld","changed","revoked"):continue
  grouped[(r["scope"],r["rule_key"],r["version"],r["conditions_key"])].append(r)
 for (scope,key,version,conditions),samples in sorted(grouped.items()):
  # Two equal seven-day windows on the same rule version, distinct cases/
  # provenance. No hidden-order inference or causal claim.
  bycase=defaultdict(list)
  for r in samples:
   if now-14*86400<r["at"]<=now:bycase[r["case_ref"]].append(r)
  dedup=[v[0] for v in bycase.values() if all(r==v[0] for r in v)]
  before=[r for r in dedup if r["at"]<=now-7*86400];after=[r for r in dedup if r["at"]>now-7*86400]
  if any(len({r["independent_origin"] for r in v})<10 for v in (before,after)):continue
  if {r["independent_origin"] for r in before}&{r["independent_origin"] for r in after}:continue
  changes=lambda v:sum(r["outcome"] in ("changed","revoked") for r in v)
  b,a=changes(before),changes(after)
  if abs(a/len(after)-b/len(before))>=.2:
   trends.append(dict(rule="E08",scope=scope,rule_key=key,version=version,conditions_key=conditions,before_count=len(before),after_count=len(after),before_changed=b,after_changed=a,hidden_order_verified=False,publication_ready=False))
 return dict(cards=cards,trends=trends,invalid_rows=invalid,fixture_only=True,publication_ready=False)
