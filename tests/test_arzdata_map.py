import json,sqlite3,unittest
from ops import arzdata_map as m
NOW=1798186700
def page(server,owner="Game_Owner",n=110,duplicate=False):
    rows=[dict(n=i,id=1000*server+i,nm="shop",o=owner if i==1 else None,t=2,x=i,y=-2*i) for i in range(n)]
    if duplicate:rows.append(rows[0])
    data=dict(nv=["house","business"],business=rows,house=[dict(n=i,id=3000*server+i,x=i*2,y=i) for i in range(n)],place=[])
    return ('<p>Обновлено 25.12, 11:17</p><script>window.ARZ_MAP_PAGE = { RE: { server: '+str(server)+', serverName: '+json.dumps(m.SERVERS[server])+', kind: "business", status: "all", group: false, data: '+json.dumps(data)+', btypes: {"2":"shop type"}, map: {} } };</script>').encode()
class TestMap(unittest.TestCase):
    def setUp(self):self.db=sqlite3.connect(":memory:");m.init(self.db,NOW)
    def tearDown(self):self.db.close()
    def test_parse_scope(self):
        a=m.parse_map(page(31),31);self.assertEqual(a["counts"],{"business":110,"house":110})
        self.assertEqual(a["source_label"],"25.12, 11:17")
        with self.assertRaises(ValueError):m.parse_map(page(31),32)
        with self.assertRaises(ValueError):m.parse_map(page(31,duplicate=True),31)
    def test_object_keys_and_history(self):
        a=m.parse_map(page(31),31);b=m.parse_map(page(32,"Other_Owner"),32)
        m.persist(self.db,a,NOW);m.persist(self.db,b,NOW)
        self.assertEqual(m.lookup(self.db,31,"business",1)["object"]["owner_nick"],"Game_Owner")
        self.assertEqual(m.lookup(self.db,32,"business",1)["object"]["owner_nick"],"Other_Owner")
        self.assertEqual(m.lookup(self.db,31,"house",1)["object"]["name"],None)
        self.assertEqual(m.status(self.db)["changes"],0)
        self.assertTrue(m.persist(self.db,a,NOW+3600)["same_snapshot"])
        m.persist(self.db,m.parse_map(page(31,"New_Owner"),31),NOW+7200)
        self.assertEqual(m.status(self.db)["changes"],1)
        self.assertEqual(m.lookup(self.db,31,"business",227)["state"],"not_listed")
        self.assertFalse(m.lookup(self.db,31,"business",227)["absence_is_proof"])
    def test_partial_and_backoff(self):
        m.persist(self.db,m.parse_map(page(31,n=200),31),NOW)
        self.assertEqual(m.persist(self.db,m.parse_map(page(31,n=110),31),NOW+60)["state"],"suspect_partial")
        self.assertEqual(m.lookup(self.db,31,"business",150)["state"],"observed")
        self.assertEqual(m.reserve(self.db,NOW)[0],32)
        self.assertIsNone(m.reserve(self.db,NOW+1))
        m.fail(self.db,32,NOW,"http_429",3600,True)
        self.assertIsNone(m.reserve(self.db,NOW+1000))
if __name__=="__main__":unittest.main()
