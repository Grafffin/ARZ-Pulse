"""Resolve a current workspace review target from one local read-only snapshot."""
import re
from cases.brief.observed import read_complaint_dto,read_event_card,read_story_card,_require_snapshot
from cases.brief.dependencies import dependency_map
from cases.brief.observed_drafts import observed_dependency_map
CASE=re.compile(r"(?:forum:[1-9][0-9]{0,19}|official:[0-9]{6,20}|story:[a-f0-9]{32})")
def valid_key(v):return isinstance(v,str) and CASE.fullmatch(v) is not None
def valid_revision(key,v):
    if not valid_key(key) or not isinstance(v,str):return False
    return bool(re.fullmatch(r"[a-f0-9]{64}" if key.startswith("story:") else r"[1-9][0-9]{0,9}",v))
def current_target(app,c,key,now):
    _require_snapshot(c,now)
    if not valid_key(key):raise ValueError("review_target_key")
    if key.startswith("story:"):
        sid=key.removeprefix("story:")
        exists=c.execute("SELECT 1 FROM knowledge_story_candidates WHERE story_id=?",(sid,)).fetchone()
        if not exists:return None
        packet=app.editorial_story_packet(c,sid,now) if "yt" in {r[1] for r in c.execute("PRAGMA database_list")} else None
        token=packet.get("review_token") if packet else None
        if not isinstance(token,str) or not valid_revision(key,token):return dict(key=key,revision=None,projection=None)
        card=read_story_card(app,c,sid,token,now)
        deps=observed_dependency_map(card) if card else None
        return dict(key=key,revision=token,projection=deps["projection_token"] if deps else None)
    row=c.execute("SELECT revision,kind FROM editorial_events WHERE event_id=?",(key,)).fetchone()
    if not row or row[1] not in ("complaint","auction","official_update"):return None
    rev,kind=row
    card=read_complaint_dto(app,c,key,rev,now) if kind=="complaint" else read_event_card(app,c,key,rev,now)
    try:deps=(dependency_map(card) if kind=="complaint" else observed_dependency_map(card)) if card else None
    except (ValueError,TypeError,KeyError):deps=None
    return dict(key=key,revision=str(rev),projection=deps["projection_token"] if deps else None)
