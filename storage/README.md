# C2 — storage safety and synthetic durability prototype

Base: 7a9552bd985a9a149104c7a7c999d532ae41f0be. Offline only.
No app replacement, production config, scan of production disks, archive deletion,
actual old archive processing, network, or paid API.

## Existing code audit

At the pinned `app.py`, `archive()` selects up to 2,000 messages ordered by ts,
writes gzip to a temp path, fsyncs the file, renames it, deletes rows by chat/id,
cleans orphan tables and increments a counter. The archive path uses time_ns.
The maintenance caller checks memory and free disk >8 GiB and invalidates a
2-second capacity cache while archiving. Problems:
* no pre-write bound for UTF-8 JSON rows, compression expansion, temporary
  space, WAL/index/journal growth or concurrent media/jobs; max row count is
  not a byte/memory cap;
* disk free is checked before rather than after planned growth; archive may
  exceed 5 GiB DATA even if collection is paused;
* rename lacks directory fsync, exact gzip content verification and durable
  idempotency identifier; retry after crash may make duplicate archives;
* DB deletion identifies only chat/id, not immutable revision / exact row
  digest; a concurrent correction risks deleting a change not in the archive;
* DB deletion does not necessarily reclaim the SQLite main file; VACUUM or
  checkpoint may require extra free scratch space or block workers;
* orphan cleanup can remove context required for revision/event recovery,
  and attachment cleanup/archived context references need a separate audit.
* DATA scan counts logical file size, skips vanished files and may follow
  links; cache and concurrent writers mean a snapshot alone cannot enforce cap.

## APIs

```python
from storage import scan_data, archive_reservation, decide, retention_candidates

snap = scan_data(fixture_directory)
reserve = archive_reservation(
    raw_bytes=serialized_utf8_jsonl_bytes,
    row_count=len(rows),
    db_growth_bytes=caller_proven_worst_case_sqlite_bytes,
    other_inflight_bytes=other_reserved_writes,
)
verdict = decide(snap, reserve, previously_paused=False)
```

`scan_data`: all regular files beneath root, including DB, WAL, SHM, archives,
temp media, cache, orphan files: max(logical, allocated) per file. Hardlinks
may double-count conservatively. No symlinks, special files or foreign
filesystem entries; unreadable/vanishing paths fail closed. Inventory is
bounded to 200k entries. This is a scan, not a lock. It cannot prevent
noncooperating external file changes, and allocation accounting varies by
filesystem (e.g. compressed filesystems and filesystem-wide metadata).
Never lower cap admission based on hypothetical post-archive DB savings.

`archive_reservation`: rows 1..2,000, raw JSONL 1..16 MiB; writer row <=256
KiB. Conservative gzip bound raw + raw/16 + 64 KiB, above zlib compressBound
plus gzip wrapper. Adds 2 MiB metadata/allocation margin, caller-proven DB
growth bound and all other in-flight reserved bytes. A caller that cannot
bound DB growth must not admit the DB mutation; passing 0 is only justified
for no DB writes (as synthetic writer below). Admission computes cap/free
floor **after** reserved growth: <=5 GiB DATA and >=8 GiB filesystem free.
Pressure pauses ingest at 128 MiB data headroom or 256 MiB free-floor
headroom; resume only after 256 / 512 MiB respectively (hysteresis).
Archive is allowed in watermark pressure only if hard constraints pass.
If a real filesystem fills or has insufficient reservation, defer; do
not delete existing archives to make room.

All writers must reserve under a common cross-process admission lock and
refresh the scan immediately before modifying state. Reserve against peak
simultaneous temporary and durable output, WAL and scratch growth; release
reservation only after durable completion or observed cleanup. Synthetic
writer hardlinks temp and final on the same filesystem, so one allocation,
not two independent copies. If production chooses a copy protocol instead,
reserve both copies. Unknown or exhausted budget means backpressure, not
retention bypass.

## Fixture-only durable writer

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from storage import write_fixture_archive

with TemporaryDirectory() as path:
    root = Path(path)
    (root / ".archive-fixture").write_text("fixture")
    result = write_fixture_archive(
        root,
        [{"mode":"synthetic_fixture","fixture_id":"fixture-a","revision":1,"payload":"synthetic"}],
        mode="synthetic_fixture", db_growth_bytes=0,
    )
