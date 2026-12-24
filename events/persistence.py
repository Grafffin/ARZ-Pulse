"""P31 durable local EventStore journal snapshot with CAS and replay validation."""
from __future__ import annotations
from contextlib import closing
import hashlib,sqlite3
from . import EventStore

MAX_BYTES=16*1024*1024
def sha(data):return hashlib.sha256(data.encode()).hexdigest()

class LocalEventJournal:
    def __init__(self,path):
        self.path=path
        with closing(sqlite3.connect(path,timeout=10)) as c,c:
            c.execute("CREATE TABLE IF NOT EXISTS fixture_event_store(id INTEGER PRIMARY KEY CHECK(id=1),generation INTEGER NOT NULL,payload TEXT NOT NULL,digest TEXT NOT NULL)")
            raw=EventStore().dump()
            c.execute("INSERT OR IGNORE INTO fixture_event_store VALUES(1,0,?,?)",(raw,sha(raw)))
    def _decode(self,row):
        generation,raw,checksum=row
        if not isinstance(raw,str) or len(raw.encode())>MAX_BYTES or sha(raw)!=checksum:raise ValueError("journal_integrity")
        store=EventStore.load(raw)
        if any(not s["source_id"].startswith("fixture:") for s in store.signals()):raise ValueError("fixture_journal_only")
        return generation,store
    def load(self):
        with closing(sqlite3.connect(self.path,timeout=10)) as c:
            return self._decode(c.execute("SELECT generation,payload,digest FROM fixture_event_store WHERE id=1").fetchone())
    def save(self,store,expected_generation):
        if not isinstance(store,EventStore) or type(expected_generation) is not int or expected_generation<0:raise ValueError("invalid_journal_write")
        raw=store.dump();self._decode((expected_generation,raw,sha(raw)))
        with closing(sqlite3.connect(self.path,timeout=10,isolation_level=None)) as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                row=c.execute("SELECT generation,payload,digest FROM fixture_event_store WHERE id=1").fetchone()
                generation,old=self._decode(row)
                if generation!=expected_generation:c.rollback();return None
                if raw==row[1]:c.rollback();return generation
                # No unrelated replacement, rollback or journal rewrite.
                if store.journal[:len(old.journal)]!=old.journal:raise ValueError("not_append_only")
                c.execute("UPDATE fixture_event_store SET generation=?,payload=?,digest=? WHERE id=1",(generation+1,raw,sha(raw)))
                c.commit();return generation+1
            except BaseException:c.rollback();raise
