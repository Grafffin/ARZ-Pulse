# CaseV1 K2: offline contextual evidence adapter

**Status:** synthetic fixtures only; not deployed. Pinned coordinator contract `bbf29933958e7276937cf5f027bcab01ec925f02`. `extract_context(snapshot) -> dict` is deterministic and pure (Python standard library, no file/network/db/model access). It does not search for subjects. It accepts only the explicitly supplied fictional game context tied to the current case. A real provider adapter would require a separate source-policy and verification design; do not remove the synthetic-mode guard as an integration shortcut.

## Input

Top-level keys are exact:

```python
{
    "mode": "synthetic",
    "as_of": 1798092660,          # exact seconds UTC
    "server_key": "pc:fixture",  # already validated game world/server key
    "case_anchor": "fixture:original",
    "subject": {                 # CaseV1 character_ref, not forum/social ID
        "ref": "sub:affected",
        "game_id": "fictional-game-0001", # stable scoped fictional game object ID only
        "alias": None,
        "method": "stable_game_id",
        "evidence_refs": ["evd:identity"]
    },
    "evidence": [ ... ],          # CaseV1 evidence objects
    "observations": [ ... ],      # typed, case-linked records below
}
```

The exact observation keys are `predicate`, `value`, `subject` (case-local `sub:` ref), `game_id`, `server_key`, `case_anchor`, `occurred_at`, `valid_from`, `valid_to`, `evidence_refs`. Times use CaseV1 time objects, including explicit UTC precision and basis; unknown is `{"utc":null,"precision":"unknown","basis":"unknown"}`. All predicates and values use the K0 CaseV1 claim schema: roles, achievements, asset relations, asset valuations, list entries, alias changes, reactions and direct video pointers. Unknown values must be absent or marked missing, not invented. A source's publication or observation time is not substituted for event time.

Each evidence object must use `provider=fixture`, `source_scope=synthetic_fixture`, HTTPS `example.invalid` canonical fixture path, a valid scoped `doc_key`, `revision_token`, `origin_group`, and one of these `locator.kind=structured_field` bindings (with `start=end=null`):

| locator.field | locator.digest |
|---|---|
| `context_identity` | `identity_digest(server_key, case_anchor, subject)` |
| `context` | `context_digest(observation)` |
| `context_authority` | `authority_digest(observation)` |

These helpers hash canonical JSON with SHA256; digest binds scope/event time/value, not the evidence-ref list. They do **not** make a real claim true or authenticate any actual provider. In fixture inputs the identity proof must be a current structured observation for this exact case and game ID. An observation may be a `reported` contextual statement only if current evidence points to its exact typed record. To assert a **verified synthetic** claim, the statement needs explicit `authority=attested_at_event` + `authority_refs` to current separate `context_authority` fixture locators binding the same record, observed no earlier than the event and originating from another fixture origin group. Distinct origin count alone is never upgraded to authority. Opinion/reaction and video pointers remain reported references; reported achievements/list entries remain reported even if a fixture attests the statement.

### Minimal example

```python
from cases.context import extract_context, context_digest, identity_digest
# Use the fixture constructors in tests/context/test_context.py for a complete
# deterministic fixture; they populate the structured locators and timestamps.
fragment = extract_context(snapshot)
```

## Semantics

* Character context (roles/achievements/assets/list entries/alias changes) needs direct case anchor, exact server, exact game ID matching the supplied identity locator, and case subject ref. No nick-only or cross-account matching. No merge across cases. An unresolved subject has only an unknown character identity. Case-level discussions or exact video pointers may attach to this case's explicit anchor with `game_id=None`, not identify a person.
* A declared current held role, ownership, tenancy, listing, price, or included list entry requires a precise `occurred_at == as_of` snapshot or explicit interval `valid_from <= as_of < valid_to`. No open-ended historical inference; an unknown interval on an older point observation creates missing context. Explicit dated transitions (appointment/left, transfer, excluded/expired) are retained as events, not inferred current facts. A subsequent transfer contradicting a still-current owned relation marks the involved claims disputed and blocks valuation; a documented new ownership interval after the transfer can be accepted. A contradictory removal and still-current included entry are similarly disputed. List scope is literal, must be specified; no guessing acronym expansion or broadening beyond its source/explicit server.
* An asset relation is not ownership merely because the subject bid, rented, posted or won an auction. A per-asset value can only follow a current, exact asset ID, fixture-attested ownership relation. Currency is explicit `SA$`, `VC$`, or `AZ`, range uses integer strings and low ≤ high. Comparable-sale price requires stated sample count; fixed price implies equal bounds. Listed price remains labeled listed; currencies stay separate. No total worth calculation, real finance or extrapolation from missing assets.
* An explicit game-ID alias-change observation does not merge identities. Contradictory simultaneous transitions are disputes. No external handles or real identifiers accepted, no history search.
* Reaction is an attributed case-scoped opinion; no vote on guilt. Exact video pointer is metadata only; candidate links or `content_verified=true` are rejected. This stage never loads a video.
* Current evidence with incompatible same-ID contents, multiple current revisions per `doc_key`, or same/later tombstone is rejected. Withdrawn/historical/unavailable source states produce missing, not current facts. Real source lifecycle/revision authorization still belongs to K4. A missing result is not a negative fact.
* Bounded inputs: ≤80 observations, ≤160 evidence rows, reference cardinalities from CaseV1. Invalid top-level mode/shape/size raises ValueError; malformed or unbound individual records produce missing fields. Conflict/merge/output limits fail closed rather than silently dropping refs. No raw post content or unbounded index input.

## Output & K4 integration

Fragment keys match CaseV1: `claims`, `evidence`, `conflicts`, `missing`, `timeline`, `roles`, `assets`, `list_entries`. Claims use deterministic `clm:k2_...` based on typed observation digest and supporting refs; exact duplicates are collapsed, order-independent. Output evidence includes only referenced objects attached to accepted claims (and identity/authority support). Every event's time is explicit, and `roles`, `assets`, `list_entries` are claim-ID arrays, not duplicate facts. All source claims remain distinctly attributed. `state='disputed'` is not verified current context. The caller must merge/dedupe global evidence IDs, validate CaseV1 and semantic cross-refs, source mode, lifecycle, permissions, participant mapping and size bounds before rendering a private card. Do not promote this fixture adapter into a live source, model work, or publishing path. No change to `app.py` or K0 contract is necessary for the offline integration.

## Test

From repository root after coordinated integration:

```sh
PYTHONPATH=. python -m unittest discover -s tests/context
```

The structural schema integration test expects `contracts/case_v1.schema.json` and `contracts/case_v1.synthetic.json`, with optional `CASEV1_CONTRACT_DIR` override when running a K2-only staging directory. It is skipped when `jsonschema` is not installed; all semantic tests use stdlib. Tested: 42/42 locally, including wrong server/case/ID, explicit source digest tamper, missing/ambiguous/expired input, valid interval, conflicting revisions and tombstone, alias conflict, actor role/resolution, transfer/new ownership, rental/bid/list/winner vs ownership, value currency/range/sample, list removal/scope, reaction and video redaction, and structural integration/replay order invariance.
