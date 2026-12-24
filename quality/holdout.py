"""P08 synthetic holdout packaging. Labels are authored before predictions.

The exported algorithm input contains observations only. Reviewer label and
origin partitions are separate outputs. No provider requests or model calls.
Real Q2 data needs separate approval and independent labelling.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter

ID=re.compile(r"[a-z][a-z0-9_.:-]{2,95}")
INPUT_FIELDS={"item_id","observed_at","platform","source_id","server","source_ref","text"}
LABEL_FIELDS={"item_id","true_event","newsworthy","usable","origin_group","split"}
PLATFORMS={"forum","official","social","video","market","collector"}
MAX_ITEMS=200


def _id(value):
    return isinstance(value,str) and bool(ID.fullmatch(value))


def _digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def prepare(inputs,labels,*,cutoff):
    if (type(cutoff) is not int or not 0<cutoff<4102444800 or
            not isinstance(inputs,list) or not isinstance(labels,list) or
            not 1<=len(inputs)==len(labels)<=MAX_ITEMS):
        raise ValueError("invalid_fixture")
    observations={}
    for x in inputs:
        if (not isinstance(x,dict) or set(x)!=INPUT_FIELDS or not _id(x["item_id"]) or x["item_id"] in observations
                or type(x["observed_at"]) is not int or not 0<x["observed_at"]<4102444800
                or x["platform"] not in PLATFORMS or not _id(x["source_id"]) or
                x["server"] is not None and not _id(x["server"]) or not _id(x["source_ref"])
                or not isinstance(x["text"],str) or not 1<=len(x["text"])<=1500):
            raise ValueError("invalid_observation")
        # This is explicitly a synthetic contract. No public links, profiles,
        # actual provider access or competitor-derived content.
        if not x["source_id"].startswith("fixture:") or not x["source_ref"].startswith("fixture:"):
            raise ValueError("synthetic_fixture_required")
        observations[x["item_id"]]=dict(x)
    gold={}
    groups={"event":{},"origin":{}}
    for label in labels:
        if (not isinstance(label,dict) or set(label)!=LABEL_FIELDS or label["item_id"] not in observations
                or label["item_id"] in gold or label["split"] not in ("train","holdout")
                or label["true_event"] is not None and not _id(label["true_event"])
                or label["origin_group"] is not None and not _id(label["origin_group"])
                or any(label[k] is not None and type(label[k]) is not bool for k in ("newsworthy","usable"))):
            raise ValueError("invalid_label")
        stamp=observations[label["item_id"]]["observed_at"]
        if label["split"] != ("train" if stamp<cutoff else "holdout"):
            raise ValueError("time_split_leakage")
        for group,key in (("event","true_event"),("origin","origin_group")):
            ident=label[key]
            if ident is not None:
                prior=groups[group].setdefault(ident,label["split"])
                if prior!=label["split"]:
                    raise ValueError(group+"_split_leakage")
        gold[label["item_id"]]=dict(label)
    if set(gold)!=set(observations):
        raise ValueError("label_coverage")
    packages={}
    for split in ("train","holdout"):
        ids=sorted((i for i in gold if gold[i]["split"]==split),key=lambda i:(observations[i]["observed_at"],i))
        if not ids:raise ValueError("empty_split")
        # The evaluation contract is exactly the existing Q2 rubric's fields.
        truth=[{k:gold[i][k] for k in ("item_id","true_event","newsworthy","usable")} for i in ids]
        origins=[{"item_id":i,"origin_group":gold[i]["origin_group"]} for i in ids]
        pack={"method":"p08_blind_input_v1","synthetic":True,"split":split,"observations":[observations[i] for i in ids],"publication_ready":False}
        secret={"method":"p08_labels_v1","synthetic":True,"split":split,"labels":truth,"origin_groups":origins}
        manifest={"method":"p08_label_commitment_v1","split":split,"input_sha256":_digest(pack),"labels_sha256":_digest(secret),"item_count":len(ids)}
        packages[split]=(pack,secret,manifest)
    return packages


def coverage(secret):
    labels=secret["labels"]
    g=Counter(x["true_event"] for x in labels if x["true_event"] is not None)
    pairs=sum(n*(n-1)//2 for n in g.values())
    total=sum(g.values())
    return dict(items=len(labels),known_events=len(g),positive_pairs=pairs,
                negative_pairs=total*(total-1)//2-pairs,unknown_events=len(labels)-total,
                not_newsworthy=sum(x["newsworthy"] is False for x in labels),
                origin_groups=len({x["origin_group"] for x in secret["origin_groups"] if x["origin_group"] is not None}))


def main():
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs",required=True,type=Path)
    p.add_argument("--labels",required=True,type=Path)
    p.add_argument("--cutoff",required=True,type=int)
    p.add_argument("--output-dir",required=True,type=Path)
    a=p.parse_args()
    packages=prepare(json.loads(a.inputs.read_text(encoding="utf-8")),
                     json.loads(a.labels.read_text(encoding="utf-8")),cutoff=a.cutoff)
    # A fresh directory avoids silently overwriting locked evaluation labels.
    a.output_dir.mkdir(parents=False,exist_ok=False)
    summary={}
    for split,(blind,truth,manifest) in packages.items():
        for suffix,doc in (("input",blind),("reviewer-labels",truth),("manifest",manifest)):
            (a.output_dir/f"{split}-{suffix}.json").write_text(json.dumps(doc,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        summary[split]=dict(manifest=manifest,coverage=coverage(truth))
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
