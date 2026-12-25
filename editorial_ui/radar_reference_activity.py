"""Exact current-reference recurrence within one bounded local sample.

Messages citing one known post/card may be counted together as references,
not merged into a factual event, not independent confirmations or hype score.
No source contents, fuzzy link, profile inference, persistence or network.
"""
from collections import defaultdict
import re
SOURCE=re.compile(r"https://t\.me/([A-Za-z][A-Za-z0-9_]{3,31})/[1-9][0-9]{0,9}")
FORUM=re.compile(r"https://forum\.arizona-rp\.com/threads/([1-9][0-9]{0,19})/post-[1-9][0-9]{0,19}")
OFFICIAL=re.compile(r"https://chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/([0-9]{6,20})-[A-Za-z0-9_-]+")
ELIGIBLE={"same_known_post":(FORUM,"forum:"),"exact_official_card_reference":(OFFICIAL,"official:")}
def activity(rows,now,window,*,limited):
    if type(now) is not int or window not in (900,3600,86400) or type(limited) is not bool or not isinstance(rows,list) or len(rows)>1000:raise ValueError("activity_bounds")
    by=defaultdict(dict);width=window//3
    for row in rows:
        source=SOURCE.fullmatch(row.get("url",""));stamp=row.get("source_date");revision=row.get("revision")
        if not source or type(stamp) is not int or not now-window<stamp<=now or type(revision) is not int or revision<1:continue
        for citation in row.get("citations",[])[:3]:
            relationship=citation.get("relationship");rule=ELIGIBLE.get(relationship)
            if not rule:continue
            target=citation.get("target_url","");m=rule[0].fullmatch(target);key=citation.get("case_key");rev=citation.get("case_revision")
            if not m or key!=rule[1]+m[1] or type(rev) is not int or rev<1 or type(citation.get("case_conflict")) is not bool:continue
            k=(relationship,target,key,rev,citation["case_conflict"])
            by[k][row["url"]]=(source[1].casefold(),stamp,revision)
    groups=[]
    for (relationship,target,key,rev,conflict),members in by.items():
        if len(members)<2:continue
        bins=[0,0,0]
        for _,stamp,_ in members.values():bins[min(2,(stamp-(now-window)-1)//width)]+=1
        ranked=sorted(members.items(),key=lambda x:(-x[1][1],x[0]))
        groups.append(dict(relationship=relationship,target_url=target,case_key=key,case_revision=rev,case_conflict=conflict,
                           message_count=len(members),channel_count=len({m[0] for m in members.values()}),
                           intervals=[dict(start_exclusive=now-window+i*width,end_inclusive=now-window+(i+1)*width,observed_count=bins[i]) for i in range(3)],
                           pointers=[dict(url=url,source_date=v[1],revision=v[2]) for url,v in ranked[:5]],
                           pointers_truncated=len(ranked)>5,independent_confirmation=False,event_merge_allowed=False))
    groups.sort(key=lambda x:(-x["channel_count"],-x["message_count"],x["target_url"],x["case_revision"]))
    return dict(schema="exact_reference_activity.v1",window_seconds=window,repeated_target_count=len(groups),groups=groups[:20],
                group_limit_reached=len(groups)>20,source_sample_limited=limited,sample_complete=False,
                independent_confirmation=False,publication_ready=False)

def case_activity(rows,now,window,*,available,limited):
    """Bounded current exact case-version pointers, not independent evidence.
    One message can cite several known posts in one case; count it once.
    Still no event merge, content agreement, normalized hype or person match.
    """
    if not isinstance(rows,list) or len(rows)>1000 or type(now) is not int or window not in (900,3600,86400) or type(available) is not bool or type(limited) is not bool:raise ValueError("case_activity_bounds")
    by=defaultdict(dict)
    for row in rows:
        source=SOURCE.fullmatch(row.get("url",""));stamp=row.get("source_date");revision=row.get("revision");fingerprint=row.get("hash")
        if not source or type(stamp) is not int or not now-window<stamp<=now or type(revision) is not int or revision<1 or row.get("comparison_exclusion") is not None or not isinstance(fingerprint,str) or not re.fullmatch(r"[a-f0-9]{64}",fingerprint):continue
        for citation in row.get("citations",[])[:3]:
            relationship=citation.get("relationship");rule=ELIGIBLE.get(relationship)
            if not rule:continue
            u=citation.get("target_url","");m=rule[0].fullmatch(u);key=citation.get("case_key");rev=citation.get("case_revision")
            if not m or key!=rule[1]+m[1] or type(rev) is not int or rev<1 or type(citation.get("case_conflict")) is not bool:continue
            k=(key,rev,citation["case_conflict"])
            item=by[k].setdefault(row["url"],dict(channel=source[1].casefold(),source_date=stamp,source_revision=revision,hash=fingerprint,targets=set()))
            item["targets"].add((u,relationship))
    groups=[]
    for (key,rev,conflict),members in by.items():
        targets=sorted({u for v in members.values() for u,_ in v["targets"]})
        # Select one dated citing-message pointer per case, independent of volume.
        reps=sorted(((v["source_date"],url,v["source_revision"],u,relationship) for url,v in members.items() for u,relationship in v["targets"]),key=lambda x:(-x[0],x[1],x[3]))
        representative=[dict(source_date=t,source_url=u,source_revision=r,target_url=target,relationship=rel) for t,u,r,target,rel in reps[:3]]
        groups.append(dict(case_key=key,case_revision=rev,case_conflict=conflict,message_count=len(members),
                           channel_count=len({v["channel"] for v in members.values()}),distinct_exact_text_count=len({v["hash"] for v in members.values()}),
                           target_count=len(targets),target_urls=targets[:8],target_urls_limited=len(targets)>8,
                           last_source_date=max(v["source_date"] for v in members.values()),representatives=representative,
                           independent_confirmation=False,publication_ready=False))
    groups.sort(key=lambda x:(-x["last_source_date"],x["case_key"],x["case_revision"]))
    return dict(schema="exact_case_reference_activity.v1",window_seconds=window,available=available,
                case_count=len(groups) if available else None,rows=groups[:80] if available else [],
                source_sample_limited=limited,group_limit_reached=len(groups)>80,sample_complete=False,
                independent_confirmation=False,hype_score=None,publication_ready=False)
