import unittest
from ops.arzdata_map_evidence import evidence,static_business_reference
def obs(server,kind="business",n=226,owner="Game_Name",x=10):
    return dict(server=server,kind=kind,game_no=n,state="observed",observed_at=1000,source="public map",source_url="https://arzdata.com/map",object=dict(type_code=17,type_name="Club",name="Custom",owner_nick=owner,x=x,y=20))
class Evidence(unittest.TestCase):
    def test_scope_and_time(self):
        a={"server":32,"kind":"business","game_no":226,"event_time":500}
        r=evidence(a,obs(32))
        self.assertEqual(r["relation_to_event"],"after_event")
        self.assertFalse(r["past_owner_verified"]);self.assertFalse(r["sale_verified"])
        self.assertEqual(evidence(a,obs(31))["status"],"scope_mismatch")
        self.assertEqual(evidence(a,obs(32,"house"))["status"],"scope_mismatch")
    def test_notlisted(self):
        a={"server":32,"kind":"business","game_no":227}
        r=evidence(a,dict(a,state="not_listed"))
        self.assertFalse(r["absence_is_proof"]);self.assertEqual(r["facts"],[])
    def test_auction_status_and_nickname_are_separate(self):
        claim={"server":31,"kind":"house","game_no":393}
        current=obs(31,"house",393,owner=None)
        current["object"]["raw_status"]="auction"
        r=evidence(claim,current)
        self.assertEqual(r["auction_state"],"observed_on_auction")
        self.assertEqual(r["owner_field_status"],"no_accepted_nickname")
        self.assertIn("auction_status",[f["field"] for f in r["facts"]])
        self.assertFalse(r["unowned_verified"])
        self.assertFalse(r["auction_winner_verified"])
        current["object"]["owner_nick"]="Old_Owner"
        r=evidence(claim,current)
        self.assertEqual(r["owner_field_status"],"nickname_displayed")
        self.assertFalse(r["auction_winner_verified"])
        current["object"]["raw_status"]=None
        self.assertEqual(evidence(claim,current)["auction_state"],"not_established")
        self.assertEqual(evidence(dict(claim,server=32),current)["status"],"scope_mismatch")
    def test_shared_geometry_without_owner(self):
        r=static_business_reference(226,[obs(31),obs(32,owner="Other_Name")])
        self.assertEqual(r["state"],"cross_server_static_candidate")
        self.assertFalse(r["owner_inferred"]);self.assertNotIn("owner_nick",r)
        self.assertEqual(static_business_reference(226,[obs(31,"house"),obs(32,"house")])["state"],"insufficient")
        self.assertTrue(static_business_reference(226,[obs(31),obs(32,x=11)])["approximate_coordinates"])
        self.assertEqual(static_business_reference(226,[obs(31),obs(32,x=20)])["state"],"conflict_or_unknown")
if __name__=="__main__":unittest.main()
