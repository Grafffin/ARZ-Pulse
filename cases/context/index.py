"""P21 bounded, case-scoped local index over independently validated K2 fixtures.

No nickname lookup, network, cross-case join, persisted player profiles, or live
attestation. The exact K2 identity proof and all source revisions are rechecked
on every rebuild. Candidate results are pointers, not accepted context facts.
"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from .extractor import extract_context
from cases.brief.dependencies import digest

KINDS=frozenset(("role","achievement","asset_relation","asset_valuation","list_entry","alias_change"))
MAX_SNAPSHOTS=64
MAX_RESULTS=20


def binding(snapshot):
    """Reuse K2 evidence validation rather than trusting a nickname or ID field."""
    result=extract_context(snapshot)
    subject=snapshot["subject"]
    if not isinstance(subject,dict) or subject.get("method")!="stable_game_id" or not subject.get("game_id"):
        return None,result
    if any(x["field"]=="character_ref.game_id" for x in result["missing"]):
        return None,result
    key=(snapshot["case_anchor"],snapshot["server_key"],subject["ref"],subject["game_id"])
    refs=set(subject["evidence_refs"])
    tokens=sorted(e["revision_token"] for e in snapshot["evidence"] if e["id"] in refs and e["state"]=="current")
    if len(set(tokens))!=len(refs):return None,result
    return dict(key=key,proof_tokens=tokens,digest=digest([list(key),tokens])),result


def _window(claim):
    start=claim["valid_from"]["utc"]
    end=claim["valid_to"]["utc"]
    occurred=claim["occurred_at"]["utc"]
    # Unknown end is not a permanent state. A point observation may still be
    # returned on its exact date, not treated as an open-ended holding.
    if start is not None and end is not None and start<end:return start,end
    return occurred,occurred+1


class LocalContextIndex:
    def __init__(self,snapshots):
        if not isinstance(snapshots,list) or len(snapshots)>MAX_SNAPSHOTS:
            raise ValueError("bounded_fixture_snapshots_required")
        self._rows=defaultdict(dict)
        # Rebuild from a single authoritative fixture set. Across snapshots,
        # reject competing current revisions and same/later tombstones for a
        # shared document. Do not retain old records during rebuild.
        versions=defaultdict(set);tombs={}
        for snapshot in snapshots:
            if not isinstance(snapshot,dict) or snapshot.get("mode")!="synthetic":
                raise ValueError("synthetic_snapshots_only")
            for ev in snapshot.get("evidence",[]):
                if not isinstance(ev,dict) or not all(k in ev for k in ("doc_key","state","revision_token","observed_at")):continue
                doc=ev["doc_key"]
                # doc keys are namespaced within a case and server in fixtures.
                scope=(snapshot.get("case_anchor"),snapshot.get("server_key"),doc)
                if ev["state"]=="current":versions[scope].add(ev["revision_token"])
                elif ev["state"] in ("withdrawn","unavailable"):tombs[scope]=max(tombs.get(scope,-1),ev["observed_at"])
        for snapshot in snapshots:
            proof,result=binding(snapshot)
            if not proof:continue
            ev={x["id"]:x for x in result["evidence"]}
            def usable(e):
                scope=(snapshot["case_anchor"],snapshot["server_key"],e["doc_key"])
                return e["state"]=="current" and len(versions[scope])==1 and tombs.get(scope,-1)<e["observed_at"]
            identity=[x for x in snapshot["evidence"] if x["id"] in snapshot["subject"]["evidence_refs"]]
            if not identity or not all(usable(x) for x in identity):continue
            for c in result["claims"]:
                if c["predicate"] not in KINDS or c["state"] not in ("reported","verified"):continue
                if not all(r in ev and usable(ev[r]) for r in c["evidence_refs"]):continue
                interval=_window(c)
                row=dict(claim_id=c["id"],kind=c["predicate"],scope=list(proof["key"]),
                         interval=list(interval),state="candidate_only",candidate_claim_state=c["state"],
                         source_tokens=sorted({ev[r]["revision_token"] for r in c["evidence_refs"]}),
                         pointers=sorted({ev[r]["source_url"] for r in c["evidence_refs"]}),
                         candidate=deepcopy(c),identity_proof=proof["digest"],publication_ready=False)
                self._rows[proof["key"]][digest(row)]=row

    def lookup(self,anchor,*,kind,from_utc,to_utc,limit=MAX_RESULTS):
        if kind not in KINDS or type(limit) is not int or not 1<=limit<=MAX_RESULTS or type(from_utc) is not int or type(to_utc) is not int or not 0<=from_utc<to_utc<=4102444800:
            raise ValueError("bounded_scope_and_type_required")
        if to_utc-from_utc>366*86400:raise ValueError("window_too_wide")
        proof,_=binding(anchor)
        if not proof:return dict(status="identity_unresolved",candidates=[],complete=False)
        rows=[r for r in self._rows.get(proof["key"],{}).values()
              if r["kind"]==kind and r["identity_proof"]==proof["digest"] and
              r["interval"][0]<to_utc and from_utc<r["interval"][1]]
        rows.sort(key=lambda r:(r["interval"],r["claim_id"],r["source_tokens"]))
        return dict(status="candidates_found" if rows else "unknown",candidates=deepcopy(rows[:limit]),
                    complete=False,truncated=len(rows)>limit)
