"""Conservative exact correction statements from a current local official post.

No authority inference, automatic overwrite, cross-provider merge or network.
The index is local to one held query-only snapshot; never cache across requests.
"""
import collections
import hashlib
import re
from cases.brief.dependencies import digest
from . import notice_item_change as item_change
from . import notice_rewards as reward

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
    if p["rule_id"]=="G03" and not item_change.correction_comparable(p,new):return None,"current_wording_unsupported"
    if p["rule_id"]=="G04" and not reward.same_identity(p,new):return None,"current_wording_unsupported"
    if p["rule_id"] in ("F11","F12","G02","G05"):return None,"current_wording_unsupported"
    if old["edit_date"] is not None and old["edit_date"]>=ts:return None,"target_edited_after_correction"
    def equivalent(field,a,b):
        if field=="deadline":return a["utc"]==b["utc"]
        if field=="reward_list":return reward.equivalent_lists(a,b)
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
        self.item_differences={}
        self.reward_reports={}
        self.public_reward_reports=None
        self.fix_test_reports=None;self.speed_reports=None;self.linked_report_pool=None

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
        from .official_notice import MAX_SCAN,notice_key,HANDLE,parse_notice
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
        from .notice_item_differences import find_differences
        self.item_differences=find_differences(self.app,self.peer,self.now,rows[:MAX_SCAN],limited=self.scan_limited)
        from .notice_reward_observations import collect_reports
        self.reward_reports=collect_reports(self.app,self.c,self.now,self.peer,rows[:MAX_SCAN],limited=self.scan_limited)
        self.coverage_floor=rows[MAX_SCAN-1][0] if self.scan_limited else None
        groups=collections.defaultdict(list)
        native_corrections={}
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
            native_corrections[mid]=(mid,ts,body,rev,edit)
        self.groups=dict(groups)
        servers={r["server"] for r in self.app.EXT_FORUM_CONFIG.values() if isinstance(r,dict) and isinstance(r.get("server"),str)}
        # One per target first; repeated copies cannot exhaust all slots
        # before another target has its first opportunity.
        pending=[(key,collections.deque(group)) for key,group in self.groups.items()]
        attempted_chain=[]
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
                if not old:
                    if int(key.rsplit(":",1)[1]) in native_corrections:attempted_chain.append((key,(mid,ts,body,rev,edit)))
                    continue
                if old["source_date"]>=ts:continue
                item,why=inspect_correction(self.app,self.c,self.now,self.peer,mid,ts,rev,body,servers,edit=edit,old=old)
                if item:self.reviews[key].append(item)
                elif why in ("current_wording_unsupported","target_edited_after_correction"):
                    self.unresolved[key].append(self._pointer(mid,ts,rev,edit,body,why))
            pending=later
        # Second-level exact links may point to a correction, not an
        # announcement. Only an already accepted current direct correction
        # can act as a bridge. Do not assign new values or recurse; retain
        # a separately labelled pointer for the original case. Comparisons
        # share the same 12-row budget, even if the child was seen first.
        accepted={int(r["current_url"].rsplit("/",1)[1]):(key,r)
                  for key,values in self.reviews.items() for r in values}
        for target,candidate in attempted_chain:
            via=accepted.get(int(target.rsplit(":",1)[1]))
            if not via:continue
            key,bridge=via;mid,ts,body,rev,edit=candidate
            if ts<=bridge["current_source_date"]:continue
            new=parse_notice("\n".join(body.strip(" \t\r\n").splitlines()[1:]),servers)
            original=self.old[key]["parsed"]
            if new and (new["rule_id"],new["label"],new["server"])!=(original["rule_id"],original["label"],original["server"]):continue
            if bridge["current_edit_date"] is not None and bridge["current_edit_date"]>=ts:
                why="linked_followup_prior_version_unknown"
            elif not new:why="linked_followup_wording_unsupported"
            else:
                prior_body=native_corrections[int(bridge["current_url"].rsplit("/",1)[1])][2]
                prior=parse_notice("\n".join(prior_body.strip(" \t\r\n").splitlines()[1:]),servers)
                if not prior:continue
                if original["rule_id"]=="G04" and not reward.same_identity(prior,new):
                    self.unresolved[key].append(self._linked_pointer(candidate,bridge,"linked_followup_wording_unsupported"));continue
                if original["rule_id"]=="G03" and not item_change.correction_comparable(prior,new):
                    self.unresolved[key].append(self._linked_pointer(candidate,bridge,"linked_followup_wording_unsupported"));continue
                def value(field,item):
                    v=item["reported_fields"][field]["value"]
                    if field=="deadline":return v["utc"]
                    if field=="reward_list":return {(r["label"],r["item_id"]) for r in v}
                    return v
                comparable=set(prior["reported_fields"])&set(new["reported_fields"])
                if not any(value(field,prior)!=value(field,new) for field in comparable):continue
                why="linked_followup_review"
            self.unresolved[key].append(self._linked_pointer(candidate,bridge,why))
        # At most one explicit uninspected pointer per ORIGINAL case, even
        # when several later messages target its accepted corrections.
        limited=set()
        for key,group in pending:
            if key.rsplit(":",1)[1].isdigit() and int(key.rsplit(":",1)[1]) not in native_corrections:
                if key in limited:continue
                mid,ts,body,rev,edit=group[0]
                self.unresolved[key].append(self._pointer(mid,ts,rev,edit,body,"correction_lookup_limited"));limited.add(key)
        for target,group in pending:
            via=accepted.get(int(target.rsplit(":",1)[1]))
            if not via:continue
            key,bridge=via
            if key in limited or group[0][1]<=bridge["current_source_date"]:continue
            self.unresolved[key].append(self._linked_pointer(group[0],bridge,"linked_followup_lookup_limited"));limited.add(key)

    def _pointer(self,mid,ts,rev,edit,body,reason):
        return dict(current_url=f"https://t.me/arizona_rpcom/{mid}",current_revision=rev,
                    current_source_date=ts,current_edit_date=edit or None,
                    current_source_token=source_token(self.peer,mid,ts,rev,edit,body),reason=reason)

    def _linked_pointer(self,candidate,bridge,why):
        mid,ts,body,rev,edit=candidate
        row=self._pointer(mid,ts,rev,edit,body,why)
        row["via"]={k:bridge["current_"+k] for k in ("url","revision","source_date","source_token","edit_date")}
        return row

    def fresh_followups(self):
        """One current linked pointer per original case, never a new value."""
        self._scan()
        result=[]
        for key,values in self.unresolved.items():
            direct=self.reviews.get(key,[])
            if not direct:continue
            old=direct[0]
            for p in values:
                if p["reason"] not in ("linked_followup_review","linked_followup_prior_version_unknown") or not self.now-86400<p["current_source_date"]<=self.now:continue
                result.append(dict(p,case_key=key,old_url=old["old_url"],old_revision=old["old_revision"]))
        result.sort(key=lambda r:(-r["current_source_date"],r["current_url"]))
        by={}
        for row in result:by.setdefault(row["case_key"],row)
        return list(by.values())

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

    def fix_for_case(self,key,observation):
        self._scan()
        from .notice_fix_tests import collect,for_case,scan_public_linked_posts
        if self.linked_report_pool is None:self.linked_report_pool=scan_public_linked_posts(self.app,self.c,self.now,self.peer)
        if self.fix_test_reports is None:self.fix_test_reports=collect(self.app,self.c,self.now,self.peer,snapshot=self.linked_report_pool)
        by,limited=self.fix_test_reports
        return for_case(by,key,observation,limited)

    def speed_for_case(self,key,observation):
        self._scan()
        from .notice_fix_tests import collect,scan_public_linked_posts
        from .notice_speed_reports import for_case
        if self.linked_report_pool is None:self.linked_report_pool=scan_public_linked_posts(self.app,self.c,self.now,self.peer)
        if self.speed_reports is None:self.speed_reports=collect(self.app,self.c,self.now,self.peer,kind="G02",snapshot=self.linked_report_pool)
        by,limited=self.speed_reports
        return for_case(by,key,observation,limited)

    def reward_for_case(self,key,observation):
        self._scan()
        from .notice_reward_observations import for_case,result
        from .notice_reward_public import collect_public_reports,for_case as public_for_case
        official=for_case(self.reward_reports,key,observation,self.peer,coverage_limited=bool(self.scan_limited and int(key.rsplit(":",1)[1])<self.coverage_floor))
        # Lazy one bounded pass only when a G04 card needs actual source
        # reports. Reuse across cases on this same held snapshot.
        if self.public_reward_reports is None:
            self.public_reward_reports=collect_public_reports(self.app,self.c,self.now,self.peer)
        by,limited=self.public_reward_reports;rows,pointers,public_limited=public_for_case(by,key,observation,limited)
        return result(sorted(official["rows"]+rows,key=lambda r:(r["source_date"],r["url"])),
                      sorted(official["unresolved"]+pointers,key=lambda r:(r["source_date"],r["url"])),
                      official["scan_limited"] or public_limited)

    def fresh_reward_reports(self):
        self._scan()
        from .notice_reward_observations import fresh_reports
        rows=fresh_reports(self.reward_reports,self.now)
        return [dict(r,current_url=r["url"],current_revision=r["revision"],current_source_date=r["source_date"],old_url="https://t.me/arizona_rpcom/"+r["case_key"].rsplit(":",1)[1],old_revision=r["target_revision"]) for r in rows]

    def difference_for_case(self,key,revision=None):
        self._scan()
        data=self.item_differences.get(key)
        if not data or revision is not None and (type(revision) is not int or data["observations"][1]["revision"]!=revision):return None
        return data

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
