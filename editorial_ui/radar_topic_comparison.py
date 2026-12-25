"""Two adjacent creation-time windows of the CURRENT retained observations.
Not a reconstructed historic snapshot. Late-edited/deleted content is withheld.
No growth/ratio claim when local comparison conditions aren't met.
"""
from .radar_topic_activity import TOPICS,topic_activity

def window_summary(records,end,window,meta):
    valid=[r for r in records if r.get("comparison_exclusion") is None]
    topics=topic_activity(valid,end,window,available=True,limited=meta["limited"])
    by={}
    for row in topics["rows"]:
        by[row["topic"]]={k:row[k] for k in ("messages","channels","distinct_exact_texts","short_messages","with_exact_link","exact_copy_excess")}
    return dict(start_exclusive=end-window,end_inclusive=end,inspected=meta["inspected"],valid_texts=meta["valid_texts"],
                topic_messages=len(valid),limited=meta["limited"],temporal_exclusions=meta["temporal_exclusions"],
                content_gaps=meta["content_gaps"],topics=by)

def compare_windows(current,previous,health,*,available,window,now,selection_limited):
    if type(available) is not bool or type(selection_limited) is not bool or type(now) is not int or window not in (900,3600,86400):raise ValueError("topic_comparison_bounds")
    reasons=[]
    if not available:reasons.append("no_current_public_sources")
    else:
        if selection_limited or health["registry_scan_limited"]:reasons.append("source_selection_limited")
        if not health["all_fresh_recorded_success"]:reasons.append("collector_freshness_incomplete")
        for label,row in (("current",current),("previous",previous)):
            if row["limited"]:reasons.append(label+"_sample_limited")
            if not row["valid_texts"]:reasons.append(label+"_no_valid_observations")
            if row["temporal_exclusions"] or row["content_gaps"]:reasons.append(label+"_observation_gaps")
    comparable=available and not reasons
    result=[]
    if available:
        empty=dict(messages=0,channels=0,distinct_exact_texts=0,short_messages=0,with_exact_link=0,exact_copy_excess=0)
        for topic in sorted(set(current["topics"])|set(previous["topics"])):
            if topic not in TOPICS:continue
            a=current["topics"].get(topic,empty);b=previous["topics"].get(topic,empty)
            result.append(dict(topic=topic,current=a,previous=b,delta_observed_messages=a["messages"]-b["messages"] if comparable else None))
        result.sort(key=lambda x:(-x["current"]["messages"],-x["previous"]["messages"],x["topic"]))
    return dict(schema="retained_topic_comparison.v1",window_seconds=window,available=available,local_count_difference_available=comparable,
                reasons=reasons,current={k:v for k,v in current.items() if k!="topics"} if available else None,
                previous={k:v for k,v in previous.items() if k!="topics"} if available else None,rows=result,
                same_current_peer_selection=True,historical_snapshot_reconstructed=False,continuous_coverage_proven=False,
                growth_rate=None,real_event_count=None,publication_ready=False)
