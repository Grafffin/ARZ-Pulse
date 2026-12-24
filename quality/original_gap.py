"""P02: bounded, anonymous coverage audit of Q2 v1/v2 complaint projections.

Read only the supplied JSON. Missing fields are unknown, not provider failures.
The denominator is identifiable unique forum thread roots, not all complaints.
'Usable' means a recent exact-date, both-form original in this snapshot; it
does not establish the author's claim, current server state, or authority.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from collections import Counter, defaultdict
from pathlib import Path

from .sample_plan import FORUM, TOKEN, _date

METHODS = {"q2_bounded_read_only_sample_v1", "q2_bounded_read_only_sample_v2"}
REASONS = (
    "scope_invalid", "conflicting_latest_snapshots", "revision_unresolved",
    "source_unavailable", "projection_truncated", "source_gate_unknown",
    "snapshot_outside_window", "invalid_or_ambiguous_original",
    "original_date_unknown", "original_date_outside_window",
    "original_observation_time_unknown", "original_observation_time_invalid",
    "original_body_incomplete", "original_representation_unknown",
    "unknown_no_observations", "unknown_reply_only", "unknown_not_projected",
)
UNKNOWN = frozenset(r for r in REASONS if r.startswith("unknown_")) | {
    "original_date_unknown", "original_observation_time_unknown",
    "original_representation_unknown", "source_gate_unknown",
}
# Neither version exposes per-case provider attempts, exact original_id before
# observing it, eligible queue slot, or current backoff. Do not infer them.
UNOBSERVABLE = (
    "original_id_not_exposed", "source_binding_or_revision_filtered",
    "queue_slot_or_manual_hold", "prior_attempt_or_provider_cooldown",
    "http_auth_or_transport_failure", "unobserved_post_body_shape",
)
WINDOW = 7 * 86400


def _match(value):
    return FORUM.fullmatch(value) if isinstance(value, str) else None


def _stamp(value):
    raw = _date(value)
    if raw is None:
        return None
    d = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return d.timestamp() if d.tzinfo else None


def _normalize(item):
    links, obs = item.get("links"), item.get("observations")
    if not isinstance(links, list) or not isinstance(obs, list):
        return None, {"invalid": True}
    # Prefer the exact thread anchor in listing links, not a contaminated reply.
    parsed = [_match(x.get("url")) if isinstance(x, dict) else None for x in links]
    roots = {m[1] for m in parsed if m}
    explicit = {m[1] for m in parsed if m and m[2] is None}
    root = next(iter(explicit)) if len(explicit) == 1 else next(iter(roots)) if len(roots) == 1 else None
    if root is None:
        return None, {"invalid": True}
    valid = len(links) <= 6 and len(obs) <= 4 and len(roots) == 1 and all(parsed)
    observed = []
    for row in obs:
        m = _match(row.get("url")) if isinstance(row, dict) else None
        if not m or m[1] != root or not m[2]:
            valid = False
            continue
        role, token = row.get("role"), row.get("source_token")
        if role not in ("original_statement", "reply_statement"):
            valid = False
            continue
        if not isinstance(token, str) or not TOKEN.fullmatch(token):
            valid = False
            continue
        # A fresh v2 reply diagnostic may differ from v1 absence. It cannot
        # change original presence, so omit it from equivalence and counts.
        observed.append({
            "post": m[2], "role": role, "token": token,
            "date": row.get("date"), "date_kind": row.get("date_kind"),
            "observed_at": row.get("observed_at"),
            "representation": row.get("representation"),
        })
    # Duplicate roles on the same post or conflicting tokens cannot establish
    # a unique original; fail scope rather than choose by input order.
    if len({r["post"] for r in observed}) != len(observed):
        valid = False
    return root, dict(
        invalid=not valid, case_revision=item.get("case_revision"),
        gate=item.get("source_gate"), truncated=item.get("truncated"),
        publication_ready=item.get("publication_ready"),
        observations=sorted(observed, key=lambda x: (x["post"], x["role"], x["token"])),
    )


def _classify(row, at, now, conflicting):
    obs = row["observations"]
    original = [x for x in obs if x["role"] == "original_statement"]
    reply = [x for x in obs if x["role"] == "reply_statement"]
    # Presence is observational, not proof: report separately from eligibility.
    if conflicting:
        # Never choose a competing snapshot's presence facts.
        return "conflicting_latest_snapshots", False, False
    present = bool(original)
    reply_present = bool(reply)
    if row["invalid"] or row["publication_ready"] is not False:
        return "scope_invalid", False, False
    rev, gate = row["case_revision"], row["gate"]
    if type(rev) is not int or rev < 1 or gate in ("dirty", "conflict"):
        return "revision_unresolved", present, reply_present
    if gate == "unavailable":
        return "source_unavailable", present, reply_present
    if row["truncated"] is True:
        return "projection_truncated", present, reply_present
    if row["truncated"] is not False or gate not in ("needs_review", "reply_available"):
        return "source_gate_unknown", present, reply_present
    if at < now - WINDOW:
        return "snapshot_outside_window", present, reply_present
    if not original:
        reason = "unknown_no_observations" if not obs else "unknown_reply_only" if reply else "unknown_not_projected"
        return reason, present, reply_present
    if len(original) != 1:
        return "invalid_or_ambiguous_original", present, reply_present
    item = original[0]
    stamp = _stamp(item["date"]) if item["date_kind"] == "source_post_date" else None
    if stamp is None:
        return "original_date_unknown", present, reply_present
    if not now - WINDOW <= stamp <= at:
        return "original_date_outside_window", present, reply_present
    seen = item["observed_at"]
    if type(seen) is not int:
        return "original_observation_time_unknown", present, reply_present
    if not stamp <= seen <= at:
        return "original_observation_time_invalid", present, reply_present
    if any((r := _stamp(x["date"])) is not None and r < stamp for x in reply if x["date_kind"] == "source_post_date"):
        return "invalid_or_ambiguous_original", present, reply_present
    rep = item["representation"]
    if rep in ("text_only", "html_only", "missing_or_invalid", "missing"):
        return "original_body_incomplete", present, reply_present
    if rep != "both":
        return "original_representation_unknown", present, reply_present
    return "usable_original", present, reply_present


def audit(pages):
    if not isinstance(pages, list) or not 1 <= len(pages) <= 5:
        raise ValueError("page_count")
    current = defaultdict(list)
    methods, rows = Counter(), 0
    unidentifiable, noncomplaint = 0, 0
    now = 0
    for page in pages:
        if (not isinstance(page, dict) or page.get("method") not in METHODS or
                type(page.get("as_of")) is not int or not 0 < page["as_of"] < 4102444800 or
                page.get("publication_ready") is not False or
                not isinstance(page.get("items"), list) or len(page["items"]) > 60):
            raise ValueError("invalid_page")
        stamp = page["as_of"]
        now = max(now, stamp)
        methods[page["method"]] += 1
        for item in page["items"]:
            if not isinstance(item, dict):
                raise ValueError("invalid_item")
            if item.get("kind") != "complaint":
                noncomplaint += 1
                continue
            rows += 1
            root, normal = _normalize(item)
            if root is None:
                unidentifiable += 1
                continue
            current[root].append((stamp, normal))
    counts, presence = Counter(), Counter()
    for observations in current.values():
        stamp = max(x[0] for x in observations)
        latest = [x[1] for x in observations if x[0] == stamp]
        # All tied snapshots must agree in the comparable v1/v2 fields.
        # Sorting/canonicalizing nothing outside those fields is necessary.
        distinct = {json.dumps(x, sort_keys=True, ensure_ascii=False, allow_nan=False) for x in latest}
        cause, original, reply = _classify(latest[0], stamp, now, len(distinct) > 1)
        counts[cause] += 1
        presence["original_pointer"] += original
        presence["reply_pointer"] += reply
        presence["both_pointers"] += original and reply
    n = len(current)
    usable = counts.pop("usable_original", 0)
    missing = n - usable
    assert sum(counts.values()) == missing
    unknown = sum(counts[k] for k in UNKNOWN)
    return dict(method="q2_original_gap_v1", as_of=now, pages=dict(sorted(methods.items())),
                complaint_rows=rows, excluded_noncomplaint_rows=noncomplaint,
                unidentifiable_rows=unidentifiable, unique_identifiable_cases=n,
                duplicate_identifiable_rows=rows-unidentifiable-n,
                original_pointer_cases=presence["original_pointer"],
                reply_pointer_cases=presence["reply_pointer"], both_pointer_cases=presence["both_pointers"],
                usable_original_cases=usable, missing_usable_original_cases=missing,
                primary_reasons={k: counts[k] for k in REASONS if counts[k]},
                unknown_reason_cases=unknown,
                unknown_fraction_of_missing=unknown/missing if missing else None,
                original_coverage=usable/n if n else None,
                unobservable_causes=list(UNOBSERVABLE),
                scope="bounded_projection_not_provider_coverage",
                quality_scored=False, publication_ready=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pages", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit([json.loads(p.read_text(encoding="utf-8")) for p in args.pages]),
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