```

Only run where 8 GiB free floor can be respected. Tests explicitly mock
capacity admission because local /tmp is smaller; actual filesystem fault
handling and real synthetic gzip/fsync/link/replay are exercised. This is not
a VPS free-space measurement.

Writer refuses unmarked roots and nonfixture rows, imposes byte and row caps,
rejects duplicate keys. Deterministic canonical JSONL sorted by fixture
ID/revision; SHA256 names archive. Temp file is fsynced and verified (exact
decompressed bytes, bounded streaming CRC/trailer validation), published via
atomic same-filesystem no-clobber hardlink, parent directory fsynced, final
archive verified again. Replays verify existing target and sync directory;
mismatched/corrupt target is never overwritten. No DB connection or deletion
code exists. Returns a receipt only after durable re-verification.
Ordinary faults clean only the temporary file created by that invocation;
a process crash/power cut may leave orphan temps, which remain charged to
inventory. No automatic broad temp cleanup.

## In-memory SQLite fixture transaction

`archive_and_prune_fixture(conn, root, rows, db_growth_bytes=...)` in
`storage.fixture_db` accepts only an idle SQLite in-memory connection, with
no attached databases and explicitly named fixture tables (test schema in
`tests/storage/test_fixture_db.py`). First obtains and verifies durable fixture
archive, then BEGIN IMMEDIATE, checks the current revision, exact payload and
nondeleted state, performs guarded delete for unchanged fixture rows, and
commits receipt and deletions atomically. Missing rows, edits, tombstones and
payload conflicts stay untouched. Crash/fault injection after archive, before
receipt, before commit and after commit exercises rollback and idempotent
replay; no raw payload or filenames in the returned per-reason diagnostics.
This is not a real concurrent SQLite or power-loss benchmark; the between-steps
hook models a later edit and the in-memory transaction models atomicity only.
Production must add actual revision/lifecycle dependencies, real database
fsync settings and disk-backed restart tests.

## Production integration gate (future; not implemented)

1. Snapshot a bounded batch at exact immutable revisions, deterministic ID +
   serialized row digest. Store only permitted data. Include lifecycle
   metadata needed for replays and evidence dependencies, no new profiling.
2. Under shared writer/admission lock reserve output + known worst-case DB WAL,
   indexes, counters and any cross-process writes; defer if no defensible upper
   bound can be computed. The 2 MiB margin is not a substitute for that bound.
3. Archive outside a long write transaction if needed, with durable journal
   state. Archive bytes/manifest must be durable and verified before DB
   mutation. Reuse verified existing archive by content ID on crash/retry.
4. Begin short IMMEDIATE transaction and compare exact row identity + revision
   + digest against archived batch (CAS). Skip any changed/missing row rather
   than deleting it. Keep archive journal + row deletes + counters atomic,
   including handling of partial CAS matches; retry cannot double-count;
   interrupted steps do not imply commit. Test crash/restart boundaries with
   fixture SQLite before live deployment. No real DB rows are removed by this lab.
5. Do not automatically drop lifecycle/tombstones, evidence, linked context or
   orphan media until reference dependencies are proven absent in retained
   hot/cold archives. SQLite/WAL may stay large after deletion: schedule
   checkpoint/incremental vacuum only after measurement and separate peak
   scratch reservation. Do not run full VACUUM near cap.
6. Audit filesystem fsync semantics (local Linux filesystem), actual SQLite
   journal mode and synchronous settings, archive restore integrity, and
   reserved writer integration for every collector/worker before enabling.
   Test at cap and on ENOSPC, concurrent edit, crash and full backup restore.

## Retention policy

`retention_candidates(manifests, now=..., age_seconds=...)` is strictly dry-run.
Manifest requires archive ID, bytes, created_at, verified/pinned, backup
verified, backup_outside_data, nonempty backup_proof. Only expired, unpinned,
verified archive with claimed verified external backup is a candidate. These
flags are caller assertions, not actual backup verification. All candidates
explicitly report deletion_allowed=false; potential_bytes is informational.
Before any actual retention deletion: separately define horizon/backup scope,
verify complete manifest/hash + independent restore outside capped DATA,
protect references and legal holds, show exact candidate set/size/recovery
path to owner, receive explicit approval, then separately implement audited
bounded deletion. No deletion of old user archives in this prototype.

```sh
PYTHONPATH=. python -m unittest discover -s tests/storage
```

`estimate_message_batch` (`storage/estimate.py`) reads only SQLite aggregate
length/type information from the existing messages schema, with a bounded
oldest-first batch and conservative JSON UTF-8 escape bound. It does not return
message contents. `archive_admission_preview` requires caller-proven bounds
for both database growth and concurrent reservations; unknown bounds block.
Even an admitted preview returns `can_mutate=False`. No live archive call is
wired to this prototype.
