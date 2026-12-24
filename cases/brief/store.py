"""Temporary/offline CaseV1 store. Never initialized by production app."""
from __future__ import annotations
import copy, json, sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from . import digest, validate_packet

class CaseStore:
    def __init__(self, path):
        self.path=Path(path)
        with self._db() as c:
            c.executescript('''CREATE TABLE IF NOT EXISTS case_current(
                case_id TEXT PRIMARY KEY, revision INTEGER NOT NULL, input_digest TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS case_revisions(
                case_id TEXT NOT NULL, revision INTEGER NOT NULL, input_digest TEXT NOT NULL,
                payload TEXT NOT NULL, PRIMARY KEY(case_id,revision));''')
    @contextmanager
    def _db(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as connection:
            with connection:
                yield connection
    def put(self, packet, current_tokens):
        p=copy.deepcopy(packet);validate_packet(p,current_tokens)
        expected=digest({k:v for k,v in p.items() if k not in ('as_of','revision','input_digest')})
        if p['input_digest']!=expected:raise ValueError('case_digest_mismatch')
        with self._db() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT revision,input_digest FROM case_current WHERE case_id=?',(p['case_id'],)).fetchone()
            if row and row[1]==expected:
                current=json.loads(c.execute('SELECT payload FROM case_revisions WHERE case_id=? AND revision=?',(p['case_id'],row[0])).fetchone()[0])
                validate_packet(current,current_tokens)
                return current
            p['revision']=row[0]+1 if row else 1
            c.execute('INSERT INTO case_revisions VALUES(?,?,?,?)',(p['case_id'],p['revision'],expected,json.dumps(p,ensure_ascii=False,sort_keys=True)))
            c.execute('INSERT INTO case_current VALUES(?,?,?) ON CONFLICT(case_id) DO UPDATE SET revision=excluded.revision,input_digest=excluded.input_digest',(p['case_id'],p['revision'],expected))
            return p
    def read_current(self, case_id, current_tokens):
        with self._db() as c:
            row=c.execute('SELECT r.payload FROM case_current n JOIN case_revisions r ON r.case_id=n.case_id AND r.revision=n.revision WHERE n.case_id=?',(case_id,)).fetchone()
        if not row:return None
        p=json.loads(row[0])
        # Immediate refusal of stale documents; old history never promoted.
        if p['input_digest']!=digest({k:v for k,v in p.items() if k not in ('as_of','revision','input_digest')}):raise ValueError('stored_case_digest_mismatch')
        return validate_packet(p,current_tokens)
