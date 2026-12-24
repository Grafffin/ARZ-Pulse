import runpy,tempfile,unittest
from quality.ranking import rank
f=runpy.run_path("tests/quality/test_ranking.py");item=f["item"]
B=runpy.run_path("tests/performance/bench_history.py")
class Comparison(unittest.TestCase):
    def test_old_and_new(self):
        rows=[item(i) for i in range(20)]+[item(200,"auction","correction",n={}),item(201,"official","deadline",n={}),item(202,"video",None)]
        with tempfile.TemporaryDirectory() as root:
            m=B["fixture_app"](root)
            try:
                legacy=m.editorial_rank_lane([dict(kind=r["kind"],interest=r["score"]["N"],href=r["event_id"]) for r in rows])
            finally:m.c.close()
        new=rank(rows)
        self.assertNotEqual(legacy[0]["href"],"fixture:200");self.assertEqual(new[0]["event_id"],"fixture:200")
        self.assertEqual(len({r["event_id"] for r in new}),len(new))
    def test_withdrawal_never_resurfaces(self):
        a=item(1);b=dict(item(1,withdrawn=True),revision=2)
        self.assertEqual(rank([a,b]),[])
        c=dict(a,priority="correction")
        self.assertEqual(rank([a,c]),[])
if __name__=="__main__":unittest.main()
