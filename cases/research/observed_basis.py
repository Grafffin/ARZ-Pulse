"""Exact local case-plan snapshot, independent of desk filters and display."""
import re
from cases.brief.observed import read_complaint_dto,read_event_card,read_story_card,_require_snapshot
from cases.brief.dependencies import dependency_map,digest,TOKEN
from cases.brief.observed_drafts import observed_dependency_map
from cases.brief.observed_context import read_observed_context
from radar_v1.rules.observed_readiness import (read_complaint_readiness,read_auction_readiness,
    read_official_update_readiness,read_official_readiness)
from .observed_plan import build_plan
KEY=re.compile(r"(?:forum:[1-9][0-9]{0,19}|official:[0-9]{6,20}|story:[a-f0-9]{32}|notice:[a-f0-9]{32}:[1-9][0-9]{0,9})")
def valid_key(key):return isinstance(key,str) and KEY.fullmatch(key) is not None
def valid_revision(key,rev):
    return valid_key(key) and isinstance(rev,str) and bool(re.fullmatch(r"[a-f0-9]{64}" if key.startswith("story:") else r"[1-9][0-9]{0,9}",rev))
def basis_from_view(card,dependencies,readiness,context,plan):
    if not isinstance(card,dict):raise ValueError("case_missing")
    complaint=card.get("schema")=="complaint_research_dto.v1"
    key=card["event_id"] if complaint else "story:"+card["key"] if card["kind"]=="official_story" else card["key"]
    rev=str(card["revision"])
    if not valid_revision(key,rev):raise ValueError("case_key")
    rebuilt=build_plan(card,dependencies,readiness,context)
    if plan!=rebuilt:raise ValueError("stale_case_plan")
    return dict(case_key=key,revision=rev,projection=dependencies["projection_token"],plan_digest=plan["digest"],
                fingerprint=digest([key,rev,dependencies["projection_token"],plan["digest"]]),
                card=card,dependencies=dependencies,readiness=readiness,context=context,plan=plan)
def verify_basis(basis):
    if not isinstance(basis,dict):raise ValueError("case_basis")
    candidate=basis_from_view(basis["card"],basis["dependencies"],basis["readiness"],basis["context"],basis["plan"])
    if candidate!=basis:raise ValueError("basis_mismatch")
    return candidate
def read_current_basis(app,c,key,now,*,notice_index=None):
    _require_snapshot(c,now)
    if not valid_key(key):raise ValueError("case_key")
    if key.startswith("notice:"):
        from cases.brief.official_notice import read_notice_card,notice_readiness
        card=read_notice_card(app,c,key,None,now,correction_index=notice_index)
        if not card:return None
        deps=observed_dependency_map(card);ready=notice_readiness(card);ctx=None
    elif key.startswith("story:"):
        sid=key[6:];packet=app.editorial_story_packet(c,sid,now)
        if not packet:return None
        rev=packet["review_token"];card=read_story_card(app,c,sid,rev,now)
        if not card:return None
        deps=observed_dependency_map(card);ready=read_official_readiness(app,c,sid,rev,now);ctx=None
    else:
        row=c.execute("SELECT revision,kind FROM editorial_events WHERE event_id=?",(key,)).fetchone()
        if not row:return None
        rev,kind=row
        if kind=="complaint":
            card=read_complaint_dto(app,c,key,rev,now)
            if not card:return None
            deps=dependency_map(card);ready=read_complaint_readiness(app,c,key,rev,now)
            ctx=read_observed_context(app,c,card,deps,now)
        elif kind in ("auction","official_update"):
            card=read_event_card(app,c,key,rev,now)
            if not card:return None
            deps=observed_dependency_map(card)
            ready=(read_auction_readiness if kind=="auction" else read_official_update_readiness)(app,c,key,rev,now);ctx=None
        else:return None
    if ready is None:raise ValueError("readiness_missing")
    plan=build_plan(card,deps,ready,ctx)
    return basis_from_view(card,deps,ready,ctx,plan)
