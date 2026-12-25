"""Conservative exact correction statements from a current local official post.

No authority inference, automatic overwrite, cross-provider merge or network.
The index is local to one held query-only snapshot; never cache across requests.
"""
import collections
import hashlib
import re
from cases.brief.dependencies import digest

HEADER=re.compile(r"(?:Исправление к сообщению|Уточнение к публикации): https://t\.me/arizona_rpcom/([1-9][0-9]{0,9})")
MAX_LOOKUPS=12
RETENTION=3*86400


def source_token(peer,mid,ts,rev,edit,body):
    return digest(["official_notice.v1",peer,mid,ts,rev,edit,hashlib.sha256(body.encode()).hexdigest()])


def header_target(body):
    if not isinstance(body,str) or not 1<=len(body)<=16000:return None
    lines=body.strip(" \t\r\n").splitlines()
    m=HEADER.fullmatch(lines[0]) if lines else None
    if not m or int(m[1])>2**31-1:return None
    return int(m[1])


def inspect_correction(app,c,now,peer,mid,ts,rev,body,servers,*,edit=0,old=None):
    """Call only on a validated current source row in the held snapshot."""
    from .official_notice import parse_notice,notice_key
    from cases.brief.official_notice import _read_notice_observation
    old_mid=header_target(body)
    if old_mid is None:return None,"not_correction"
    if old_mid==mid:return None,"invalid_target"
    new=parse_notice("\n".join(body.strip(" \t\r\n").splitlines()[1:]),servers)
    if not new:return None,"current_wording_unsupported"
    old=old if old is not None else _read_notice_observation(app,c,notice_key(peer,old_mid),None,now,peer)
    if not old:return None,"target_unavailable"
    if old_mid>mid or old["source_date"]>=ts:return None,"target_not_earlier"
    p=old["parsed"]
    if (p["rule_id"],p["label"],p["server"])!=(new["rule_id"],new["label"],new["server"]):
        return None,"different_or_unestablished_subject"
    if old["edit_date"] is not None and old["edit_date"]>=ts:return None,"target_edited_after_correction"
    def equivalent(field,a,b):
        if field=="deadline":return a["utc"]==b["utc"]
        return a==b
    fields=[]
    for field in sorted(set(p["reported_fields"])&set(new["reported_fields"])):
        a=p["reported_fields"][field];b=new["reported_fields"][field]
        if equivalent(field,a["value"],b["value"]):continue
        fields.append(dict(field=field,previous_value=a["value"],current_value=b["value"],
                           previous_line=a["line"],current_line=b["line"]+1))
    if not fields:return None,"no_comparable_changed_field"
    return dict(case_key=notice_key(peer,old_mid),rule_id=p["rule_id"],old_url=old["url"],
                old_revision=old["revision"],old_source_date=old["source_date"],
                old_source_token=old["source_token"],
                current_url=f"https://t.me/arizona_rpcom/{mid}",current_revision=rev,current_source_date=ts,
                current_source_token=source_token(peer,mid,ts,rev,edit,body),current_edit_date=edit or None,
                changed_fields=fields,authority_verified=False,correction_verified=False,
                independent_confirmation=False,publication_ready=False,
                old_case_projection_changed=False),"explicit_comparable_correction_statement"


