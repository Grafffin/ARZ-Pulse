"""Limited read-only follow-up on an exact application-form pointer.

The forum listing can establish that a matching URL was retained for a
configured server. It cannot establish that the thread is an actual form.
"""
import re
FORM = re.compile(r"https://forum\.arizona-rp\.com/threads/([1-9][0-9]{0,19})/")


class FormContext:
    def __init__(self, app, c, now, limit=20):
        self.app,self.c,self.now,self.limit=app,c,now,limit
        self.cache={}
        self.limited=False

    def lookup(self,url,server):
        result={"url":url,"local_state":"not_observed","source_revision":None,
                "same_configured_server":None,"form_verified":False}
        m=FORM.fullmatch(url)
        if not m:return dict(result,local_state="unsupported_pointer")
        # Cache by both server and native URL. No linking from text/name.
        key=(url,server)
        if key in self.cache:return self.cache[key]
        if len(self.cache)>=self.limit:
            self.limited=True
            return dict(result,local_state="lookup_limit")
        rows=self.c.execute("""SELECT e.provider,e.revision,e.last_seen,r.source_id,r.last_seen
          FROM external_entries e JOIN external_refs r ON r.provider=e.provider AND r.remote_id=e.remote_id
          JOIN external_sources s ON s.id=r.source_id AND s.enabled=1 AND s.provider=e.provider
          WHERE e.remote_id=? AND e.url=? AND e.provider IN ('forum_thread','forum_candidate')
          ORDER BY e.provider,r.source_id LIMIT 21""",(m[1],url)).fetchall()
        if len(rows)>20:
            self.limited=True
            result["local_state"]="lookup_limit"
        elif rows:
            scoped={}
            unknown=False
            for provider,rev,seen,sid,ref_seen in rows:
                cfg=self.app.EXT_FORUM_CONFIG.get(sid,{})
                if not cfg.get("server") or cfg.get("kind") not in ("complaint","auction","start","result"):
                    unknown=True
                    continue
                observations=scoped.setdefault((provider,rev,cfg["server"]),[])
                if type(seen) is int and type(ref_seen) is int and 0<seen<=self.now and 0<ref_seen<=self.now:
                    observations.append(min(seen,ref_seen))
            if not scoped:
                result["local_state"]="scope_unknown"
            elif unknown or len(scoped)!=1:
                result["local_state"]="ambiguous_local_listing"
            else:
                (p,rev,observed_server),observations=next(iter(scoped.items()))
                seen=max(observations,default=0)
                if observed_server!=server:
                    result.update(local_state="different_server",same_configured_server=False)
                elif type(rev) is not int or not 1<=rev<=2**31-1 or not self.now-7*86400<=seen<=self.now:
                    result.update(local_state="stale_or_invalid_listing",same_configured_server=True)
                else:
                    # Listing observation is not body, permission, deadline,
                    # form validity, identity or independent verification.
                    result.update(local_state="exact_retained_listing",source_revision=rev,
                                  same_configured_server=True,listing_last_seen=seen)
        self.cache[key]=result
        return result


def build_tasks(row):
    """No executable network tasks, only a bounded manual review worklist."""
    task=[]
    for field in row["needs_verification"]:
        stated=field in row["reported_fields"]
        task.append(dict(operation="verify_"+field,field=field,
                         reason="statement_needs_independent_proof" if stated else "detail_not_stated",
                         status="blocked_external_or_manual",
                         source_url=row["url"],
                         target_url=row.get("form_context",{}).get("url") if field=="application_form" else None,
                         executable=False))
    return task
