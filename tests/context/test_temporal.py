import runpy,unittest,copy
from cases.context.index import LocalContextIndex
from cases.context.temporal import roles_at,assets_at,lists_at,list_metadata_digest
f=runpy.run_path("tests/context/test_context.py"); NOW=f["NOW"];fixture=f["fixture"];add=f["add"];role=f["role"];asset=f["asset"];listing=f["listing"]

class TemporalTests(unittest.TestCase):
    def test_role_period_and_latest(self):
        a=fixture();s=fixture();add(s,"role1","role",role(),attested=True,occurred=NOW-50,since=NOW-50,until=NOW+100)
        t=fixture();add(t,"role2","role",role("left"),attested=True,occurred=NOW)
        x=roles_at(LocalContextIndex([s,t]),a,event_at=NOW-10,as_of=NOW)["roles"][0]
        self.assertEqual(x["at_event"]["state"],"verified_at_date_fixture")
        self.assertEqual(x["at_as_of"]["state"],"ended")
        self.assertEqual(x["latest_known"][0]["value"]["state"],"left")
    def test_new_role_not_backdated(self):
        s=fixture();add(s,"role1","role",role(),attested=True,since=NOW,until=NOW+100)
        x=roles_at(LocalContextIndex([s]),fixture(),event_at=NOW-1,as_of=NOW)["roles"][0]
        self.assertEqual(x["at_event"]["state"],"unknown")
        self.assertEqual(x["at_as_of"]["state"],"verified_at_date_fixture")
    def test_achievement_report_not_award(self):
        s=fixture();add(s,"award1","achievement",dict(label="Фиктивная награда",state="reported"),attested=True)
        self.assertEqual(roles_at(LocalContextIndex([s]),fixture(),event_at=NOW,as_of=NOW)["achievements"][0]["state"],"reported")
    def test_asset_won_and_rented_not_owned(self):
        s=fixture();add(s,"a001","asset_relation",asset("won_auction","a1"),attested=True)
        add(s,"a002","asset_relation",asset("rented","a2"),attested=True)
        x=assets_at(LocalContextIndex([s]),fixture(),event_at=NOW,as_of=NOW)
        self.assertEqual([r["at_as_of"]["state"] for r in x["assets"]],["unknown","unknown"])
    def test_t19_transfer_removes_current_not_past(self):
        s=fixture();add(s,"a001","asset_relation",asset("owned"),attested=True,occurred=NOW-50,since=NOW-50,until=NOW+20)
        t=fixture();add(t,"a002","asset_relation",asset("transferred"),attested=True,occurred=NOW)
        x=assets_at(LocalContextIndex([s,t]),fixture(),event_at=NOW-1,as_of=NOW)["assets"][0]
        self.assertEqual(x["at_event"]["state"],"verified_at_date_fixture")
        self.assertEqual(x["at_as_of"]["state"],"ended")
    def test_t20_withdrawal(self):
        s=fixture();add(s,"a001","asset_relation",asset(),attested=True)
        self.assertEqual(assets_at(LocalContextIndex([s]),fixture(),event_at=NOW,as_of=NOW)["assets"][0]["at_as_of"]["state"],"verified_at_date_fixture")
        s["evidence"][0]["state"]="withdrawn"
        self.assertEqual(assets_at(LocalContextIndex([s]),fixture(),event_at=NOW,as_of=NOW)["assets"],[])
    def listmeta(self,r,edition="v1",row="row1",list_id="local1"):
        v=r["candidate"]["value"]
        m=dict(claim_id=r["claim_id"],list_id=list_id,row_id=row,edition=edition,list_kind=v["list_label"],scope=v["scope"],organization=v["organization"],source_tokens=r["source_tokens"],restriction="игровая роль",observed_at=NOW)
        m["proof"]=list_metadata_digest(m);return m
    def test_t18_local_list_distinct_and_page_missing(self):
        s=fixture();v=listing();v["list_label"]="ЧС"
        add(s,"list1","list_entry",v,attested=True,occurred=NOW-20,since=NOW-20,until=NOW+100)
        idx=LocalContextIndex([s]);a=fixture()
        r=idx.lookup(a,kind="list_entry",from_utc=NOW-20,to_utc=NOW+1)["candidates"][0]
        m=self.listmeta(r)
        x=lists_at(idx,a,[m],event_at=NOW-1,as_of=NOW)["entries"][0]
        self.assertEqual(x["list_kind"],"ЧС")
        self.assertEqual(x["at_as_of"]["state"],"verified_at_date_fixture")
        self.assertEqual(lists_at(idx,a,[],event_at=NOW-1,as_of=NOW)["entries"],[])
        m["list_kind"]="ЧСП";m["proof"]=list_metadata_digest(m)
        self.assertEqual(lists_at(idx,a,[m],event_at=NOW-1,as_of=NOW)["entries"],[])
    def test_list_removal_exact_row(self):
        s=fixture();add(s,"list1","list_entry",listing(),attested=True,occurred=NOW-20,since=NOW-20,until=NOW+100)
        t=fixture();add(t,"list2","list_entry",listing("excluded"),attested=True)
        idx=LocalContextIndex([s,t]);a=fixture()
        rows=idx.lookup(a,kind="list_entry",from_utc=NOW-20,to_utc=NOW+1)["candidates"]
        metas=[self.listmeta(r,edition="v2" if r["candidate"]["value"]["state"]=="excluded" else "v1") for r in rows]
        x=lists_at(idx,a,metas,event_at=NOW-1,as_of=NOW)["entries"][0]
        self.assertEqual(x["at_event"]["state"],"verified_at_date_fixture")
        self.assertEqual(x["at_as_of"]["state"],"ended")
        for m in metas:
            if m["edition"]=="v2":m["row_id"]="different";m["proof"]=list_metadata_digest(m)
        x=lists_at(idx,a,metas,event_at=NOW-1,as_of=NOW)
        self.assertEqual(len(x["entries"]),2)
        self.assertEqual(x["entries"][1 if x["entries"][0]["row_id"]=="different" else 0]["at_as_of"]["state"],"verified_at_date_fixture")

if __name__=="__main__":unittest.main()
