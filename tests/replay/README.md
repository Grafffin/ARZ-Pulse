# Q1 radar independent offline replay
Base C0 contracts. All signals, anchors, evidence identifiers and source IDs are fictional. No network, models, deployment or real data. This is **not** a test of A1/B1 until actual output is supplied.

```sh
python tests/replay/make_specs.py
python tests/replay/check_replay.py --contracts contracts
python tests/replay/check_replay.py --contracts contracts --outputs /tmp/q1-actual.json
```

12 scenarios, 20 timed steps: short low-score linked burst, 10 copies, null origins, two servers, tombstone and stale older revision, material correction, changing lead, explicit day-four follow-up, restart, unknown publication/engagement vs literal zero, unverified textual similarity, high hype without proof. Singletons may be retained provisional watch anchors, but cannot themselves alert/verify/draft. Current signals include tombstones; current event membership excludes tombstones. Removed events preserve withdrawn event ID for audit. For the linked burst, the candidate must alert at the eligibility time or afterwards. No other fixture qualifies an alert. EventId hash exact contract. Synthetic links are native reply or explicit shared object only where verified and compatible. An explicitly linked compatible day-four follow-up may join the older anchor even when the latter falls outside hot windows.

Integration mapping: input each scenario's ordered steps `now,signals,links,engagement,restart` to actual modules, **never expect**. Links contain exact member keys as triples, kind, object_id and verified synthetic evidence flag. Preserve processing order for first accepted anchor; restart from persisted state at indicated step; replay the whole scenario independently from its original empty state, in identical input order. Output:

```json
{"scenario-id":{"steps":[{"signals":[],"events":[],"engagement":[],"aggregates":{"1h":{"current_signal_count":0,"known_origin_count":0,"unknown_origin_count":0,"repeated_copy_count":0,"source_count":0}},"alerts":[]}],"replay_steps":[]}}
```

Signals/events/engagement use published schema objects, engagement projected as cumulative observed snapshots. Aggregate fields are normalized projection names, not mandated runtime API names; mapping may translate actual fields, never infer missing values from expected results. Windows are based on known publication times (unknown publication must stay null and be stored separately, not substituted); repeated_copy_count is excess same normalized hash among current published signals. Unknown origin count is number of signals with null origin. Alert entries are observed event notifications in this synthetic candidate channel, `event_id,observed_at`. Candidate detection latency is timestamp difference from eligibility; p50/p90 nearest rank, sample count reported. It does not measure server/network/processing latency. 

Acceptance: all scenarios pass, no false merge/split member pairs, no duplicate event IDs, recall 1/1 eligible synthetic alert, no verification/new claim refs/draft/publication based only on popularity, no unknown-to-zero coercion, exact active member refs, no stale evidence, revisions advance only for changed event state, anchor and first_seen stable, restart/replay deterministic. Scope/time/evidence safeguards are packet-local; no proof of real source truth. Test expects stable replay on fixed timestamps, not wall-clock equality. No thresholds are tuned on these fixtures.
