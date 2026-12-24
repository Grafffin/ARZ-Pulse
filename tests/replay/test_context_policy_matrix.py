import copy,runpy,unittest
from cases.brief.dependencies import digest
from cases.context.index import LocalContextIndex
from cases.context.temporal import list_metadata_digest
from radar_v1.rules.context_evidence import context_policy
f=runpy.run_path("tests/context/test_context.py");N=f["NOW"];S=f["SERVER"];G=f["GAME"];fixture=f["fixture"];add=f["add"];role=f["role"];asset=f["asset"];listing=f["listing"];T=f["T"]
E=N-50
def seal(x):x["digest"]=digest({k:v for k,v in x.items() if k!="digest"});return x
def snap_role(state="held",*,name="role001",at=N-100,since=N-100,until=N+100,verified=True,definition=None):
 s=fixture();v=definition or role(state);add(s,name,"role",v,occurred=at,since=since,until=until,attested=verified);return s
def old_snapshot(s,when):
 s=copy.deepcopy(s);s["as_of"]=when
 for e in s["evidence"]:
  e["observed_at"]=when;e["published_at"]=T(when)
 return s
def roster(entries,at,edition,**kw):
 x=dict(mode="synthetic",scope=S,roster_id="fixture:roster1",structure_version="fixture:layout1",filter_id="fixture:all",edition=edition,at=at,complete=True,source_ref="fixture:source:"+edition,entries=entries);x.update(kw);return seal(x)
def entry(game=G,role_name=None,status="held"):
 v=role();return dict(game_id=game,organization=v["organization"],role=role_name or v["role_game"],status=status)
def run(snaps,anchor=None,**kw):return context_policy(LocalContextIndex(snaps),anchor or fixture(),event_at=E,as_of=N,**kw)
def get(snaps,code,**kw):return next((r for r in run(snaps,**kw)["events"] if r["rule"]==code),None)
def first_row(snaps,kind):
 idx=LocalContextIndex(snaps);return idx.lookup(fixture(),kind=kind,from_utc=N-365*86400,to_utc=N+1)["candidates"][0]
def meta(rows,kind="rare_asset",data=None,claim_kind="asset_relation"):
 r=first_row(rows,claim_kind);return seal(dict(mode="synthetic",kind=kind,claim_id=r["claim_id"],source_tokens=r["source_tokens"],data=data or {"rare":True,"asset_game_id":"fictional-asset1"}))
def lm(snaps):
 r=first_row(snaps,"list_entry");v=r["candidate"]["value"]
 x=dict(claim_id=r["claim_id"],list_id="fixture:list",row_id="fixture:row",edition="fixture:edition",list_kind=v["list_label"],scope=v["scope"],organization=v["organization"],source_tokens=r["source_tokens"],restriction="Игровая роль",observed_at=N);x["proof"]=list_metadata_digest(x);return x
def list_snap(kind="ЧС",expanded=None,verified=True,until=N+200):
 s=fixture();v=listing();v["list_label"]=kind;v["expanded_label"]=expanded;add(s,"list001","list_entry",v,occurred=N-100,since=N-100,until=until,attested=verified);return s
