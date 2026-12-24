# B1 EventStore — offline EventV1 reference

Pinned contract: C0 commit `f9334d03ae88c4e72321c9e6f0952315cf43dd18`, `contracts/SIGNAL-EVENT-V1-RU.md`. This is an in-memory shadow reference, not the production collector. Standard library only. No source bodies, real names, external requests or model calls. No automatic publication.

## API

```python
from events import EventStore
store = EventStore()
store.ingest(signal_v1, now=100, object_key=None)
store.propose(left_ref, right_ref, relationship="native_reply",
              evidence_refs=["evd:abc"], verified=True, now=100)
store.merge(left_ref, right_ref, relationship="native_reply",
            evidence_refs=["evd:abc"], verified=True, now=100)
store.split(event_id, [left_ref], now=101)
events = store.events()        # strict EventV1 including withdrawn anchors
live = store.events(False)     # current/review only
redirects = store.redirects()  # redirects from historical anchor ids to current event
restarted = EventStore.load(store.dump())
```

* Each signal is exactly SignalV1. Ref is exactly source_id, message_id, revision. Operation clocks must be monotonic integer seconds, and publication time cannot exceed observation time or now. Unknown publication remains null. Optional object_key is an opaque validated identifier from a source-native adapter; it is compared only with an exact shared server scope.
* A first accepted signal receives its own stable ID, SHA256 of compact JSON `["event.v1", source_id, message_id]` first 32 lowercase hex characters. First accepted anchor wins merged components, not hype, score, order of merge arguments or recent text. Historical anchor rows are withdrawn with redirect metadata outside EventV1. No redirect chains.
* `propose` is read-only. `merge` only accepts current exact revisions and the source adapter's explicit verification of native_reply/native_link/scoped_object, with at least one supplied current endpoint evidence ref. Scoped object requires equal non-null object keys. Equal nickname/text/hash, even when verified=True, never suffices. The trust boundary is upstream: B1 checks that the refs exist in the exact endpoint signals; it does not authenticate a source or read the underlying evidence. Don't pass verified=True for heuristic joins or simply because a post cites an actor. Unknown scope/time abstains.
* Scope must match exactly (world and key), known conflicting objects reject, and publication span must fit a conservative 30-day window across the entire linked component (not only two endpoints). A follow-up after 3 days can merge with exact attested relation. Time bound is a staging policy, not proof; later follow-ups stay separate for review. Component members and unique evidence bounded to 200, conflict rows <=40; overflowing joins fail closed rather than silently dropping data. Known invalid verified merges mark current scope/time/object conflicts only where capacity permits. Fuzzy proposals don't mutate.
* Active/edited revision strictly increasing, duplicate content same revision deterministic. Same-revision differing payload rejected (no latest wins). Repeated observations/hype for same content at same revision remain duplicate here; engagement/hype updates are owned by A1. A deletion is terminal even if a later active revision arrives (explicit restoration is NOT implemented). Tombstone retains revision watermark and no text hash/evidence. Accepted edits/deletions remove old incident links/conflicts and rebuild components; changed signals and affected neighbors become review; no old evidence refs remain current. The updated signal can rejoin only through a fresh attested exact revision relationship.
* `split` removes **all** crossing links to a proper subset. Old anchors are restored rather than minted. Audit result includes removed exact link operations, individually replayable to reverse if revisions still match. Edits also invalidate incident links automatically; original operations survive in the journal for historical inspection, not publication. Source revisions, merge, split, changed event IDs, redirect adds/removals are recorded. No-op duplicate/stale/rejected operations don't enlarge journal; known scoped conflicts can be journaled.
* `dump` is canonical JSON with version and operations; load reconstructs state by replay and compares deterministic outcomes. It detects mismatched payload/results, but is not cryptographic authentication, disk locking, atomic disk writing or DB transactional durability. Caller must use trusted storage. Never expose raw journal in public UI.
* Event scores are max observed signal hype only, never confidence. Confidence/news_value null, new_claim_refs empty, publication_ready false. Review is sticky by design; downstream case verification has to clear it using an independently reviewed mechanism, not automatically by new popularity.
* Offline reference scans all signals/components and keeps history in memory. No archive/cap/compaction yet; don't enable on live collectors. C2 must establish bounded durable indexes, transactional writes and retention (including durable tombstone watermark), runtime integration must use default-off shadow. Journal contains minimal metadata but still needs restricted access / retention.

## Tests

`cd /tmp/arz-b1 && PYTHONPATH=. python -m unittest discover -s tests/events -v`

Synthetic tests cover stable IDs, idempotent replay, edit/delete invalidation, stale delivery, terminal tombstones, cross-server/world, unknown times, long follow-ups, transitive time/object drift, exact refs, unverified/fuzzy abstention, merge/split reversal, tamper mismatch, strict input validation and pinned JSON Schema. 20/20 passed locally (schema available). Cost $0. No production verification or deployment.

### Late source-native object proof

`propose(..., relationship="scoped_object", object_key="object.example", verified=True)` and `merge(...)` optionally accept a newly discovered opaque shared object ID. It is permitted only on scoped_object relationships, only with current exact refs, evidence, matching known scope/time and no conflicting endpoint or entire component object IDs. A proposal/unverified/rejected merge cannot bind an object. On accepted merge, both endpoint keys become bound by the current link; the journal contains object_key for exact replay. This permits a later native-link enrichment without future prebinding. Source-native ingest keys remain separate from link-derived keys; replay of an identical earlier signal stays idempotent. Split or edit invalidates the link-derived binding unless another current accepted link still provides it. `signals()` returns current SignalV1 rows including tombstones, defensive copies. The extra four tests cover late proof, no prebind, conflicts, replay, getter, and edit invalidation. Updated test total: 24/24.
