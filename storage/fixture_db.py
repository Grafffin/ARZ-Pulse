"""SQLite in-memory transaction experiment. Never accepts a persistent database."""
import sqlite3
from .writer import ArchiveError, write_fixture_archive

def archive_and_prune_fixture(conn, root, rows, *, db_growth_bytes, fault=None):
    """Archive exact synthetic rows, then atomically CAS-delete them and journal.

    Caller supplies an in-memory SQLite fixture with fixture_messages and
    fixture_archive_receipts tables (see tests). Fault callback can simulate
    a concurrent edit between archive and transaction, or crash before commit.
    Real production DB paths/attached schemas are forbidden.
    """
    if not isinstance(conn, sqlite3.Connection) or conn.in_transaction:
        raise ArchiveError("isolated idle fixture connection required")
    if conn.execute("PRAGMA database_list").fetchall() != [(0, "main", "")]:
        raise ArchiveError("only isolated in-memory fixture database allowed")
    if conn.execute("PRAGMA table_info(fixture_messages)").fetchall() == [] or conn.execute(
            "PRAGMA table_info(fixture_archive_receipts)").fetchall() == []:
        raise ArchiveError("fixture tables missing")
    def checkpoint(name):
        if fault is not None: fault(name)
    durable = write_fixture_archive(root, rows, mode="synthetic_fixture", db_growth_bytes=db_growth_bytes)
    if not durable["durable"]:
        raise ArchiveError("durable archive required")
    checkpoint("after_archive_before_transaction")
    digest = durable["sha256_uncompressed"]
    reasons = {k:0 for k in ("matched", "missing", "tombstoned", "revision_changed", "content_changed", "receipt_replay")}
    try:
        conn.execute("BEGIN IMMEDIATE")
        previous = conn.execute("SELECT count_deleted FROM fixture_archive_receipts WHERE digest=?", (digest,)).fetchone()
        if previous is not None:
            reasons["receipt_replay"] = 1
            conn.commit()
            return {"archive_verified":True,"new_rows_deleted":0,"reasons":reasons}
        for row in rows:
            found=conn.execute("SELECT revision,payload,deleted FROM fixture_messages WHERE fixture_id=?", (row["fixture_id"],)).fetchone()
            if found is None:
                reasons["missing"] += 1
                continue
            if found[2] != 0:
                reasons["tombstoned"] += 1
                continue
            if found[0] != row["revision"]:
                reasons["revision_changed"] += 1
                continue
            if found[1] != row["payload"]:
                reasons["content_changed"] += 1
                continue
            cursor=conn.execute("""DELETE FROM fixture_messages WHERE fixture_id=? AND revision=?
                AND payload=? AND deleted=0""", (row["fixture_id"],row["revision"],row["payload"]))
            if cursor.rowcount != 1:
                raise ArchiveError("fixture CAS changed within transaction")
            reasons["matched"] += 1
        checkpoint("after_delete_before_receipt")
        conn.execute("INSERT INTO fixture_archive_receipts(digest,count_deleted) VALUES(?,?)", (digest,reasons["matched"]))
        checkpoint("after_receipt_before_commit")
        conn.commit()
    except BaseException:
        if conn.in_transaction:
            conn.rollback()
        raise
    checkpoint("after_commit")
    return {"archive_verified":True,"new_rows_deleted":reasons["matched"],"reasons":reasons}
