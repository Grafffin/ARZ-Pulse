"""P13: local applicability of one explicitly observed rule version.

This adapter compares reported game durations to supplied, already scoped
versioned rule evidence. It does not retrieve rules, establish a violation,
or prove a sanction/author's authority. Intervals are [from,to).
"""
from __future__ import annotations

import re

RULE=re.compile(r"[1-9][0-9]{0,2}(?:\.[0-9]{1,3}){1,3}")
KEY=re.compile(r"[a-z][a-z0-9_.:-]{2,95}")
TOKEN=re.compile(r"[a-f0-9]{64}")
EVIDENCE=re.compile(r"evd:[a-z0-9_-]{3,64}")
UNITS={"minutes":60,"hours":3600,"days":86400}
KINDS={"ban","mute","jail","warn"}
MAX_TIME=4102444800
FIELDS={"rule_id","version","world","server_key","effective_from","effective_to","doc_key",
        "source_token","evidence_ref","kind","unit","minimum","maximum","exception"}


def _match(rx,value):
    return isinstance(value,str) and bool(rx.fullmatch(value))


def _time(v):
    return type(v) is int and 0<v<MAX_TIME


def _seconds(value,unit):
    if type(value) is not int or not 1<=value<=999999 or not isinstance(unit,str) or unit not in UNITS:
        return None
    return value*UNITS[unit]


def _range(low,high,unit):
    a,b=_seconds(low,unit),_seconds(high,unit)
    return (a,b) if a is not None and b is not None and a<=b else None


def _relation(duration,bounds):
    return "below" if duration<bounds[0] else "above" if duration>bounds[1] else "within"


def compare(event,versions,current_tokens):
    result=dict(rule_id=None,version=None,effective_from=None,effective_to=None,
                comparison="not_checked",reason="invalid_event",ordinary_relation=None,
                applied_relation=None,source_refs=[],duration_verified=False,
                violation_verified=False,publication_ready=False)
    if not isinstance(event,dict) or not isinstance(versions,list) or len(versions)>100 or not isinstance(current_tokens,dict):
        return result
    rule=event.get("rule_id");world=event.get("world");server=event.get("server_key")
    stamp=event.get("occurred_at");kind=event.get("kind")
    if _match(RULE,rule):result["rule_id"]=rule
    if not _match(RULE,rule) or not _match(KEY,world) or not _match(KEY,server) or not isinstance(kind,str) or kind not in KINDS:
        return result
    if not _time(stamp) or event.get("time_precision")!="second":
        return dict(result,comparison="unclear",reason="event_time_unknown")
    duration=_seconds(event.get("duration_value"),event.get("duration_unit"))
    if duration is None:
        return dict(result,comparison="unclear",reason="duration_unknown_or_unsupported")
    candidates=[];potential_unknown=False
    seen={}
    for v in versions:
        if not isinstance(v,dict) or v.get("rule_id")!=rule or v.get("world")!=world or v.get("server_key") not in (None,server) or v.get("kind")!=kind:
            continue
        if set(v)!=FIELDS or not _match(KEY,v.get("version")) or not _match(KEY,v.get("doc_key")) or not _match(TOKEN,v.get("source_token")) or not _match(EVIDENCE,v.get("evidence_ref")):
            potential_unknown=True;continue
        start,end=v["effective_from"],v["effective_to"]
        if not _time(start) or end is not None and (not _time(end) or end<=start):
            potential_unknown=True;continue
        if not start<=stamp or end is not None and stamp>=end:
            continue
        if current_tokens.get(v["doc_key"])!=v["source_token"]:
            potential_unknown=True;continue
        if _range(v["minimum"],v["maximum"],v["unit"]) is None:
            potential_unknown=True;continue
        ident=(v["doc_key"],v["source_token"],v["version"],v["evidence_ref"])
        if ident in seen and seen[ident]!=v:
            potential_unknown=True;continue
        if ident not in seen:
            seen[ident]=v;candidates.append(v)
    # An overlapping current or currently unknowable version blocks a
    # definitive comparison, including conflicting world/server scope.
    if len(candidates)>1:
        return dict(result,comparison="unclear",reason="overlapping_versions")
    if potential_unknown:
        return dict(result,comparison="unclear",reason="version_evidence_incomplete")
    if not candidates:
        return dict(result,comparison="unclear",reason="applicable_version_not_found")
    v=candidates[0]
    bounds=_range(v["minimum"],v["maximum"],v["unit"])
    ordinary=_relation(duration,bounds)
    result.update(version=v["version"],effective_from=v["effective_from"],effective_to=v["effective_to"],
                  source_refs=[v["evidence_ref"]],ordinary_relation=ordinary)
    exception=v["exception"]
    if exception is not None:
        if not isinstance(exception,dict) or set(exception)!={"type","minimum","maximum","unit"} or exception["type"]!="repeat_offense":
            return dict(result,comparison="unclear",reason="exception_unsupported")
        repeated=event.get("repeat_offense")
        proof=event.get("repeat_offense_proof")
        if (type(repeated) is not bool or not isinstance(proof,dict) or
                set(proof)!={"doc_key","source_token","evidence_ref","case_ref","subject_ref","server_key"} or
                not _match(KEY,event.get("case_ref")) or not _match(KEY,event.get("subject_ref")) or
                proof.get("case_ref")!=event["case_ref"] or proof.get("subject_ref")!=event["subject_ref"] or
                proof.get("server_key")!=server or
                not _match(KEY,proof.get("doc_key")) or not _match(TOKEN,proof.get("source_token")) or
                not _match(EVIDENCE,proof.get("evidence_ref")) or
                current_tokens.get(proof["doc_key"])!=proof["source_token"]):
            return dict(result,comparison="unclear",reason="repeat_offense_unknown")
        result["source_refs"].append(proof["evidence_ref"])
        if repeated:
            bounds=_range(exception["minimum"],exception["maximum"],exception["unit"])
            if bounds is None:
                return dict(result,comparison="unclear",reason="exception_range_unknown")
    applied=_relation(duration,bounds)
    return dict(result,comparison="consistent" if applied=="within" else "apparent_discrepancy",
                reason="reported_duration_comparison_only",applied_relation=applied)
