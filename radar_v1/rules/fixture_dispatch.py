"""Local integration harness for the typed rule extensions.
It does not run inside the production collector or write to the editorial feed.
Only explicit synthetic inputs and current fixture evidence are accepted.
"""
import re
from collections import defaultdict
from cases.brief.dependencies import digest
from radar_v1.rules import auction_extensions,gameplay_extensions,incident_extensions,market_extensions,official_extensions,community_extensions,media_extensions,analysis_extensions,context_notices
RULE_SETS={
 context_notices:("G01","I01","K01","K08"),
 community_extensions:("I02","I03","I04","I05","I06","I07","I08"),
 media_extensions:("J05","J06","J07","J08","J09","J10"),
 analysis_extensions:("K02","K03","K04","K05","K06","K07","K09","K10","K11","K12","K13","K14"),
 auction_extensions:("C06","C07","C08","C09","C10","C11","C12"),
 market_extensions:("D02","D03","D05","D06","D07","D08","D09","D10","D11","D12"),
 official_extensions:("F02","F04","F06","F07","F08","F09","F10","F11","F12","F13","F14"),
 gameplay_extensions:("G02","G03","G04","G05","G06","G07","G08","G09","G10"),
 incident_extensions:("H07","H08","H09","H10"),
}
ROUTES={rule:module.evaluate for module,rules in RULE_SETS.items() for rule in rules}
def _fixture(x):return isinstance(x,str) and re.fullmatch(r"fixture:[A-Za-z0-9._:-]{1,110}",x) is not None
def evaluate_batch(rows,*,now,current_refs,mode):
 if mode!="synthetic" or not isinstance(rows,list) or len(rows)>500 or not isinstance(current_refs,set) or len(current_refs)>2000 or not all(_fixture(r) for r in current_refs) or type(now) is not int or not 1<=now<=4102444800:raise ValueError("fixture_only_dispatch")
 groups=defaultdict(list);unsupported=0;invalid=0
 for row in rows:
  if not isinstance(row,dict) or row.get("mode")!="synthetic" or not _fixture(row.get("object_ref")) or not isinstance(row.get("scope"),str) or not re.fullmatch(r"(pc|mobile|global):[A-Za-z0-9._:-]{1,60}",row["scope"]) or type(row.get("revision")) is not int or not 1<=row["revision"]<=10**6 or not isinstance(row.get("rule"),str):
   invalid+=1;continue
  if row["rule"] not in ROUTES:unsupported+=1;continue
  groups[(row["scope"],row["object_ref"],row["rule"])].append(row)
 results=[];stale=0
 for (scope,obj,rule),items in sorted(groups.items()):
  rev=max(x["revision"] for x in items);latest=[x for x in items if x["revision"]==rev];stale+=len(items)-len(latest)
  # Do not silently drop malformed latest and resurrect a prior revision.
  if any(x!=latest[0] for x in latest):
   decision=dict(state="conflict",reason="same_revision_disagreement",rule=None)
  else:
   try:decision=ROUTES[rule](latest[0],now=now,current_refs=current_refs)
   except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):decision=dict(state="blocked",reason="malformed_fixture",rule=None)
  decision=dict(decision,publication_ready=False,fixture_only=True)
  results.append(dict(scope=scope,object_ref=obj,requested_rule=rule,revision=rev,decision=decision))
 return dict(mode="synthetic",results=results,invalid_rows=invalid,unsupported_rows=unsupported,stale_rows=stale,main_stream_writes=0,publication_ready=False)
