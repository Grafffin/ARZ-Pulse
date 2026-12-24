"""Offline deterministic SignalV1 activity summaries, never evidence verification."""
from collections import Counter, defaultdict
import re

MAX_SIGNALS = 20_000
MAX_ENGAGEMENT = 40_000
MAX_TIME = 4_102_444_800
WINDOWS = (3600, 21600, 86400)
FIELDS = {"schema_version", "source_id", "message_id", "revision", "status",
          "published_at", "observed_at", "server", "origin_group", "text_hash",
          "evidence_refs", "hype_score", "modality"}
ENG_FIELDS = {"schema_version", "member", "observed_at", "views", "reactions", "comments"}
MODALITIES = {"reported", "allegation", "opinion", "announcement", "correction", "reference", "unknown"}
METRICS = ("views", "reactions", "comments")

def integer(v, lo, hi):
    return type(v) is int and lo <= v <= hi

def identifier(v):
    return isinstance(v, str) and re.fullmatch(r"[a-z][a-z0-9_.:-]{2,127}", v) is not None

def valid_member(row):
    return identifier(row["source_id"]) and isinstance(row["message_id"], str) and 1 <= len(row["message_id"]) <= 128 and integer(row["revision"], 1, 2147483647)

def scope_key(server):
    if server is None:
        return ("unknown", "")
    if (type(server) is not dict or set(server) != {"world", "key"} or
            server["world"] not in ("pc", "mobile") or not isinstance(server["key"], str)
            or not 1 <= len(server["key"]) <= 64):
        raise ValueError("invalid server scope")
    return server["world"], server["key"]

def valid_signal(row):
    if type(row) is not dict or set(row) != FIELDS or row["schema_version"] != "signal.v1":
        return False
    try:
        scope_key(row["server"])
        refs = row["evidence_refs"]
        return (valid_member(row) and row["status"] in ("active", "edited", "deleted")
                and integer(row["observed_at"], 0, MAX_TIME)
                and (row["published_at"] is None or integer(row["published_at"], 0, row["observed_at"]))
                and (row["origin_group"] is None or identifier(row["origin_group"]))
                and (row["text_hash"] is None or isinstance(row["text_hash"], str) and re.fullmatch(r"[a-f0-9]{64}", row["text_hash"]))
                and isinstance(refs, list) and len(refs) <= 40
                and all(isinstance(r, str) and re.fullmatch(r"evd:[a-z0-9_-]{3,64}", r) for r in refs)
                and len(set(refs)) == len(refs)
                and (row["hype_score"] is None or integer(row["hype_score"], 0, 100))
                and row["modality"] in MODALITIES
                and (row["status"] != "deleted" or (row["text_hash"] is None and row["hype_score"] is None and not refs)))
    except (ValueError, TypeError):
        return False

def valid_engagement(row):
    if type(row) is not dict or set(row) != ENG_FIELDS or row["schema_version"] != "signal.engagement.v1":
        return False
    m = row["member"]
    return (type(m) is dict and set(m) == {"source_id", "message_id", "revision"} and valid_member(m)
            and integer(row["observed_at"], 0, MAX_TIME)
            and all(row[k] is None or integer(row[k], 0, 1_000_000_000_000) for k in METRICS))

def member(r):
    return r["source_id"], r["message_id"]

def revision_key(r):
    return (*member(r), r["revision"])

def semantic_payload(r):
    # Reobserving identical content does not create another revision.
    return {k: v for k, v in r.items() if k != "observed_at"}

def choose_revisions(rows, now, diagnostics):
    by_message = defaultdict(list)
    for row in rows:
        if not valid_signal(row):
            diagnostics["invalid_signals"] += 1
        elif row["observed_at"] > now:
            diagnostics["future_signals"] += 1
        else:
            by_message[member(row)].append(row)
    current = []
    for key in sorted(by_message):
        history = by_message[key]
        latest = max(r["revision"] for r in history)
        newest = [r for r in history if r["revision"] == latest]
        first = min(newest, key=lambda r: r["observed_at"])
        diagnostics["older_revision_rows"] += len(history) - len(newest)
        if any(semantic_payload(r) != semantic_payload(first) for r in newest):
            diagnostics["conflicting_current_members"] += 1
            continue
        diagnostics["same_revision_replays"] += len(newest) - 1
        # No restoration semantic exists in SignalV1. A higher nondeleted row
        # after known deletion is not sufficient to restore visibility.
        if first["status"] == "deleted":
            diagnostics["tombstoned_members"] += 1
            continue
        if any(r["status"] == "deleted" for r in history):
            diagnostics["unsupported_restorations"] += 1
            continue
        current.append(first)
    return current

def choose_engagement(rows, current, now, diagnostics):
    current_map = {revision_key(r): r for r in current}
    histories = defaultdict(list)
    for row in rows:
        if not valid_engagement(row):
            diagnostics["invalid_engagement"] += 1
            continue
        key = revision_key(row["member"])
        if row["observed_at"] > now:
            diagnostics["future_engagement"] += 1
        elif key not in current_map:
            diagnostics["noncurrent_engagement"] += 1
        elif row["observed_at"] < current_map[key]["observed_at"]:
            diagnostics["pre_revision_engagement"] += 1
        else:
            histories[key].append(row)
    picked = {}
    for key in sorted(histories):
        history = histories[key]
        last = max(r["observed_at"] for r in history)
        newest = [r for r in history if r["observed_at"] == last]
        diagnostics["older_engagement_rows"] += len(history) - len(newest)
        if any(r != newest[0] for r in newest):
            diagnostics["conflicting_engagement"] += 1
            continue
        diagnostics["same_engagement_replays"] += len(newest) - 1
        picked[key] = newest[0]
    return picked

