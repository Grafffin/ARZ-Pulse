# K3 — independent CaseV1 QA (offline)

Pinned source: `bbf29933958e7276937cf5f027bcab01ec925f02`; branch `dot/collector-stability`. This directory contains no source code imports from K1/K2 and no real observations, credentials, identities or API calls. Fixture URLs use `example.invalid`. It is a proposed acceptance suite, not production validation.

## Reproduce

From the repository root, with `jsonschema` already installed:

```sh
python tests/cases/make_fixtures.py
python tests/cases/check_case_v1_quality.py --schema contracts/case_v1.schema.json
python tests/cases/check_adapter_replay.py --schema contracts/case_v1.schema.json
```

The first runner verifies independently specified complete packets against the JSON schema and cross-field invariants. It also runs the validation twice and checks that the packet remained byte-equivalent in canonical representation. Validation must reject at least the specified stable error codes in every negative fixture while all positive fixtures must pass. An unknown claim, evidence, participant, dangling section reference, cycle in authority/supersession graph, verified allegation, verified sanction without an explicit linked authority proof, invalid span, future observation, wrong server, unresolved identity used to assert scoped context, malformed duration, invalid temporal rule comparison, inconsistent supersession, ownership/valuation mismatch, expired list presented as current, hidden unresolved conflict in a draft, and automatic publishing are all critical failures. Positive fixtures include both useful, explicit synthetic decisions and unresolved allegations; rejecting all is not a pass.

`check_case_v1_quality.py` also accepts `--outputs path.json` containing a mapping of these exact fixture IDs to packets if a candidate validator path is being replayed. Its result concerns packet validity only. Import `validate_packet(packet, schema)` to validate a K4-assembled packet without reading any real source. It returns a list of stable internal QA error codes, not editorial assertions.

## Independent adapter acceptance (not run until integration)

`adapter_replay.json` supplies 13 neutral synthetic observation scenarios. K4 must map them into the actual K1/K2 input interface with case-specific scope and independent authority fixture where noted. It must not use expected values as model or adapter input. Generate a JSON mapping of scenario ID to `{ "packet": <assembled CaseV1>, "replay_packet": <second invocation with same fixed time/input>, "reordered_packet": <optional reordering replay> }`.

```sh
python tests/cases/check_adapter_replay.py --schema contracts/case_v1.schema.json --outputs /tmp/k4-synthetic-results.json
```

For r04b, map the zero-based correction_of_observation to the earlier source doc_key and revision_token, and substitute the literal placeholder <canonical old source URL> in both source text and visible text with the earlier exact canonical source URL. Do not inject that link for r04a. The latter must retain both disputed decision claims and an unresolved conflict, never infer supersession from dates alone. The linked positive requires the old upheld claim superseded, new revoked claim verified, exact correction-line digest evidence and the explicit supersedes reference.

The checker validates each assembled packet and tests required/forbidden claim subsets, allowed decision states, no publication, and equal outputs on deterministic replay. Missing output is failure. Record numerator/denominator of all required positives found, false verified claims/identity joins, correct reversals, unknowns, and source refs. Do not classify a research case as unusable just because evidence was incomplete. The positive issued/revoked and explicitly documented fictional rename cases prevent a reject-all implementation from passing. The specification-only run is **not** a K1/K2 acceptance run.

## Results measured at K3

- Complete packets: **42/42** as expected, **13 valid positives**, **29 deliberately invalid negatives**.
- Adapter scenarios: **13** specification-consistency checks; no adapter results generated here.
- All tests run in memory and local files. No dependency installation, no production data, no model calls, no cost. No production changes.

## Important limits

The packet-local checker cannot verify the meaning of a post from its digest/locator, prove the historical authority of the author, establish a real game ID, validate that two source documents are genuinely independent, or determine real-world correctness of a valuation. Those are source- and event-specific checks in ingestion and K4. Historical inclusion in a list is not a current membership status, and a confirmed auction outcome is not ownership. The `rule_not_effective` check requires a known event date and applies only to a purported comparison; it permits honest unknowns. `verified` plus allegation/opinion/source pointer alone is rejected. The confidence-from-copies adapter case only prevents promotion to verified fact; quantitative hype/independence belongs to C0/A1 later. Temporal tests use fixed fixture epochs, not wall-clock or production records. All test scripts are synthetic stand-ins. Rollback: omit this directory and test invocation; no runtime or database effect.
