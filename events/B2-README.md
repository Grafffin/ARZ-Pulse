# B2: source-native link verifier (offline reference)

Base `7a9552bd985a9a149104c7a7c999d532ae41f0be`. This adapter runs on normalized, synthetic, already-observed public game-event records. It never discovers, downloads, parses live pages, accesses private profiles, resolves people, changes sources, publishes or calls models. It is not a production ingestion adapter.

## Contract

```python
from events.source_links import verify_source_link
result = verify_source_link(source, target, observation, now=1000000)
if result["status"] == "eligible":
    store.merge(**result["merge_args"])
```

- `source`, `target` each contain exactly `signal` (SignalV1), `platform` (youtube/forum/telegram/official_help), `url` (canonical already observed), `enabled`, `public`, `current` (explicit booleans), `source_scope` (opaque native source identity key, e.g. verified channel/peer/section mapping).
- `observation` contains `kind`, `source` and `target` exact refs (source_id/message_id/revision), `source_url`, `citation_url`, `evidence_ref` (must occur on source's exact revision), `checked_at` timestamp, `verifier_state`, `source_scope`, `target_scope`. No text or names. `verified_current` is an explicit trusted source-native adapter verdict, not a model prediction or claim that the cited event occurred. Source index must prove origin URL, public scope, enabled status, revision, observation freshness, and citation evidence binding. Both source and target revisions must be current and checked_at must not predate either observation. If target arrives later, obtain a fresh local relation check against both current records.
- Source-native identities use provider remote message IDs: YouTube video ID, forum thread ID for thread URL or post ID for post URL, Telegram message ID, official help article ID. URL syntax is canonical, strict HTTPS hosts and paths, no userinfo, fragment, query or slash variants (except exact YouTube v=). This verifier does not normalize or expand URLs. Upstream can normalize only using already-observed native facts.
- Result is bounded: status eligible/candidate/blocked; reason; reach_only; independent_confirmation=false; claim_verified=false; publication_ready=false; merge_args (or null). Eligible B1 native_link/native_reply args contain exact refs and verified source evidence. No object_key or confidence assignment. B1 independently checks current revision, scope, link and component bounds.

## Existing inputs and trust gaps

| Existing app.py layer | B2 handling |
|---|---|
| youtube_forum_citations + youtube_description_check (current exact rev, fresh matching checked/state ok, enabled external_refs) | `youtube_forum_citation`. Exact canonical thread or exact canonical thread/post target only. Post-only URL is candidate until thread membership can be independently proven and canonicalized by upstream. Thread citation cannot silently stand in for a specific reply. Existing helper's same_thread_reference is not exact post confirmation. |
| youtube_official_citations + description_check state ok | `youtube_official_citation`. Exact official help article or official arizona_rpcom Telegram post. Current target required; matching URL is a pointer, not claim proof. |
| editorial_tg_pointers | `editorial_tg_pointer` stays candidate: manual editorial selection and event/message revs do not by themselves prove source-native relation. |
| editorial_tg_references / exact forum URL within current public TG | `telegram_forum_citation` only if source-native exact citation has independently verified current scope/revision/evidence. |
| official_tg_reply_observations + knowledge_documents lifecycle/current token | `telegram_direct_reply`: same exact channel handle, trusted source scope/peer and source_id, lower parent message ID with nonfuture publication. Adapter must ensure reply header was local, non-forward, non-forum/non-cross-peer, not conflicting same-version data, and exact revision/body digest/current token. Missing/stale source body or unknown observation is candidate, not a reply. |
| Similarity, name match, possible link, repost | candidates only. Repost reach-only. Same-origin exact relation can group coverage but never increase independent certainty. Unknown origin not independent evidence. |

Known required server scopes are exact world+key; broad/unknown scope stays candidate. Different servers block, publication times are known or candidate, max event span 30 days. Link observation freshness 28 days, in line with existing YouTube cache TTL; later reopening requires re-observation by upstream, not live lookup here. No chronological fabrication.

## Verification

`cd /tmp/arz-b2 && PYTHONPATH=. python -m unittest discover -s tests/events -v`

18 synthetic tests passed; includes exact forum/official/TG reply positives, scope/identity/canonical URL mismatches, stale or deleted/revised/disabled records, unknown time/scope, cross-channel replies, source-only citation proof, heuristic/manual/repost abstention, same-origin reach, no side effects and strict shape. No external requests, cost $0. Integration still requires a separately approved fixture-backed source snapshot adapter, storage constraints/review and default-off shadow validation; no live activation.
