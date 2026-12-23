import unittest
import numpy as np
from semantic_review import windows, rank, normalize, QUERIES, NEGATIVE

def block(text,start):
    return [{"start":start+i*.4,"end":start+i*.4+.3,"word":w,"probability":.95} for i,w in enumerate(text.split())]

class SemanticTests(unittest.TestCase):
    def test_long_gap_separates(self):
        w=block("один два три четыре пять шесть семь восемь девять десять одиннадцать",0)
        z=windows(w+block("один два три четыре пять шесть семь восемь девять десять одиннадцать",20))
        self.assertEqual(len(z),2)
        self.assertLess(z[0][-1]["end"],z[1][0]["start"])
    def test_negative_not_returned(self):
        dim=len(QUERIES)+len(NEGATIVE)
        def encoder(texts):
            if texts[0].startswith("query:"):return np.eye(dim)
            result=[]
            for t in texts:
                v=np.zeros(dim);v[0 if "событие" in t else len(QUERIES)]=1
                result.append(v)
            return result
        w=block("важное событие один два три четыре пять шесть семь восемь девять десять",0)
        w+=block("подпишись один два три четыре пять шесть семь восемь девять десять",20)
        found=rank(w,encoder)
        self.assertEqual(len(found),1)
        self.assertEqual(found[0]["status"],"requires_review")
        self.assertNotIn("context",found[0])
    def test_auction_requires_spoken_cue(self):
        dim=len(QUERIES)+len(NEGATIVE)
        def enc(texts):
            if texts[0].startswith("query:"):return np.eye(dim)
            v=np.zeros(dim);v[1]=1;v[2]=.8
            return np.tile(v,(len(texts),1))
        w=block("цены выросли один два три четыре пять шесть семь восемь девять десять",0)
        z=block("аукцион закончился один два три четыре пять шесть семь восемь девять десять",20)
        hits=rank(w+z,enc)
        self.assertEqual({x["start"]:x["topic"] for x in hits},{0:"экономика",20:"аукцион"})
    def test_invalid_vectors(self):
        for v in [[[0,0]],[[1,float("nan")]], [1,2]]:
            with self.assertRaises(ValueError):normalize(v)
    def test_empty(self):
        self.assertEqual(rank([],lambda _:1/0),[])
    def test_overlapping_windows_dedup(self):
        dim=len(QUERIES)+len(NEGATIVE)
        def enc(texts):
            if texts[0].startswith("query:"):return np.eye(dim)
            return np.tile(np.eye(dim)[0],(len(texts),1))
        w=block("слово "*300,0)
        hits=rank(w,enc)
        self.assertGreater(len(hits),1)
        for i,a in enumerate(hits):
            for b in hits[:i]:
                self.assertLessEqual(max(0,min(a["end"],b["end"])-max(a["start"],b["start"])),.5*min(a["end"]-a["start"],b["end"]-b["start"]))
if __name__=="__main__":unittest.main()
