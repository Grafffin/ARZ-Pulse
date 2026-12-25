"""Validate exact native source metadata for an attributed linked public report."""
import datetime as dt,re
from .observed import _fact,_digest,TG
from .dependencies import TOKEN
from .reward_report_review import PUBLIC_TG

class LinkedReportFacts:
    def __init__(self,source,now):
        self.source=source;self.now=now;self.seen_urls=set();self.seen_tokens=set();self.facts=[]
    def add(self,r,section,text):
        source=self.source;now=self.now
        url,token,rev,ts,edit=(r[k] for k in ("url","source_token","revision","source_date","edit_date"))
        cls,scope=r["source_class"],r["source_scope"]
        if not isinstance(url,str) or not PUBLIC_TG.fullmatch(url) or url==source["url"] or int(url.rsplit("/",1)[1])>2**31-1 or not isinstance(scope,str) or not re.fullmatch(r"[a-f0-9]{32}",scope):raise ValueError("invalid_linked_report_source")
        if cls=="official_peer":
            if not TG.fullmatch(url) or scope!=source["native_scope"] or not int(source["url"].rsplit("/",1)[1])<int(url.rsplit("/",1)[1]):raise ValueError("invalid_linked_report_native_order")
        elif cls=="public_channel_report":
            if TG.fullmatch(url) or scope==source["native_scope"]:raise ValueError("invalid_linked_report_public_scope")
        else:raise ValueError("invalid_linked_report_source_class")
        if (not isinstance(token,str) or not TOKEN.fullmatch(token) or token==source["source_token"] or type(rev) is not int or not 1<=rev<=2**31-1
            or type(ts) is not int or not source["source_date"]<ts<=now or edit is not None and (type(edit) is not int or not ts<=edit<=now) or rev>1 and edit is None
            or type(r["target_revision"]) is not int or r["target_revision"]!=source["revision"] or r["target_source_token"]!=source["source_token"]
            or url in self.seen_urls or token in self.seen_tokens):raise ValueError("unbound_linked_report_source")
        self.seen_urls.add(url);self.seen_tokens.add(token)
        ref=_digest([source["source_token"],r,section])[:24];date=dt.datetime.fromtimestamp(ts,dt.timezone.utc).isoformat()
        self.facts.append(_fact(ref,section,text,url,token,date,"source_post_date"));return ref
