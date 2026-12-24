import copy
import unittest
from quality.evaluate import evaluate

def fixture():
    labels=[dict(item_id=f"item.{i}",true_event=f"event.{i//3}",newsworthy=i//3<12,usable=i//3<10) for i in range(45)]
    pred=[dict(item_id=x["item_id"],predicted_event=x["true_event"],selected=i%3==0 and i//3<10,rank=i//3+1 if i%3==0 and i//3<10 else None,errors=[]) for i,x in enumerate(labels)]
    return labels,pred

class Quality(unittest.TestCase):
    def go(self,l,p):return evaluate(l,p,dataset_kind="synthetic",held_out=True)
    def test_nominal(self):
        l,p=fixture();r=self.go(l,p)
        self.assertEqual(r["recall"],round(10/12,6));self.assertEqual(r["pair_precision"],1)
        self.assertEqual(r["top_usable"],10);self.assertTrue(r["numerical_thresholds_pass"])
        self.assertFalse(r["production_ready"]);self.assertFalse(r["dataset_authenticity_verified"])
    def test_false_merge(self):
        l,p=fixture();p[3]["predicted_event"]=p[0]["predicted_event"]
        r=self.go(l,p);self.assertLess(r["pair_precision"],0.98);self.assertFalse(r["numerical_thresholds_pass"])
    def test_false_split(self):
        l,p=fixture()
        for x in p:x["predicted_event"]=None
        r=self.go(l,p);self.assertIsNone(r["pair_precision"]);self.assertEqual(r["pair_recall"],0);self.assertFalse(r["numerical_thresholds_pass"])
    def test_one_error_blocks(self):
        l,p=fixture();p[0]["errors"]=["wrong_currency"];r=self.go(l,p)
        self.assertEqual(r["critical_errors"],{"wrong_currency":1});self.assertFalse(r["numerical_thresholds_pass"])
        self.assertEqual(r["top_usable"],9)
    def test_unknown_not_pass(self):
        l,p=fixture();l[0]["true_event"]=None;l[0]["usable"]=None;l[0]["newsworthy"]=None
        r=self.go(l,p);self.assertEqual(r["top_unknown"],1);self.assertEqual(r["unscored_merged_items"],1);self.assertFalse(r["complete_labels_and_predictions"])
    def test_no_sample_inflation(self):
        l,p=fixture();r=self.go(l[:1],p[:1]);self.assertFalse(r["enough_samples"])
        self.assertFalse(r["numerical_thresholds_pass"])
    def test_duplicate_and_bad_rank(self):
        l,p=fixture()
        for bad in (p+[p[0]], [dict(p[0],rank=3)]+p[1:], [dict(p[0],rank=98)]+p[1:], [dict(p[0],errors=["unknown"])]+p[1:]):
            with self.assertRaises(ValueError):self.go(l,bad)
    def test_duplicate_story_cannot_pad_top(self):
        l,p=fixture()
        p[27]["selected"]=False;p[27]["rank"]=None
        p[1]["selected"]=True;p[1]["rank"]=10
        r=self.go(l,p);self.assertEqual(r["duplicate_top_events"],1)
        self.assertFalse(r["numerical_thresholds_pass"])
    def test_not_heldout_cannot_pass(self):
        l,p=fixture();r=evaluate(l,p,dataset_kind="synthetic",held_out=False)
        self.assertFalse(r["numerical_thresholds_pass"])
    def test_missing_prediction_cannot_pass(self):
        l,p=fixture();self.assertFalse(self.go(l,p[:-1])["numerical_thresholds_pass"])

if __name__=="__main__":unittest.main()
