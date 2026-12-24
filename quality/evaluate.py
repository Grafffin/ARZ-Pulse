"""Q2 held-out rubric. Anonymous case/object IDs only; not a publication gate."""
from collections import Counter
from itertools import combinations
import re

MAX_ITEMS=1000
ID=re.compile(r"[a-z][a-z0-9_.:-]{2,95}")

def _id(x):return isinstance(x,str) and ID.fullmatch(x) is not None
def _bool(x):return type(x) is bool
def _rate(n,d):return round(n/d,6) if d else None

def evaluate(labels,predictions,*,dataset_kind,held_out,window_days=7):
    """Each label: item_id, true_event (null unknown), newsworthy (bool/null),
    usable (bool/null). Each prediction: item_id, predicted_event (null
    abstain), selected (bool), rank (positive unique or null), errors (list
    of independently adjudicated critical categories). No names or text.

    A real dataset designation is caller asserted; code cannot certify it.
    Ranking and grouping evaluated separately. Unknowns never counted as
    correct; incomplete coverage prevents passing thresholds.
    """
    if dataset_kind not in ("synthetic","authorized_game_source_holdout") or not _bool(held_out) or window_days!=7:
        raise ValueError("invalid_dataset")
    if not isinstance(labels,list) or not isinstance(predictions,list) or not 0<len(labels)<=MAX_ITEMS or len(predictions)>MAX_ITEMS:
        raise ValueError("input_bound")
    gold={};pred={};ranks=set()
    for x in labels:
        if not isinstance(x,dict) or set(x)!={"item_id","true_event","newsworthy","usable"} or not _id(x["item_id"]) or x["item_id"] in gold:
            raise ValueError("invalid_label")
        if x["true_event"] is not None and not _id(x["true_event"]):raise ValueError("invalid_event_label")
        if any(x[k] is not None and not _bool(x[k]) for k in ("newsworthy","usable")):raise ValueError("invalid_label_state")
        gold[x["item_id"]]=x
    critical={"wrong_server","wrong_time","wrong_amount","wrong_currency","wrong_actor_or_authority",
              "allegation_as_fact","stale_source","unsupported_merge","fabricated_claim","privacy_scope","other_critical"}
    for x in predictions:
        if not isinstance(x,dict) or set(x)!={"item_id","predicted_event","selected","rank","errors"} or not _id(x["item_id"]) or x["item_id"] in pred or x["item_id"] not in gold:
            raise ValueError("invalid_prediction")
        if x["predicted_event"] is not None and not _id(x["predicted_event"]):raise ValueError("invalid_predicted_event")
        if not _bool(x["selected"]) or not isinstance(x["errors"],list) or len(x["errors"])>len(critical) or not all(isinstance(q,str) and q in critical for q in x["errors"]) or len(set(x["errors"]))!=len(x["errors"]):
            raise ValueError("invalid_prediction_fields")
        rank=x["rank"]
        if (x["selected"] and (type(rank) is not int or not 1<=rank<=MAX_ITEMS or rank in ranks)) or (not x["selected"] and rank is not None):
            raise ValueError("invalid_rank")
        if rank is not None:ranks.add(rank)
        pred[x["item_id"]]=x
    if ranks!=set(range(1,len(ranks)+1)):raise ValueError("rank_gap")
    relevant={x["true_event"] for x in gold.values() if x["newsworthy"] is True and x["true_event"] is not None}
    selected={k for k,x in pred.items() if x["selected"]}
    selected_events={gold[k]["true_event"] for k in selected if gold[k]["true_event"] is not None}
    tp=len(relevant&selected_events)
    annotated_pairs=predicted_pairs=correct_pairs=0
    known=[k for k,x in gold.items() if x["true_event"] is not None]
    for a,b in combinations(known,2):
        same=gold[a]["true_event"]==gold[b]["true_event"]
        pa=pred.get(a,{}).get("predicted_event");pb=pred.get(b,{}).get("predicted_event")
        joined=pa is not None and pa==pb
        annotated_pairs+=same;predicted_pairs+=joined;correct_pairs+=same and joined
    # Predictions involving a member without an event label stay unscored,
    # but their presence prevents claiming complete precision.
    unknown_merge=sum(1 for k,x in pred.items() if x["predicted_event"] is not None and gold[k]["true_event"] is None)
    top=sorted((x for x in pred.values() if x["selected"]),key=lambda x:x["rank"])[:10]
    top_usable=0;seen_true=set();seen_predicted=set();duplicate_top=0
    for x in top:
        truth=gold[x["item_id"]]["true_event"];group=x["predicted_event"]
        if truth in seen_true or (group is not None and group in seen_predicted):
            duplicate_top+=1;continue
        if truth is not None:seen_true.add(truth)
        if group is not None:seen_predicted.add(group)
        if truth is not None and gold[x["item_id"]]["usable"] is True and not x["errors"]:top_usable+=1
    top_unknown=sum(gold[x["item_id"]]["usable"] is None for x in top)
    errors=Counter(e for x in pred.values() for e in x["errors"])
    recall=_rate(tp,len(relevant));precision=_rate(correct_pairs,predicted_pairs);pair_recall=_rate(correct_pairs,annotated_pairs)
    enough=(len(relevant)>=10 and len(top)==10 and annotated_pairs>=10 and predicted_pairs>=10)
    complete=(len(pred)==len(gold) and all(x["newsworthy"] is not None and x["usable"] is not None and x["true_event"] is not None for x in gold.values()))
    numerical_pass=bool(held_out and enough and complete and not errors and not duplicate_top and recall is not None and recall>=0.8 and precision is not None and precision>=0.98 and top_usable>=7 and pair_recall is not None and pair_recall>=0.8)
    return dict(method="q2_heldout_rubric_v1",dataset_kind=dataset_kind,held_out_asserted=held_out,window_days=7,
                dataset_authenticity_verified=False,items=len(gold),predicted_items=len(pred),relevant=len(relevant),selected=len(selected),
                recall=recall,selected_precision=_rate(tp,len(selected)),pair_precision=precision,pair_recall=pair_recall,
                correct_pairs=correct_pairs,predicted_pairs=predicted_pairs,true_pairs=annotated_pairs,unscored_merged_items=unknown_merge,
                top_count=len(top),top_usable=top_usable,top_unknown=top_unknown,duplicate_top_events=duplicate_top,critical_errors=dict(errors),enough_samples=enough,
                complete_labels_and_predictions=complete,numerical_thresholds_pass=numerical_pass,
                requires_independent_dataset_review=True,production_ready=False,publication_ready=False)