def metric_summary(values, population):
    known = [v for v in values if v is not None]
    return {"known_count": len(known), "unknown_count": population - len(known),
            "sum_measured": sum(known) if known else None}

def hashes(rows):
    return Counter(r["text_hash"] for r in rows if r["text_hash"] is not None)

def window_summary(rows, prior, engagement, now, duration):
    scope_count = len(rows)
    known_origins = {r["origin_group"] for r in rows if r["origin_group"] is not None}
    channels = {r["source_id"] for r in rows}
    copy = hashes(rows)
    old_hashes = hashes(prior)
    copy_channels = defaultdict(set)
    for r in rows:
        if r["text_hash"] is not None:
            copy_channels[r["text_hash"]].add(r["source_id"])
    # Distinct new hashes represent textual novelty, not event novelty.
    novel = set(copy) - set(old_hashes)
    scores = [r["hype_score"] for r in rows if r["hype_score"] is not None]
    engagement_rows = [engagement[revision_key(r)] for r in rows if revision_key(r) in engagement]
    return {
        "interval": {"start_exclusive": now - duration, "end_inclusive": now},
        "signals": scope_count, "current_member_keys": [
            {"source_id": r["source_id"], "message_id": r["message_id"], "revision": r["revision"]}
            for r in sorted(rows, key=revision_key)],
        "known_origin_groups": sorted(known_origins), "known_origin_count": len(known_origins),
        "unknown_origin_signals": sum(r["origin_group"] is None for r in rows),
        "channels": sorted(channels), "channel_count": len(channels),
        "distinct_text_hashes": len(copy), "unknown_text_hash_signals": sum(r["text_hash"] is None for r in rows),
        "exact_copy_groups": sum(n > 1 for n in copy.values()),
        "exact_copy_extra_signals": sum(n - 1 for n in copy.values()),
        "cross_channel_copy_groups": sum(len(ch) > 1 for ch in copy_channels.values()),
        "novelty": {"prior_start_exclusive": now - 2 * duration, "prior_end_inclusive": now-duration,
                    "prior_signals": len(prior), "prior_distinct_text_hashes": len(old_hashes),
                    "new_distinct_text_hashes": len(novel), "shared_distinct_text_hashes": len(copy)-len(novel),
                    "ratio": len(novel) / len(copy) if copy else None},
        "hype": {"supplied_count": len(scores), "unknown_count": scope_count - len(scores),
                 "maximum_supplied": max(scores) if scores else None,
                 "mean_supplied": sum(scores) / len(scores) if scores else None},
        "engagement": {**{k: metric_summary([r[k] for r in engagement_rows], scope_count) for k in METRICS},
                       "latest_snapshots": len(engagement_rows), "missing_snapshots": scope_count-len(engagement_rows),
                       "snapshot_time_min": min((r["observed_at"] for r in engagement_rows), default=None),
                       "snapshot_time_max": max((r["observed_at"] for r in engagement_rows), default=None)},
    }

def aggregate_signals(signals, engagement, *, now, sample_complete=False):
    """Input SignalV1 rows, engagement snapshots, fixed epoch seconds. Output scope-level activity only.

    Caller must explicitly declare sample completeness; exceeding caps raises rather
    than silently truncating. The input's source IDs are the channel proxy.
    """
    if not integer(now, 0, MAX_TIME) or type(sample_complete) is not bool:
        raise ValueError("invalid now/sample completeness")
    if not isinstance(signals, (list, tuple)) or not isinstance(engagement, (list, tuple)):
        raise ValueError("bounded list/tuple inputs required")
    if len(signals) > MAX_SIGNALS or len(engagement) > MAX_ENGAGEMENT:
        raise ValueError("aggregate input cap exceeded; partition/supply bounded sample")
    diagnostics = Counter({k: 0 for k in (
        "invalid_signals", "future_signals", "older_revision_rows", "conflicting_current_members",
        "same_revision_replays", "tombstoned_members", "unsupported_restorations",
        "invalid_engagement", "future_engagement", "noncurrent_engagement", "pre_revision_engagement",
        "older_engagement_rows", "conflicting_engagement", "same_engagement_replays")})
    current = choose_revisions(signals, now, diagnostics)
    snapshots = choose_engagement(engagement, current, now, diagnostics)
    groups = defaultdict(list)
    for row in current:
        groups[scope_key(row["server"])].append(row)
    result = []
    for scope in sorted(groups):
        items = groups[scope]
        published = [r for r in items if r["published_at"] is not None]
        unknown_publication = len(items) - len(published)
        windows = {}
        for duration in WINDOWS:
            visible = [r for r in published if now-duration < r["published_at"] <= now]
            prior = [r for r in published if now-2*duration < r["published_at"] <= now-duration]
            windows[f"{duration//3600}h"] = window_summary(visible, prior, snapshots, now, duration)
        reasons = []
        for name, count in (("1h", 3), ("6h", 5)):
            if windows[name]["signals"] >= count and windows[name]["channel_count"] >= 2:
                reasons.append(f"activity_threshold_{name}")
        result.append({"server": {"world": scope[0], "key": scope[1]} if scope[0] != "unknown" else None,
                       "current_members": len(items), "unknown_publication_signals": unknown_publication,
                       "outside_48h_signals": sum(r["published_at"] <= now-172800 for r in published),
                       "windows": windows, "watch": bool(reasons), "watch_reasons": reasons})
    return {"method": "signal_scope_activity_v1", "as_of": now,
            "sample": {"complete_declared": sample_complete, "bounded": True,
                       "signal_rows": len(signals), "engagement_rows": len(engagement)},
            "diagnostics": dict(diagnostics), "scopes": result, "publication_ready": False}
