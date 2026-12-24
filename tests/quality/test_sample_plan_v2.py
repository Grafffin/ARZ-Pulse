import unittest
from collections import Counter
from quality.sample_plan_v2 import choose

class TestFairPool(unittest.TestCase):
 def test_rare_kind_not_starved(self):
    strata={("complaint","closed","needs_review"):[(f"forum:{n}",1) for n in range(1,1000)],
            ("complaint","open","reply_available"):[(f"forum:{n}",1) for n in range(1000,2000)],
            ("auction","closed","same_post_agreement"):[("forum:2001",1)],
            ("official_update","unknown","official_reference"):[("official:123456",1)]}
    picked=choose(strata,seed="fixture",limit=3)
    self.assertEqual({x[0][0] for x in picked},{"complaint","auction","official_update"})
    big=choose(strata,seed="fixture",limit=60)
    self.assertEqual(len(big),60)
    second=choose(strata,seed="fixture",limit=60,offset=60)
    self.assertFalse({x[1] for x in big}&{x[1] for x in second})
 def test_deterministic(self):
    a={("complaint","unknown","needs_review"):[(f"forum:{i}",1) for i in range(1,10)]}
    b={k:list(reversed(v)) for k,v in a.items()}
    self.assertEqual(choose(a,seed="fixture",limit=5),choose(b,seed="fixture",limit=5))
if __name__=="__main__":unittest.main()
