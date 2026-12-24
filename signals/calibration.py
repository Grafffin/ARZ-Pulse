"""A2: age-matched within-source engagement, independent of claim verification."""
from collections import Counter, defaultdict
from statistics import median
from bisect import bisect_left, bisect_right
from .aggregate import (MAX_SIGNALS, MAX_ENGAGEMENT, MAX_TIME, METRICS, choose_revisions,
                        revision_key, valid_engagement, valid_member, integer)

BUCKETS=(900,3600,10800,21600,43200,86400)
BASELINE_DAYS=28
MIN_SAMPLES=5

def _bucket(age):
    if age<0:return None
    return next((i for i,end in enumerate(BUCKETS) if age<=end),None)

def _member_ref(key):
    return dict(zip(("source_id","message_id","revision"),key))

def _count(value):
    if integer(value,0,10**12):return value
    if isinstance(value,str) and value.isascii() and value.isdigit() and len(value)<=13:
        n=int(value)
        if 0<=n<=10**12:return n
    return None

def youtube_snapshot(member,observed_at,statistics,*,public_source,exact_revision):
    """Parse only aggregate metrics supplied by an already authorized API response.

    Not a request and not proof of current public access. Caller binds native
    video ID, source/channel, current revision and public status before calling.
    Like counts are one reaction type; no cross-platform metric equivalence.
    """
    if public_source is not True or exact_revision is not True:return None
    if not isinstance(statistics,dict):statistics={}
    return _make_snapshot(member,observed_at,_count(statistics.get("viewCount")),
                          _count(statistics.get("likeCount")),_count(statistics.get("commentCount")))

def telegram_snapshot(member,observed_at,*,public_source,exact_revision,views=None,reaction_counts=None,
                      reactions_complete=False,comment_count=None,comments_observed=False):
    """Counts only; caller must attest aggregate reaction list completeness.

    Missing list is unknown, a complete empty list is explicit zero. Reply
    totals not known to be channel comments are not treated as comment counts.
    """
    if public_source is not True or exact_revision is not True:return None
    reactions=None
    if reactions_complete is True and isinstance(reaction_counts,(tuple,list)) and len(reaction_counts)<=200:
        values=[_count(x) for x in reaction_counts]
        if all(v is not None for v in values):reactions=_count(sum(values))
    return _make_snapshot(member,observed_at,_count(views),reactions,_count(comment_count) if comments_observed is True else None)

def _make_snapshot(member,observed_at,views,reactions,comments):
    result=dict(schema_version="signal.engagement.v1",member=member,observed_at=observed_at,
                views=views,reactions=reactions,comments=comments)
    if not valid_engagement(result):raise ValueError("invalid_snapshot_binding")
    return result

def calibrate(signal_rows,engagement_rows,*,now,min_samples=MIN_SAMPLES):
    """Target: posts published during last day; baseline: previous 28d.

    Same exact source, age bucket and metric; only current nondeleted revision.
    At most one nonconflicting latest measurement per post/age bucket, including
    unknown metrics; one same text hash per source/bucket in historical baseline.
    Output percentiles, not cross-channel raw sums or news-worthiness confidence.
    """
    if not integer(now,1,MAX_TIME) or not integer(min_samples,MIN_SAMPLES,100):raise ValueError("invalid_calibration_config")
    if not isinstance(signal_rows,(list,tuple)) or not isinstance(engagement_rows,(list,tuple)) or len(signal_rows)>MAX_SIGNALS or len(engagement_rows)>MAX_ENGAGEMENT:
        raise ValueError("input_bound")
    diag=Counter()
    current={revision_key(s):s for s in choose_revisions(signal_rows,now,diag)}
    samples={}
    for row in engagement_rows:
        if not valid_engagement(row):diag["invalid_engagement"]+=1;continue
        key=revision_key(row["member"]);s=current.get(key);obs=row["observed_at"]
        if not s or s["published_at"] is None or not s["observed_at"]<=obs<=now:
            diag["unbound_or_ineligible_engagement"]+=1;continue
        age=obs-s["published_at"];bucket=_bucket(age)
        if bucket is None:diag["outside_age_bucket"]+=1;continue
        slot=(key,bucket);previous=samples.get(slot)
        if previous is None or obs>previous[0]:samples[slot]=(obs,row,False)
        elif obs==previous[0] and row!=previous[1]:
            samples[slot]=(obs,previous[1],True)
    baselines=defaultdict(list);recent={}
    # Historical copies are de-weighted within one source & age bucket.
    seen_hashes=set()
    for (key,bucket),(obs,row,conflict) in sorted(samples.items(),key=lambda p:(-current[p[0][0]]["published_at"],p[0])):
        s=current[key];pub=s["published_at"]
        if now-86400<pub<=now:
            prev=recent.get(key)
            if prev is None or obs>prev[0]:recent[key]=(obs,bucket,row,conflict)
            continue
        if conflict:diag["conflicting_measurements"]+=1;continue
        if not now-BASELINE_DAYS*86400<=pub<=now-86400:continue
        h=s["text_hash"]
        hk=(s["source_id"],bucket,h)
        if h is not None and hk in seen_hashes:diag["baseline_copy_rows"]+=1;continue
        if h is not None:seen_hashes.add(hk)
        for metric in METRICS:
            if row[metric] is not None:baselines[(s["source_id"],bucket,metric)].append(row[metric])
    for values in baselines.values():values.sort()
    members=[]
    for key,s in sorted(current.items()):
        pub=s["published_at"]
        if pub is None or not now-86400<pub<=now:continue
        sample=recent.get(key)
        metrics={}
        scores=[]
        for metric in METRICS:
            bucket=sample[1] if sample else None
            value=sample[2][metric] if sample and not sample[3] else None
            baseline=baselines.get((s["source_id"],bucket,metric),[])
            result=dict(value=value,baseline_n=len(baseline),median=None,percentile=None,ratio=None,reason="unknown_metric" if value is None else "insufficient_baseline")
            if value is not None and len(baseline)>=min_samples:
                mid=median(baseline)
                # Midrank measures relative interest, never certainty.
                rank=(bisect_left(baseline,value)+bisect_right(baseline,value))/(2*len(baseline))
                result.update(median=mid,percentile=round(100*rank,2),ratio=round(value/mid,4) if mid>0 else None,reason="calibrated")
                scores.append(result["percentile"])
            metrics[metric]=result
        members.append(dict(member=_member_ref(key),measurement_age_seconds=sample[0]-pub if sample else None,
                            measurement_observed_at=sample[0] if sample else None,age_bucket=bucket,metrics=metrics,
                            engagement_percentile=round(median(scores),2) if scores else None,calibrated_metrics=len(scores),
                            sample_conflict=bool(sample and sample[3]),confidence_score=None,publication_ready=False))
    return dict(method="within_source_age_percentile_v1",as_of=now,baseline_days=BASELINE_DAYS,
                min_samples=min_samples,members=members,diagnostics=dict(diag),sample_complete=False,
                confidence_score=None,publication_ready=False)
