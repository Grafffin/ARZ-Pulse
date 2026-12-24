import copy
import json
from pathlib import Path
import unittest

from quality.holdout import prepare,coverage
from quality.evaluate import evaluate

PATH=Path(__file__).resolve().parents[1]/"fixtures"
CUTOFF=1798050000


def load():
    return [json.loads((PATH/name).read_text(encoding="utf-8")) for name in ("holdout_inputs.json","holdout_labels.json")]


class TestHoldout(unittest.TestCase):
    def test_blind_pack_no_labels(self):
        observations,labels=load()
        p=prepare(observations,labels,cutoff=CUTOFF)
        blind,secret,commitment=p["holdout"]
        dump=json.dumps(blind)
        for word in ("true_event","origin_group","newsworthy","usable","predicted_event","rank","forumnick"):
            self.assertNotIn(word,dump)
        self.assertEqual(len(blind["observations"]),10)
        self.assertEqual(len(secret["labels"]),10)
        self.assertEqual(commitment["item_count"],10)
        self.assertEqual(p,prepare(observations[::-1],labels[::-1],cutoff=CUTOFF))

    def test_group_disjoint_and_time(self):
        observations,labels=load()
        bad=copy.deepcopy(labels)
        bad[4]["true_event"]=bad[0]["true_event"]
        with self.assertRaisesRegex(ValueError,"event_split_leakage"):
            prepare(observations,bad,cutoff=CUTOFF)
        bad=copy.deepcopy(labels)
        bad[4]["origin_group"]=bad[0]["origin_group"]
        with self.assertRaisesRegex(ValueError,"origin_split_leakage"):
            prepare(observations,bad,cutoff=CUTOFF)
        bad=copy.deepcopy(labels)
        bad[4]["split"]="train"
        with self.assertRaisesRegex(ValueError,"time_split_leakage"):
            prepare(observations,bad,cutoff=CUTOFF)

    def test_no_predictions_in_input_or_labels(self):
        a,b=load()
        a[0]["score"]=99
        with self.assertRaises(ValueError):prepare(a,b,cutoff=CUTOFF)
        a,b=load()
        b[0]["model_prediction"]="approve"
        with self.assertRaises(ValueError):prepare(a,b,cutoff=CUTOFF)

    def test_negative_pairs_and_unknowns(self):
        a,b=load()
        _,truth,manifest=prepare(a,b,cutoff=CUTOFF)["holdout"]
        c=coverage(truth)
        self.assertEqual(c["positive_pairs"],3)
        self.assertEqual(c["negative_pairs"],33)
        self.assertEqual(c["unknown_events"],1)
        self.assertEqual(c["not_newsworthy"],1)
        self.assertEqual(c["origin_groups"],5)
        # No claims about real quality. Existing rubric accepts only the gold
        # fields, and abstention on all inputs is not a successful evaluation.
        result=evaluate(truth["labels"],[],dataset_kind="synthetic",held_out=True)
        self.assertFalse(result["numerical_thresholds_pass"])
        self.assertFalse(result["production_ready"])

    def test_commitment_changes_with_label(self):
        a,b=load()
        old=prepare(a,b,cutoff=CUTOFF)["holdout"][2]
        b[-1]["newsworthy"]=False
        new=prepare(a,b,cutoff=CUTOFF)["holdout"][2]
        self.assertEqual(old["input_sha256"],new["input_sha256"])
        self.assertNotEqual(old["labels_sha256"],new["labels_sha256"])


if __name__=="__main__":
    unittest.main()
