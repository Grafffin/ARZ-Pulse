"""Conservative storage guard. No deletion or production integration."""
from dataclasses import dataclass
from pathlib import Path
import os
import stat
import shutil

MIB = 1024**2
GIB = 1024**3
DATA_CAP = 5 * GIB
FREE_FLOOR = 8 * GIB
HIGH_WATER = DATA_CAP - 128 * MIB
LOW_WATER = DATA_CAP - 256 * MIB
FREE_HIGH_WATER = FREE_FLOOR + 256 * MIB
FREE_LOW_WATER = FREE_FLOOR + 512 * MIB
MAX_ROWS = 2000
MAX_RAW = 16 * MIB
MAX_ROW = 256 * 1024
METADATA_OVERHEAD = 2 * MIB

@dataclass(frozen=True)
class Snapshot:
    data_bytes: int | None
    free_bytes: int | None
    issues: tuple[str, ...] = ()

@dataclass(frozen=True)
class Reservation:
    archive_bytes: int
    db_growth_bytes: int
    overhead_bytes: int
    other_inflight_bytes: int = 0

    @property
    def total(self):
        return self.archive_bytes + self.db_growth_bytes + self.overhead_bytes + self.other_inflight_bytes

def nonnegative(value):
    return type(value) is int and value >= 0

def scan_data(root: Path) -> Snapshot:
    """Count all regular files, conservative max(logical, allocated), no links/mount crossing.

    Never returns a usable snapshot after an unreadable/vanishing/special path.
    Snapshot is not a lock; callers must serialize writers and account for reservations.
    """
    root = Path(root)
    total = 0
    count = 0
    try:
        st = root.lstat()
        if not stat.S_ISDIR(st.st_mode):
            return Snapshot(None, None, ("invalid_data_root",))
        device = st.st_dev
        stack = [root]
        while stack:
            folder = stack.pop()
            with os.scandir(folder) as entries:
                for entry in entries:
                    count += 1
                    if count > 200_000:
                        return Snapshot(None, None, ("inventory_entry_limit",))
                    s = entry.stat(follow_symlinks=False)
                    if s.st_dev != device:
                        return Snapshot(None, None, ("foreign_filesystem",))
                    if stat.S_ISREG(s.st_mode):
                        total += max(s.st_size, getattr(s, "st_blocks", 0) * 512)
                    elif stat.S_ISDIR(s.st_mode):
                        stack.append(Path(entry.path))
                    else:
                        return Snapshot(None, None, ("unsupported_entry",))
        free = shutil.disk_usage(root).free
        return Snapshot(total, free)
    except OSError:
        return Snapshot(None, None, ("inventory_incomplete",))

def archive_reservation(raw_bytes, row_count, *, db_growth_bytes, other_inflight_bytes=0):
    """Worst-case-sized gzip via conservative expansion allowance plus allocation overhead.

    db_growth_bytes must come from a caller's explicit bound, including WAL/journal,
    counters, indexes and concurrent reservations. This policy cannot estimate SQLite
    write amplification from row count alone.
    """
    if not nonnegative(raw_bytes) or not 1 <= raw_bytes <= MAX_RAW:
        raise ValueError("raw archive batch exceeds bounds")
    if type(row_count) is not int or not 1 <= row_count <= MAX_ROWS:
        raise ValueError("row count exceeds bounds")
    if not nonnegative(db_growth_bytes) or not nonnegative(other_inflight_bytes):
        raise ValueError("explicit nonnegative growth and inflight bounds required")
    # More than zlib's compressBound formula + gzip wrapper for bounded payload.
    compressed = raw_bytes + (raw_bytes // 16) + 64 * 1024
    return Reservation(compressed, db_growth_bytes, METADATA_OVERHEAD, other_inflight_bytes)

def decide(snapshot: Snapshot, reservation: Reservation, *, previously_paused=False):
    """Reject unknown, enforce cap/free floor *after* growth, pause new ingest at high water."""
    reasons = []
    if (snapshot.issues or not nonnegative(snapshot.data_bytes) or
            not nonnegative(snapshot.free_bytes)):
        return {"archive_allowed": False, "ingest_allowed": False, "reasons": ["inventory_unknown"],
                "projected_data_bytes": None, "projected_free_bytes": None,
                "reserved_bytes": reservation.total}
    if any(not nonnegative(v) for v in (reservation.archive_bytes, reservation.db_growth_bytes,
                                          reservation.overhead_bytes, reservation.other_inflight_bytes)):
        raise ValueError("invalid reservation")
    projected = snapshot.data_bytes + reservation.total
    free = snapshot.free_bytes - reservation.total
    if projected > DATA_CAP:
        reasons.append("data_cap")
    if free < FREE_FLOOR:
        reasons.append("filesystem_free_floor")
    hard = bool(reasons)
    if projected >= HIGH_WATER or (previously_paused and projected > LOW_WATER):
        reasons.append("data_watermark")
    if free <= FREE_HIGH_WATER or (previously_paused and free < FREE_LOW_WATER):
        reasons.append("filesystem_watermark")
    return {"archive_allowed": not hard, "ingest_allowed": not reasons, "reasons": reasons,
            "projected_data_bytes": projected, "projected_free_bytes": free,
            "reserved_bytes": reservation.total}

def retention_candidates(archives, *, now, age_seconds):
    """Dry-run manifest assessment only: no paths opened, no files removed."""
    if not nonnegative(now) or not nonnegative(age_seconds) or age_seconds == 0:
        raise ValueError("invalid retention horizon")
    if not isinstance(archives, (list, tuple)) or len(archives) > 10_000:
        raise ValueError("bounded archive list required")
    seen = set()
    result = []
    for row in archives:
        if (type(row) is not dict or set(row) != {"archive_id", "bytes", "created_at", "verified",
                "backup_verified", "backup_outside_data", "backup_proof", "pinned"}):
            raise ValueError("invalid manifest")
        ident = row["archive_id"]
        if not isinstance(ident, str) or not ident or ident in seen:
            raise ValueError("duplicate/invalid archive identifier")
        seen.add(ident)
        if not nonnegative(row["bytes"]) or not nonnegative(row["created_at"]):
            raise ValueError("invalid manifest size/time")
        if any(type(row[k]) is not bool for k in ("verified", "backup_verified", "backup_outside_data", "pinned")):
            raise ValueError("explicit verification flags required")
        reasons = []
        if row["created_at"] > now - age_seconds: reasons.append("not_expired")
        if row["pinned"]: reasons.append("pinned")
        if not row["verified"]: reasons.append("unverified_archive")
        if not (row["backup_verified"] and row["backup_outside_data"] and
                isinstance(row["backup_proof"], str) and row["backup_proof"]):
            reasons.append("backup_proof_missing")
        eligible = not reasons
        result.append({"archive_id": ident, "bytes": row["bytes"], "candidate": eligible,
                       "deletion_allowed": False,
                       "reasons": reasons + ["requires_explicit_owner_authorization"]})
    result.sort(key=lambda r: r["archive_id"])
    return {"dry_run": True, "deletion_allowed": False, "candidates": result,
            "potential_bytes": sum(r["bytes"] for r in result if r["candidate"])}
