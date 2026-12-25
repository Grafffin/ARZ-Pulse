"""Bounded read-only worklist of exact pointers without corresponding evidence.
A target is a lookup hint, not an event, related person, or verified source.
No network, queue writes or automatic publication. Unavailable, excluded and
lookup-limit cases are not misrepresented as missing primary materials.
"""
from collections import defaultdict,Counter
import re
from .radar_reference_activity import SOURCE
TARGET=re.compile(r"https://(?:forum\.arizona-rp\.com/(?:threads/[1-9][0-9]{0,19}/(?:post-[1-9][0-9]{0,19})?|posts/[1-9][0-9]{0,19}/)|chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+|t\.me/arizona_rpcom/[1-9][0-9]{0,9})")
REASONS={"local_case_absent","post_thread_unknown","post_not_in_current_evidence","article_url_not_in_current_evidence","official_post_body_unchecked"}
IGNORED={"current_case_unavailable","lookup_limit","post_lookup_unavailable"}

def missing_refs(rows,now,window,*,limited):
    if not isinstance(rows,list) or len(rows)>1000 or type(now) is not int or window not in (900,3600,86400) or type(limited) is not bool:raise ValueError("missing_refs_bounds")
    by=defaultdict(dict);ignored=Counter()
    for row in rows:
        source=row.get("url","");m=SOURCE.fullmatch(source);stamp=row.get("source_date");revision=row.get("revision")
        if not m or type(stamp) is not int or not now-window<stamp<=now or type(revision) is not int or not 1<=revision<=2**31-1:continue
        for ref in row.get("citations",[])[:3]:
            url=ref.get("target_url","");reason=ref.get("resolution")
            if not isinstance(url,str) or not TARGET.fullmatch(url):continue
            if reason in IGNORED:ignored[reason]+=1;continue
            if reason not in REASONS or source==url:continue
            by[(url,reason)][source]=(m[1].casefold(),stamp,revision)
    groups=[]
    for (url,reason),members in by.items():
        ranked=sorted(members.items(),key=lambda x:(-x[1][1],x[0]))
        groups.append(dict(target_url=url,reason=reason,message_count=len(members),channel_count=len({m[0] for m in members.values()}),
                           last_observed=max(m[1] for m in members.values()),pointers=[dict(url=u,source_date=v[1],revision=v[2]) for u,v in ranked[:5]],
                           pointers_truncated=len(ranked)>5,case_created=False,external_execution_allowed=False,event_merge_allowed=False,independent_confirmation=False))
    groups.sort(key=lambda x:(-x["channel_count"],-x["message_count"],-x["last_observed"],x["target_url"],x["reason"]))
    return dict(schema="missing_exact_reference_worklist.v1",window_seconds=window,target_count=len(groups),rows=groups[:20],display_limited=len(groups)>20,source_sample_limited=limited,
                skipped=dict(sorted(ignored.items())),sample_complete=False,external_calls=0,publication_ready=False)
