"""Deterministic, isolated input fixtures for P03; not an implementation oracle.

The JSON states expectations independently of the product. Consumers run the
actual adapter separately and compare its output. Here we only record inputs
in a fresh fixture database and expose a controlled clock.
"""
from __future__ import annotations

from contextlib import contextmanager, closing
from datetime import datetime
import json
from pathlib import Path
import re
import sqlite3
import tempfile
from unittest.mock import patch

PATH = Path(__file__).with_name("master_scenarios.json")
SCHEMA = "arz_master_roadmap_fixture_v1"


def load_suite(path=PATH):
    doc=json.loads(Path(path).read_text(encoding="utf-8"))
    if doc.get("schema") != SCHEMA or doc.get("synthetic") is not True:
        raise ValueError("fixture_only")
    origin=datetime.fromisoformat(doc["epoch_utc"].replace("Z","+00:00"))
    if origin.tzinfo is None:
        raise ValueError("explicit_fixture_clock_required")
    seen=set()
    examples=set()
    for case in doc["scenarios"]:
        ident=case["id"]
        if not re.fullmatch(r"[a-z0-9_]{3,80}",ident) or ident in seen:
            raise ValueError("invalid_case_id")
        if type(case["roadmap_example"]) is not int or case["roadmap_example"] in examples:
            raise ValueError("duplicate_roadmap_example")
        seen.add(ident);examples.add(case["roadmap_example"])
        if not case["steps"]:
            raise ValueError("empty_case")
        prior=-1
        refs=set()
        for step in case["steps"]:
            at=step["at"]
            if type(at) is not int or at <= prior or not isinstance(step["expected"],dict) or not step["expected"]:
                raise ValueError("invalid_clock_or_expectation")
            prior=at
            for observation in step["observations"]:
                ref=observation["ref"]
                if not re.fullmatch(r"[A-Z][A-Za-z0-9]{0,20}",ref) or ref in refs:
                    raise ValueError("duplicate_observation")
                for key in ("relates_to","corrects","authority_ref"):
                    if key in observation and observation[key] not in refs:
                        raise ValueError("unknown_fixture_reference")
                refs.add(ref)
    if examples != set(range(1,8)):
        raise ValueError("required_examples_missing")
    return int(origin.timestamp()),{x["id"]:x for x in doc["scenarios"]}


class Clock:
    def __init__(self, value):
        self.now=value

    def advance(self, value):
        if type(value) is not int or value < self.now:
            raise ValueError("clock_cannot_reverse")
        self.now=value


def _network_disabled(*args,**kwargs):
    raise RuntimeError("fixture_network_disabled")


@contextmanager
def session(epoch):
    # No app import or production environment. Patch only within this scope;
    # unit tests never contact a host or reuse a shared on-disk database.
    with tempfile.TemporaryDirectory(prefix="arz-master-fixture-") as directory:
        path=Path(directory)/"fixture.db"
        with closing(sqlite3.connect(path)) as db, patch("socket.socket.connect",_network_disabled), patch("socket.create_connection",_network_disabled), patch("urllib.request.urlopen",_network_disabled):
            db.execute("CREATE TABLE observation(ref TEXT PRIMARY KEY,stamp INTEGER NOT NULL,payload TEXT NOT NULL)")
            yield db, Clock(epoch), path


def replay_inputs(case, epoch):
    """Return observed input checkpoints, NOT claims, decisions or test pass."""
    checkpoints=[]
    with session(epoch) as (db,clock,_):
        for step in case["steps"]:
            clock.advance(epoch+step["at"])
            with db:
                for row in step["observations"]:
                    db.execute("INSERT INTO observation VALUES(?,?,?)",
                               (row["ref"],clock.now,json.dumps(row,ensure_ascii=False,sort_keys=True)))
            checkpoints.append((clock.now,tuple(x[0] for x in db.execute("SELECT ref FROM observation ORDER BY stamp,ref"))))
    return checkpoints