class NoticeCorrectionIndex:
    """One deterministic bounded scan shared by selected notice reads.

    At most 200 retained native messages and 12 comparisons, round-robin
    across exact target IDs. No per-card scan of the same peer. An uninspected
    exact pointer is a blocker for its target, not a verified change.
    """
    def __init__(self,app,c,now):
        from .official_notice import current_source
        from cases.brief.observed import _require_snapshot
        _require_snapshot(c,now)
        self.app,self.c,self.now=app,c,now
        self.peer,self.proof,self.reason=current_source(app,c,now)
        self.data_version=c.execute("PRAGMA data_version").fetchone()[0]
        self.total_changes=c.total_changes
        self.scanned=False
        self.failed=False
        self.scan_limited=False
        self.coverage_floor=None
        self.groups={}
        self.old={}
        self.reviews=collections.defaultdict(list)
        self.unresolved=collections.defaultdict(list)
        self.lookups=0

    def _scan(self):
        from cases.brief.observed import _require_snapshot
        _require_snapshot(self.c,self.now)
        if self.total_changes!=self.c.total_changes or self.data_version!=self.c.execute("PRAGMA data_version").fetchone()[0]:
            raise ValueError("notice_correction_snapshot_changed")
        if self.failed:raise ValueError("notice_correction_snapshot_failed")
        if self.scanned:return
        try:self._build()
        except Exception:
            self.failed=True
            raise
        self.scanned=True

    def _build(self):
        from .official_notice import MAX_SCAN,notice_key,HANDLE
        from cases.brief.official_notice import _read_notice_observation
        if self.reason:return
        # The existing native PK bounds the row read before filtering.
        rows=self.c.execute("""WITH recent AS MATERIALIZED (
            SELECT chat,id,ts,substr(coalesce(text,''),1,16001) AS body
            FROM messages WHERE chat=? ORDER BY id DESC LIMIT ?
          ) SELECT m.id,m.ts,m.body,l.revision,l.deleted,l.edit_ts
            FROM recent m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
            ORDER BY m.id DESC""",(self.peer,MAX_SCAN+1)).fetchall()
        self.scan_limited=len(rows)>MAX_SCAN
        self.coverage_floor=rows[MAX_SCAN-1][0] if self.scan_limited else None
        groups=collections.defaultdict(list)
        for mid,ts,body,rev,deleted,edit in rows[:MAX_SCAN]:
            if (type(mid) is not int or not 1<=mid<=2**31-1 or type(ts) is not int
                or not self.now-RETENTION<ts<=self.now or type(rev) is not int or not 1<=rev<=2**31-1
                or type(deleted) is not int or deleted!=0 or type(edit) is not int
                or not 0<=edit<=self.now or edit and edit<ts or rev>1 and not edit):continue
            target=header_target(body)
            if target is None or target>=mid:continue
            url=f"https://t.me/{HANDLE}/{mid}"
            if self.app.editorial_tg_url(url)!=(HANDLE,mid):continue
            groups[notice_key(self.peer,target)].append((mid,ts,body,rev,edit))
        self.groups=dict(groups)
        servers={r["server"] for r in self.app.EXT_FORUM_CONFIG.values() if isinstance(r,dict) and isinstance(r.get("server"),str)}
        # One per target first; repeated copies cannot exhaust all slots
        # before another target has its first opportunity.
        pending=[(key,collections.deque(group)) for key,group in self.groups.items()]
        while pending and self.lookups<MAX_LOOKUPS:
            later=[]
            for key,group in pending:
                if self.lookups>=MAX_LOOKUPS:
                    later.append((key,group));continue
                mid,ts,body,rev,edit=group.popleft()
                if group:later.append((key,group))
                self.lookups+=1
                if key not in self.old:
                    self.old[key]=_read_notice_observation(self.app,self.c,key,None,self.now,self.peer)
                old=self.old[key]
                if not old or old["source_date"]>=ts:continue
                item,why=inspect_correction(self.app,self.c,self.now,self.peer,mid,ts,rev,body,servers,edit=edit,old=old)
                if item:self.reviews[key].append(item)
                elif why in ("current_wording_unsupported","target_edited_after_correction"):
                    self.unresolved[key].append(self._pointer(mid,ts,rev,edit,body,why))
            pending=later
        # At most one explicit uninspected pointer per target. The target's
        # draft will be held, even when other comparable rows were found.
        for key,group in pending:
            mid,ts,body,rev,edit=group[0]
            self.unresolved[key].append(self._pointer(mid,ts,rev,edit,body,"correction_lookup_limited"))

    def _pointer(self,mid,ts,rev,edit,body,reason):
        return dict(current_url=f"https://t.me/arizona_rpcom/{mid}",current_revision=rev,
                    current_source_date=ts,current_edit_date=edit or None,
                    current_source_token=source_token(self.peer,mid,ts,rev,edit,body),reason=reason)

    def fresh_comparisons(self):
        """One representative exact comparable correction per case, 24h.
        The latest pointer prioritizes investigation, never selects truth.
        """
        self._scan()
        rows=sorted((r for values in self.reviews.values() for r in values
                     if self.now-86400<r["current_source_date"]<=self.now),
                    key=lambda r:(-r["current_source_date"],r["current_url"]))
        by={}
        for row in rows:by.setdefault(row["case_key"],row)
        return list(by.values())

    def for_case(self,key,old):
        self._scan()
        # The old source is independently re-read for the current card; no
        # cached accepted comparison may be reused across a changed token.
        rows=[r for r in self.reviews.get(key,[]) if r["old_source_token"]==old["source_token"]]
        unresolved=[r for r in self.unresolved.get(key,[]) if r["current_source_date"]>old["source_date"]]
        return dict(rows=sorted(rows,key=lambda r:(r["current_source_date"],r["current_url"])),
                    unresolved=sorted(unresolved,key=lambda r:(r["current_source_date"],r["current_url"])),
                    # Telegram native message IDs increase. A target inside
                    # the sampled boundary has all subsequent retained IDs;
                    # older targets cannot establish absence of corrections.
                    scan_limited=bool(self.scan_limited and int(key.rsplit(":",1)[1])<self.coverage_floor))
