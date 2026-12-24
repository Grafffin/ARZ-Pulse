"""P14: case-scoped game-author/role applicability, no real-person identity.

Only already scoped synthetic/typed observations enter; this does not look up
profiles, infer authority from a nickname/title or certify source provenance.
An accepted match is a candidate for the later CaseV1 evidence validator.
"""
from __future__ import annotations

import re

KEY=re.compile(r"[a-z][a-z0-9_.:-]{2,95}")
TOKEN=re.compile(r"[a-f0-9]{64}")
REF=re.compile(r"evd:[a-z0-9_-]{3,64}")
GAME=re.compile(r"[A-Za-z0-9_.:-]{1,64}")
ROLES={"complaint_decision","appeal_decision","auction_result"}
BINDING={"author_ref","game_id","case_ref","server_key","world","doc_key","source_token","evidence_ref","method"}
ROLE_RECORD={"game_id","server_key","world","capability","effective_from","effective_to","published_at",
             "state","doc_key","source_token","evidence_ref"}
MAX=4102444800


def _match(rx,v):
    return isinstance(v,str) and bool(rx.fullmatch(v))


def _time(v):
    return type(v) is int and 0<v<MAX


def _current(row,tokens):
    return (_match(KEY,row.get("doc_key")) and _match(TOKEN,row.get("source_token")) and
            _match(REF,row.get("evidence_ref")) and tokens.get(row["doc_key"])==row["source_token"])


def assess(event,binding,roles,current_tokens):
    result=dict(state="unresolved",reason="invalid_input",authority_verified=False,publication_ready=False,
                author_role_applicable=False,authority_refs=[],author_ref=None,affected_ref=None,participant_ref=None)
    if not isinstance(event,dict) or not isinstance(binding,dict) or not isinstance(roles,list) or len(roles)>80 or not isinstance(current_tokens,dict):
        return result
    author,affected,participant=event.get("author_ref"),event.get("affected_ref"),event.get("participant_ref")
    if not all(_match(KEY,x) for x in (author,affected,participant,event.get("case_ref"),event.get("server_key"),event.get("world"),event.get("post_doc_key"))):
        return result
    if not _match(TOKEN,event.get("post_token")) or current_tokens.get(event["post_doc_key"])!=event["post_token"]:
        return dict(result,reason="post_revision_not_current")
    result.update(author_ref=author,affected_ref=affected,participant_ref=participant)
    if author in (affected,participant):
        return dict(result,reason="author_is_involved_party")
    when=event.get("occurred_at");cap=event.get("capability")
    if not _time(when) or event.get("time_precision")!="second":
        return dict(result,reason="decision_time_unknown")
    if not isinstance(cap,str) or cap not in ROLES:
        return dict(result,reason="capability_unknown")
    if (set(binding)!=BINDING or binding.get("method")!="stable_game_id" or not _match(GAME,binding.get("game_id"))
            or any(binding[k]!=event[k] for k in ("author_ref","case_ref","server_key","world"))
            or binding["doc_key"]!=event["post_doc_key"] or binding["source_token"]!=event["post_token"]
            or not _current(binding,current_tokens)):
        return dict(result,reason="post_author_binding_missing")
    applicable=[];unknown=False;seen={}
    for role in roles:
        if not isinstance(role,dict) or role.get("game_id")!=binding["game_id"] or role.get("world")!=event["world"] or role.get("server_key") not in (event["server_key"],None) or role.get("capability")!=cap:
            continue
        if set(role)!=ROLE_RECORD:
            unknown=True;continue
        start,end,published=role["effective_from"],role["effective_to"],role["published_at"]
        if not _time(start) or end is not None and (not _time(end) or end<=start):
            unknown=True;continue
        if start>when or end is not None and when>=end:
            continue
        # A current roster observed later cannot establish the earlier reply.
        if not _time(published) or published>when or not _current(role,current_tokens) or role["state"] not in ("held","revoked"):
            unknown=True;continue
        ident=(role["doc_key"],role["source_token"],role["evidence_ref"])
        if ident in seen and seen[ident]!=role:
            unknown=True;continue
        if ident not in seen:
            seen[ident]=role;applicable.append(role)
    if unknown:
        return dict(result,reason="role_evidence_incomplete")
    if len(applicable)>1:
        return dict(result,reason="overlapping_role_records")
    if not applicable:
        return dict(result,reason="no_role_at_decision_date")
    role=applicable[0]
    if role["state"]!="held":
        return dict(result,reason="role_revoked_at_decision_date")
    return dict(result,state="candidate",reason="scoped_role_at_decision_date",
                author_role_applicable=True,authority_refs=[binding["evidence_ref"],role["evidence_ref"]])
