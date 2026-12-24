"""P38 strict typed fixture policy F01/F03/F05.
No live developer identity, media analysis, publication or inference of release
from a teaser. Existing official source cards remain merely observed facts.
"""
from collections import defaultdict
import re
from cases.brief.dependencies import digest
KINDS={"teaser","announcement","started","correction","patchnote","rule_change","cancelled","ended"}
FIELDS={"mode","scope","story_id","revision","kind","date","source_ref","authority_ref","previous_ref","payload","digest"}
FIELDS_BY_KIND={
 "teaser":{"media_ref","observation","hinted_name"},
 "announcement":{"start","end","timezone_offset_min","eligibility","action","guarantee"},
 "started":{"announcement_ref","start"},
 "correction":{"start","end","eligibility","action","guarantee","reason"},
 "patchnote":{"changes"},"rule_change":{"changes"},
 "cancelled":{"reason"},"ended":{"reason"},
}
MAX_TIME=4102444800
def _int(v,lo=1,hi=MAX_TIME):return type(v) is int and lo<=v<=hi
def _fixture(x):return isinstance(x,str) and re.fullmatch(r"fixture:[A-Za-z0-9._:-]{1,110}",x) is not None
def _text(x,n=200):return isinstance(x,str) and 0<len(x.strip())<=n and x==x.strip()
def _level(x):return isinstance(x,dict) and set(x)=={"op","value"} and x["op"] in (">",">=") and _int(x["value"],0,10000)

def _valid(r,now):
 if not isinstance(r,dict) or set(r)!=FIELDS or r["mode"]!="synthetic" or r["digest"]!=digest({k:v for k,v in r.items() if k!="digest"}):raise ValueError("unbound_official_observation")
 if not (isinstance(r["scope"],str) and re.fullmatch(r"(pc|mobile|global):[A-Za-z0-9._:-]{1,60}",r["scope"]) and _fixture(r["story_id"]) and _fixture(r["source_ref"]) and (r["authority_ref"] is None or _fixture(r["authority_ref"])) and (r["previous_ref"] is None or _fixture(r["previous_ref"])) and _int(r["revision"],1,1_000_000) and _int(r["date"],1,now) and r["kind"] in KINDS):return False
 p=r["payload"];k=r["kind"]
 if not isinstance(p,dict) or set(p)!=FIELDS_BY_KIND[k]:return False
 if k=="teaser":return (p["media_ref"] is None or _fixture(p["media_ref"])) and p["observation"] in ("hinted","shown") and (p["hinted_name"] is None or _text(p["hinted_name"]))
 if k=="announcement":return _int(p["start"]) and _int(p["end"]) and p["start"]<p["end"] and _int(p["timezone_offset_min"],-720,840) and _level(p["eligibility"]) and _text(p["action"]) and (p["guarantee"] is None or _text(p["guarantee"]))
 if k=="started":return _fixture(p["announcement_ref"]) and _int(p["start"])
 if k=="correction":return all(p[x] is None or _int(p[x]) for x in ("start","end")) and (p["eligibility"] is None or _level(p["eligibility"])) and all(p[x] is None or _text(p[x]) for x in ("action","guarantee")) and _text(p["reason"])
 if k in ("cancelled","ended"):return _text(p["reason"])
 return isinstance(p["changes"],list) and 1<=len(p["changes"])<=30 and all(isinstance(x,dict) and set(x)=={"id","impact","statement_ref","summary"} and _fixture(x["id"]) and _fixture(x["statement_ref"]) and _int(x["impact"],0,100) and _text(x["summary"]) for x in p["changes"])

