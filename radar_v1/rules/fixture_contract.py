"""Common strict validation for the synthetic extension contracts.
A fixture ref is not live source proof. No source fetching or user profiling.
"""
import re
from cases.brief.dependencies import digest
MAX=4102444800
FIELDS={"mode","rule","scope","object_ref","revision","source_refs","authority_ref","payload","digest"}
def fixture(v):return isinstance(v,str) and re.fullmatch(r"fixture:[A-Za-z0-9._:-]{1,110}",v) is not None
def scope(v,global_ok=False):return isinstance(v,str) and re.fullmatch(r"(pc|mobile|global):[A-Za-z0-9._:-]{1,60}" if global_ok else r"(pc|mobile):[A-Za-z0-9._:-]{1,60}",v) is not None
def integer(v,lo=1,hi=MAX):return type(v) is int and lo<=v<=hi
def exact(v,keys):return isinstance(v,dict) and set(v)==set(keys)
def base(row,now,current_refs,*,global_ok=False):
 out=dict(rule=None,state="watch",fixture_only=True,publication_ready=False)
 if not exact(row,FIELDS) or row["mode"]!="synthetic" or row["digest"]!=digest({k:v for k,v in row.items() if k!="digest"}):return dict(out,state="blocked",reason="unbound_observation"),None
 if not scope(row["scope"],global_ok) or not fixture(row["object_ref"]) or not integer(row["revision"],1,10**6) or not integer(now) or not isinstance(row["rule"],str) or not isinstance(row["source_refs"],list) or not 1<=len(row["source_refs"])<=500 or not all(fixture(x) for x in row["source_refs"]) or not isinstance(current_refs,set) or not set(row["source_refs"])<=current_refs:return dict(out,state="blocked",reason="missing_current_source"),None
 return out,Context(row,now,current_refs)
class Context:
 def __init__(self,row,now,current_refs):
  self.row=row;self.now=now;self.scope=row["scope"];self.obj=row["object_ref"];self.rev=row["revision"];self.rule=row["rule"];self.payload=row["payload"];self.refs=set(row["source_refs"]);self.current=current_refs
 def bound(self,r):return isinstance(r,str) and r in self.refs
 def authority(self):r=self.row["authority_ref"];return fixture(r) and r in self.current
 def result(self,**kw):return dict(rule=self.rule,state="research",fixture_only=True,publication_ready=False,**kw)
 def bound_distinct(self,values):return all(self.bound(x) for x in values) and len(set(values))==len(values)
