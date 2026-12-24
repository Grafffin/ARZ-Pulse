import copy,runpy,unittest,hashlib
from cases.context.index import LocalContextIndex
from cases.context.temporal import assets_at
from cases.context.valuation import estimate,proof
f=runpy.run_path("tests/context/test_context.py");NOW=f["NOW"];fixture=f["fixture"];add=f["add"];SERVER=f["SERVER"]

def retag(x):x["proof"]=proof(x);return x
def setup():
    s=fixture()
    for i in range(3):
        add(s,"own"+str(i),"asset_relation",dict(asset_type="house",asset_game_id="house"+str(i),asset_label="Фиктивный дом",relation="owned"),attested=True)
    add(s,"rent","asset_relation",dict(asset_type="vehicle",asset_game_id="car0",asset_label="Фиктивная машина",relation="rented"),attested=True)
    idx=LocalContextIndex([s]);a=fixture()
    assets=assets_at(idx,a,event_at=NOW,as_of=NOW)["assets"]
    targets=[]
    for o in assets:
        if o["asset_game_id"]=="house2":continue
        targets.append(retag(dict(asset_type=o["asset_type"],asset_game_id=o["asset_game_id"],server_key=SERVER,currency="SA$",model=o["asset_game_id"],**{"class":"standard"},modification="none",rare=False,quantity=1,ownership_refs=o["at_event"]["refs"])))
    trades=[]
    for t in targets:
        start={"house0":80,"house1":120,"car0":30}[t["asset_game_id"]]
        for j in range(5):
            item={k:t[k] for k in ("server_key","currency","asset_type","model","class","modification")}
            trades.append(retag(dict(item,trade_id=t["asset_game_id"]+str(j),origin_group=t["asset_game_id"]+"-origin"+str(j),kind="completed_sale",price=(start+j*10)*10**6,occurred_at=NOW-j,source_token=hashlib.sha256((t["asset_game_id"]+str(j)).encode()).hexdigest(),mode="synthetic")))
    return s,a,idx,targets,trades

class Valuation(unittest.TestCase):
    def test_t21_range_and_t22_withdrawal(self):
        s,a,idx,t,r=setup()
        x=estimate(idx,a,t,r,date=NOW,as_of=NOW)
        self.assertEqual((x["known_owned"],x["estimated"]),(3,2));self.assertEqual((x["totals"][0]["low"],x["totals"][0]["high"]),("220000000","260000000"))
        next(e for e in s["evidence"] if e["id"]=="evd:own1")["state"]="withdrawn"
        x=estimate(LocalContextIndex([s]),a,t,r,date=NOW,as_of=NOW)
        self.assertEqual((x["known_owned"],x["estimated"]),(2,1));self.assertEqual((x["totals"][0]["low"],x["totals"][0]["high"]),("90000000","110000000"))
    def test_listings_not_sales_and_currency_mismatch(self):
        s,a,idx,t,r=setup()
        for item in r:
            if item["model"]=="house0":item["kind"]="listing";retag(item)
            if item["model"]=="house1":item["currency"]="VC$";retag(item)
        x=estimate(idx,a,t,r,date=NOW,as_of=NOW)
        self.assertEqual(x["estimated"],0)
        self.assertEqual(len(x["objects"][0]["listings"]),5)
        self.assertIsNone(x["totals"][0]["low"])
    def test_duplicate_origin_cannot_reach_minimum(self):
        s,a,idx,t,r=setup()
        for item in r:
            if item["model"]=="house0":item["origin_group"]="same";retag(item)
        r += [copy.deepcopy(r[0])]*8
        self.assertEqual(estimate(idx,a,t,r,date=NOW,as_of=NOW)["estimated"],1)
    def test_exact_scope_and_sample_period(self):
        s,a,idx,t,r=setup()
        for item in r:
            if item["model"]=="house0":item["server_key"]="pc:other";retag(item)
            if item["model"]=="house1":item["occurred_at"]=NOW-8*86400;retag(item)
        self.assertEqual(estimate(idx,a,t,r,date=NOW,as_of=NOW)["estimated"],0)
    def test_identity_removed_and_bad_proof(self):
        s,a,idx,t,r=setup();a["subject"]["method"]="unresolved"
        self.assertEqual(estimate(idx,a,t,r,date=NOW,as_of=NOW)["state"],"identity_unresolved")
        a=fixture();t[0]["quantity"]=99
        self.assertEqual(estimate(idx,a,t,r,date=NOW,as_of=NOW)["estimated"],1)

if __name__=="__main__":unittest.main()
