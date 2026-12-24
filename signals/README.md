# A1: SignalV1 scope activity (fixture-only)

Prerequisite C0 contract, base f9334d03ae88c4e72321c9e6f0952315cf43dd18.
Pure stdlib; no I/O, production wiring, API, models, raw message body,
game identity lookup, fact inference, or event clustering.

```python
from signals import aggregate_signals
summary = aggregate_signals(
    signal_rows, engagement_rows,
    now=1798094957, sample_complete=False,
)
```

Inputs are list/tuple of SignalV1 and signal.engagement.v1 objects respectively;
`now` is fixed UTC Unix seconds. Never pass a live dataset to this preliminary
stand without subsequent integration/retention review. The default declares
an incomplete bounded sample, not a complete population, and permits only actual
observations. Caller can explicitly set `sample_complete=True` if independently
established. More than 20,000 signal rows or 40,000 engagement snapshots raises
rather than silently truncating. Caller is responsible for preserving revision
history/tombstones across retention and replay (this pure function is not a store),
supplying prior-window data, and validating scoped evidence references. Invalid
or out-of-time rows are explicitly counted and skipped; source text, users,
nicknames, detailed evidence and raw metrics are not emitted.

The output contains one activity summary per **exact server scope** (world and
key), and a separate null/unknown scope. No cross-scope merge. It describes
activity across a whole scope, not a particular event; unrelated topics may
contribute to activity. B1 alone may map already confirmed links into events.
There is no confidence score and `publication_ready` is always false.

- A message key is (source_id, message_id). Maximum visible revision as of
  fixed now is selected; identical current-revision reobservations are
  deduplicated, same-revision differing payloads are quarantined. Known
  tombstones exclude the member regardless of stale older replay. Higher
  active following known deletion is excluded because C0 has no restoration
  operation. Unsupported restoration counted separately.
- Windows: (now-window, now] for 1h/6h/24h; corresponding prior window
  (now-2*window, now-window]. Publication timestamps drive window membership.
  Null publication stays unknown and is not substituted with observation time.
  Old/outside 48h current members are separately counted.
- Channels are distinct source_id only (one source ID may not be a physical
  unique channel). Known origin groups count distinct supplied IDs; null
  origin is an unknown member count. Even different supplied origins or
  channels are not proof of independence.
- Exact normalized hashes count repeated copies and distinct cross-channel
  copy groups. They're not semantic similarity, provenance proof, or a
  reason to merge events: distinct context can share identical hash.
- Supplied hype score max/mean and coverage are separate from **textual**
  novelty ratio against the supplied prior window. Neither is reliability,
  confidence, or proof. Missing prior coverage can inflate novelty; read it
  in conjunction with sample/prior counts.
- Short/low-score signals are not screened before aggregation. A provisional
  watch flag is true on ≥3 current signals from ≥2 source IDs in 1h or ≥5
  from ≥2 in 6h; this merely describes activity and has no verification
  consequence. Watch thresholds are not tuned on real events.
- Engagement chooses latest snapshot with observed_at <= now and >= first
  observed time of current revision, exact revision membership only.
  Same-timestamp inconsistent snapshots excluded; equal snapshots deduplicated.
  Each metric is a known count, unknown count and sum of supplied measurements;
  no known metrics yields null total, measured zero yields 0. Views/reactions/
  comments include potentially overlapping audiences; sums are **not** reach
  or distinct people. Latest measurements are as of now, not necessarily
  measured in the published window; no growth rate inferred.

Offline test:
```sh
PYTHONPATH=. python -m unittest discover -s tests/signals
```
When isolated, set SIGNAL_CONTRACT_DIR=/tmp/arz-k0/contracts. Optional jsonschema
is only used by one contract shape test; pure aggregate itself does not require it.