class ContextMatrix(unittest.TestCase):
 def five(self,code,scenarios):
  for snaps,kw,expected,name in scenarios:
   with self.subTest(rule=code,name=name):self.assertEqual(get(snaps,code,**kw) is not None,expected)
 def test_B01_five(self):
  good=snap_role();later=snap_role(at=N-10,since=N-10);unverified=snap_role(verified=False);wrong=fixture();add(wrong,"role001","role",role(),game_id="other",attested=True)
  self.five("B01",[([good],{},True,"at event"),([later],{},False,"appointment later"),([unverified],{},False,"unverified"),([wrong],{},False,"wrong stable id"),([good],{"anchor":fixture(resolved=False)},False,"weak identity")])
 def test_B02_five(self):
  appointed=snap_role("appointed",at=N-20,since=N-20)
  old=roster([],N-30,"fixture:v1");new=roster([entry()],N-10,"fixture:v2")
  acting=roster([entry(status="acting")],N-10,"fixture:v2")
  candidate=roster([entry(status="candidate")],N-10,"fixture:v2")
  for snaps,b,expected,name in [([appointed],new,True,"exact appointment"),([],new,False,"absence is not appointment"),([],acting,True,"acting distinct"),([],candidate,True,"candidate distinct"),([appointed],roster([entry()],N-10,"fixture:v2",scope="pc:other"),False,"other scope")]:
   with self.subTest(name=name):self.assertEqual(get(snaps,"B02",rosters=[old,b]) is not None,expected)
  self.assertEqual(get([],"B02",rosters=[old,acting])["state"],"roster_status_only")
 def test_B03_five(self):
  old=roster([entry()],N-30,"fixture:v1");new=roster([],N-10,"fixture:v2");left=snap_role("left",at=N-20,since=None,until=None)
  for snaps,b,expected,name in [([],new,True,"absence unknown"),([left],new,True,"explicit left"),([],roster([],N-10,"fixture:v2",complete=False),False,"incomplete"),([],roster([],N-10,"fixture:v2",structure_version="fixture:layout2"),False,"structure changed"),([],roster([entry()],N-10,"fixture:v2"),False,"still present")]:
   with self.subTest(name=name):self.assertEqual(get(snaps,"B03",rosters=[old,b]) is not None,expected)
  self.assertFalse(get([],"B03",rosters=[old,new])["dismissal_inferred"])
 def test_B04_five(self):
  a=old_snapshot(snap_role(name="role001",at=N-300,since=N-300,until=N-200),N-250);b=snap_role(name="role002",at=N-100,since=N-100)
  overlap=snap_role(name="role003",at=N-260,since=N-260);unverified=snap_role(name="role004",at=N-100,since=N-100,verified=False)
  self.five("B04",[([a,b],{},True,"two periods"),([a],{},False,"one"),([a,overlap],{},False,"overlap"),([a,unverified],{},False,"unverified"),([a,b],{"anchor":fixture(resolved=False)},False,"weak id")])
 def test_B05_five(self):
  a=list_snap();b=list_snap("ЧСП","Частный специальный перечень");c=list_snap(verified=False)
  self.five("B05",[([a],{"list_metadata":[lm([a])]},True,"local list"),([a],{},False,"metadata absent"),([b],{"list_metadata":[lm([b])]},False,"different list"),([c],{"list_metadata":[lm([c])]},False,"reported only"),([a],{"list_metadata":[lm([a])],"anchor":fixture(resolved=False)},False,"weak id")])
 def test_B06_five(self):
  a=list_snap("ЧСП","Частный специальный перечень");b=list_snap("ЧСП",None);c=list_snap("ЧС","Чёрный список");d=list_snap("ЧСП","Частный специальный перечень",False)
  self.five("B06",[([a],{"list_metadata":[lm([a])]},True,"exact expanded label"),([b],{"list_metadata":[lm([b])]},False,"unknown expansion"),([c],{"list_metadata":[lm([c])]},False,"not ChSP"),([d],{"list_metadata":[lm([d])]},False,"unverified"),([a],{},False,"metadata absent")])
 def test_B07_five(self):
  a=old_snapshot(list_snap(until=N-20),N-30);b=list_snap()
  self.five("B07",[([a],{"list_metadata":[lm([a])]},True,"expired explicit interval"),([b],{"list_metadata":[lm([b])]},False,"still active"),([a],{},False,"no metadata"),([a],{"list_metadata":[lm([a])],"anchor":fixture(resolved=False)},False,"identity missing"),([],{},False,"no record")])
  self.assertFalse(get([a],"B07",list_metadata=[lm([a])])["removal_inferred"])
 def test_B08_five(self):
  a=fixture();add(a,"asset001","asset_relation",asset(),occurred=N-100,since=N-100,until=N+100,attested=True)
  b=fixture();add(b,"asset001","asset_relation",asset("rented"),occurred=N-100,since=N-100,until=N+100,attested=True)
  wrong=seal(dict(meta([a]),data={"rare":True,"asset_game_id":"other"}))
  self.five("B08",[([a],{"extra":[meta([a])]},True,"owned rare"),([a],{},False,"rarity unknown"),([b],{"extra":[meta([b])]},False,"rented"),([a],{"extra":[wrong]},False,"different object"),([a],{"extra":[meta([a])],"anchor":fixture(resolved=False)},False,"identity missing")])
  self.assertFalse(get([a],"B08",extra=[meta([a])])["loss_inferred"])
 def test_B09_five(self):
  a=fixture();add(a,"alias001","alias_change",dict(from_alias="Old_Fictional",to_alias="New_Fictional",game_id=G),attested=True)
  b=fixture();add(b,"alias001","alias_change",dict(from_alias="Old_Fictional",to_alias="New_Fictional",game_id=G),attested=False)
  c=fixture();add(c,"alias001","alias_change",dict(from_alias="Old_Fictional",to_alias="New_Fictional",game_id="other"),attested=True)
  self.five("B09",[([a],{},True,"exact transition"),([b],{},False,"unverified transition"),([c],{},False,"wrong id"),([],{"anchor":fixture(resolved=False)},True,"manual uncertainty"),([],{},False,"no transition")])
  self.assertFalse(get([a],"B09")["merge_allowed"])
 def test_B10_five(self):
  a=fixture();add(a,"achievement001","achievement",dict(label="Фиктивный турнир",state="awarded"),attested=True)
  b=fixture();add(b,"achievement001","achievement",dict(label="Фиктивный турнир",state="reported"),attested=True)
  data=dict(season_ref="fixture:season",result="Первое место",table_ref="fixture:table")
  m=meta([a],kind="season_result",data=data,claim_kind="achievement")
  self.five("B10",[([a],{"extra":[m]},True,"dated result"),([a],{},False,"table missing"),([b],{"extra":[meta([b],kind="season_result",data=data,claim_kind="achievement")]},False,"reported not awarded"),([a],{"extra":[seal(dict(m,source_tokens=["0"*64]))]},False,"wrong source"),([a],{"extra":[m],"anchor":fixture(resolved=False)},False,"identity unresolved")])
 def test_B11_five(self):
  a=snap_role();v=role();v["role_game"]="Другая роль";b=snap_role(name="role002",definition=v)
  rule=seal(dict(mode="synthetic",scope=S,roles=[role()["role_game"],v["role_game"]],effective_from=N-200,effective_to=N+100,exception="unknown",source_ref="fixture:rule"))
  self.five("B11",[([a,b],{"overlap_rule":rule},True,"overlap review"),([a],{"overlap_rule":rule},False,"only one role"),([a,b],{"overlap_rule":seal(dict(rule,effective_from=N-10))},False,"later rule"),([a,b],{"overlap_rule":seal(dict(rule,scope="pc:other"))},False,"wrong scope"),([a,b],{},False,"rule absent")])
  self.assertFalse(get([a,b],"B11",overlap_rule=rule)["violation_verified"])
 def test_B12_five(self):
  old=roster([entry("fixture:game1"),entry("fixture:game2")],N-30,"fixture:v1");new=roster([entry("fixture:game3"),entry("fixture:game4")],N-10,"fixture:v2")
  self.five("B12",[([],{"rosters":[old,new]},True,"four changes"),([],{"rosters":[old,seal(dict(new,complete=False))]},False,"incomplete"),([],{"rosters":[old,seal(dict(new,filter_id="fixture:different"))]},False,"different filter"),([],{"rosters":[old,seal(dict(new,structure_version="fixture:layout2"))]},False,"layout"),([],{"rosters":[old,seal(dict(new,entries=old["entries"]))]},False,"no changes")])
  result=get([],"B12",rosters=[old,new]);self.assertEqual((result["added"],result["removed"]),(2,2));self.assertNotIn("fixture:game1",repr(result))
if __name__=="__main__":unittest.main()