def official_policy(rows,*,now,player_level=None):
 if not isinstance(rows,list) or len(rows)>100 or not _int(now) or player_level is not None and not _int(player_level,0,10000):raise ValueError("bounded_official_fixture")
 groups=defaultdict(list);invalid=0
 for r in rows:
  if not _valid(r,now):invalid+=1;continue
  groups[(r["scope"],r["story_id"])].append(r)
 cards=[]
 for (scope,story),items in sorted(groups.items()):
  byrev=defaultdict(list)
  for r in items:byrev[r["revision"]].append(r)
  conflict=any(any(r!=v[0] for r in v) for v in byrev.values())
  history=[byrev[k][0] for k in sorted(byrev)]
  if len({r["source_ref"] for r in history})!=len(history) or any(a["date"]>b["date"] for a,b in zip(history,history[1:])):conflict=True
  state="watch";teaser=None;announcement=None;started=None;current=None;refs={};changes={};old_level=None;reasons=[]
  prev=None
  for r in history:
   k=r["kind"];p=r["payload"]
   if r["authority_ref"] is None:reasons.append("authority_missing");conflict=True;continue
   if k=="teaser":
    if current is None and not changes:teaser=r;state="teaser"
    else:conflict=True
   elif k=="announcement":
    if current is not None or started is not None:conflict=True
    else:
     announcement=r;current=p.copy();refs={x:r["source_ref"] for x in p};state="announced"
   elif k=="started":
    if state!="announced" or not announcement or p["announcement_ref"]!=announcement["source_ref"] or not current or p["start"]!=current["start"] or r["date"]<p["start"] or r["date"]>=current["end"]:
     reasons.append("start_not_bound_to_announcement");conflict=True
    else:started=r;state="started";refs["started"]=r["source_ref"]
   elif k=="correction":
    if not current or prev is None or r["previous_ref"]!=prev["source_ref"] or state not in ("announced","started"):
     reasons.append("correction_not_bound");conflict=True
    else:
     old_level=current["eligibility"]
     for x in ("start","end","eligibility","action","guarantee"):
      if p[x] is not None:
       if started and x=="start" and p[x]!=current[x]:conflict=True
       current[x]=p[x];refs[x]=r["source_ref"]
     if current["end"]<=current["start"]:conflict=True
   elif k in ("ended","cancelled"):
    if not current or prev is None or r["previous_ref"]!=prev["source_ref"]:conflict=True
    else:state=k
   else:
    if current is not None:conflict=True
    if changes and (prev is None or r["previous_ref"]!=prev["source_ref"]):conflict=True
    for ch in p["changes"]:
     if ch["id"] in changes and ch!=changes[ch["id"]]:conflict=True
     changes[ch["id"]]=ch.copy()
    state=k
   prev=r
  last=history[-1]
  if conflict:state="conflict"
  elif current and now>=current["end"] and state in ("started","announced"):state="ended"
  def eligible(level):
   return None if level is None or player_level is None else player_level>=level["value"] if level["op"]==">=" else player_level>level["value"]
  rule_ids=[]
  if state=="teaser" and teaser:rule_ids.append("F01")
  if state=="started":rule_ids.append("F03")
  if state in ("patchnote","rule_change") and changes:rule_ids.append("F05")
  visible=current if state!="conflict" else None
  teaser_out=None
  if state=="teaser" and teaser:
   tp=teaser["payload"]
   # No visual claim or name without the explicit fixture media locator.
   teaser_out=dict(observation="shown" if tp["observation"]=="shown" and tp["media_ref"] else "hinted",media_ref=tp["media_ref"],hinted_name=tp["hinted_name"] if tp["media_ref"] else None,release_date=None,source_ref=teaser["source_ref"])
  cards.append(dict(scope=scope,story_id=story,state=state,revision=last["revision"],rules=rule_ids,fixture_only=True,teaser=teaser_out,terms=visible,
                    eligible=eligible(visible["eligibility"]) if visible else None,previous_eligible=eligible(old_level) if visible else None,
                    remaining_seconds=max(0,visible["end"]-now) if visible and state=="started" else None,
                    reminder_key=digest([scope,story,last["revision"],visible["start"]]) if visible and state=="announced" and now<visible["start"] else None,
                    changes=sorted(changes.values(),key=lambda x:(-x["impact"],x["id"]))[:4] if state in ("patchnote","rule_change") else [],
                    field_refs=refs if visible else {},source_refs=[r["source_ref"] for r in history],reasons=sorted(set(reasons)),reward_issued_verified=False,publication_ready=False))
 return dict(cards=cards,invalid_rows=invalid,fixture_only=True,publication_ready=False)
