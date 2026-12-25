"""Synthetic fixture archive durability experiment; never removes database rows."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
import stat
from .policy import (MAX_ROWS, MAX_RAW, MAX_ROW, decide, scan_data, archive_reservation)

class ArchiveError(RuntimeError):
    pass

def _encode(rows):
    if not isinstance(rows, (list, tuple)) or not 1 <= len(rows) <= MAX_ROWS:
        raise ArchiveError("batch size outside bounds")
    blobs = []
    seen = set()
    size = 0
    for row in rows:
        if (type(row) is not dict or set(row) != {"mode", "fixture_id", "revision", "payload"}
                or row["mode"] != "synthetic_fixture" or not isinstance(row["fixture_id"], str)
                or not row["fixture_id"].startswith("fixture-") or len(row["fixture_id"]) > 128
                or type(row["revision"]) is not int or row["revision"] < 1
                or not isinstance(row["payload"], str)):
            raise ArchiveError("only explicit synthetic fixtures are allowed")
        key = (row["fixture_id"], row["revision"])
        if key in seen:
            raise ArchiveError("duplicate fixture key")
        seen.add(key)
        if len(row["payload"]) > MAX_ROW:
            raise ArchiveError("row too large")
        raw = (json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)+"\n").encode("utf-8")
        if len(raw) > MAX_ROW or size + len(raw) > MAX_RAW:
            raise ArchiveError("batch byte limit exceeded")
        size += len(raw)
        blobs.append((key, raw))
    return b"".join(r for _,r in sorted(blobs))

def _open_regular(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ArchiveError("archive target is not regular")
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise

def _verify(path, expected):
    """Bounded streaming exact compare; all bytes and gzip CRC/trailer consumed."""
    with _open_regular(path) as raw, gzip.GzipFile(fileobj=raw) as f:
        pos = 0
        while pos < len(expected):
            chunk = f.read(min(65536, len(expected)-pos))
            if not chunk or chunk != expected[pos:pos+len(chunk)]:
                raise ArchiveError("archive content mismatch")
            pos += len(chunk)
        if f.read(1):
            raise ArchiveError("archive contains extra decompressed bytes")
        os.fsync(raw.fileno())

def _sync_dir(root):
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def write_fixture_archive(root, rows, *, mode, db_growth_bytes, other_inflight_bytes=0, fault=None):
    """Write and verify one deterministic bounded archive, without DB deletion.

    Caller must supply a newly created isolated fixture directory, no production
    data. Fault callback is fixture-only crash injection, called at milestones.
    """
    if mode != "synthetic_fixture":
        raise ArchiveError("fixture mode required")
    root = Path(root)
    # Explicit marker ensures accidental invocation on a real data root fails.
    # Caller owns creation of isolated temporary directory and marker.
    marker = root / ".archive-fixture"
    if root.is_symlink() or not root.is_dir() or marker.is_symlink() or not marker.is_file():
        raise ArchiveError("not an isolated fixture directory")
    expected = _encode(rows)
    digest = hashlib.sha256(expected).hexdigest()
    target = root / ("archive-fixture-" + digest + ".jsonl.gz")
    def checkpoint(name):
        if fault is not None: fault(name)
    def durable_receipt(reused):
        return {"archive": target.name, "sha256_uncompressed": digest, "raw_bytes": len(expected),
                "rows": len(rows), "durable": True, "reused": reused,
                "database_rows_deleted": 0, "authorization": "fixture_only"}
    # Retrying a durable batch never replaces it and never creates another copy.
    if target.exists() or target.is_symlink():
        _verify(target, expected)
        _sync_dir(root)
        return durable_receipt(True)
    reservation = archive_reservation(len(expected), len(rows), db_growth_bytes=db_growth_bytes,
                                      other_inflight_bytes=other_inflight_bytes)
    verdict = decide(scan_data(root), reservation)
    if not verdict["archive_allowed"]:
        raise ArchiveError("storage reservation blocked")
    checkpoint("before_write")
    fd, tempname = tempfile.mkstemp(prefix=".archive-fixture-", suffix=".tmp", dir=root)
    tmp = Path(tempname)
    try:
        with os.fdopen(fd, "wb") as raw:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed:
                compressed.write(expected)
            raw.flush()
            os.fsync(raw.fileno())
        checkpoint("after_file_fsync")
        if tmp.stat().st_size > reservation.archive_bytes:
            raise ArchiveError("archive exceeded reserved compression bound")
        _verify(tmp, expected)
        checkpoint("after_temp_verify")
        try:
            # Atomic no-clobber. Hardlink same file, not a second data copy.
            os.link(tmp, target)
        except FileExistsError:
            _verify(target, expected)
        checkpoint("after_publish_before_dirsync")
        _sync_dir(root)
        checkpoint("after_publish_dirsync")
        _verify(target, expected)
        checkpoint("after_final_verify")
        return durable_receipt(False)
    finally:
        # Only ephemeral temp created by this invocation, never old archives.
        tmp.unlink(missing_ok=True)
        _sync_dir(root)
