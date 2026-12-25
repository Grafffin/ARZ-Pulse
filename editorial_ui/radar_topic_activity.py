"""Counts by broad topic and current time slice, not grouped events/hype.
Never returns text or digests. Identical texts are copies, not witnesses.
"""
from collections import defaultdict
import re
from .radar_reference_activity import SOURCE
TOPICS=frozenset(("moderation","outage","auction","update","economy","community","source_reference"))
DIGEST=re.compile(r"[a-f0-9]{64}")
def topic_activity(rows,now,window,*,available,limited):
    if not isinstance(rows,list) or len(rows)>1000 or type(now) is not int or window not in (900,3600,86400) or type(available) is not bool or type(limited) is not bool:raise ValueError("topic_activity_bounds")
    width=window//3;by=defaultdict(dict)
    for row in rows:
        url=row.get("url","");m=SOURCE.fullmatch(url);stamp=row.get("source_date");revision=row.get("revision");fingerprint=row.get("hash")
        if not m or type(stamp) is not int or not now-window<stamp<=now or type(revision) is not int or revision<1 or not isinstance(fingerprint,str) or not DIGEST.fullmatch(fingerprint):continue
        for topic in set(row.get("categories",[])) & TOPICS:
            by[topic][url]=(m[1].casefold(),stamp,fingerprint,row.get("short") is True,bool(row.get("citations")))
    result=[]
    for topic,members in by.items():
        bins=[[],[],[]]
        for x in members.values():bins[min(2,(x[1]-(now-window)-1)//width)].append(x)
        def counts(values):
            return dict(messages=len(values),channels=len({x[0] for x in values}),distinct_exact_texts=len({x[2] for x in values}),short_messages=sum(x[3] for x in values),with_exact_link=sum(x[4] for x in values))
        c=counts(list(members.values()))
        result.append(dict(topic=topic,**c,exact_copy_excess=c["messages"]-c["distinct_exact_texts"],
                           intervals=[dict(start_exclusive=now-window+i*width,end_inclusive=now-window+(i+1)*width,**counts(bins[i])) for i in range(3)]))
    result.sort(key=lambda x:(-x["channels"],-x["distinct_exact_texts"],-x["messages"],x["topic"]))
    return dict(schema="observed_topic_activity.v1",window_seconds=window,available=available,rows=result if available else [],
                topic_count=len(result) if available else None,source_sample_limited=limited,sample_complete=False,categories_overlap=True,
                event_count=None,independent_confirmations=None,hype_score=None,publication_ready=False)
