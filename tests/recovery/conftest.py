"""Small SQLite implementation of A's interfaces for isolated contract tests."""

import json
import shutil
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from fastapi import HTTPException, Request

import autoeye
from autoeye.recovery.common import digest, dumps, now, uid

BASE = """
CREATE TABLE owners(id TEXT PRIMARY KEY);
INSERT INTO owners VALUES ('me'),('other');
CREATE TABLE media(id TEXT PRIMARY KEY,owner_id TEXT,kind TEXT,sha256 TEXT,relative_path TEXT,observed_at TEXT,time_basis TEXT,state TEXT,redaction TEXT);
CREATE TABLE media_refs(media_id TEXT,parent_type TEXT,parent_id TEXT,PRIMARY KEY(media_id,parent_type,parent_id));
CREATE TABLE asi_drafts(id TEXT PRIMARY KEY,owner_id TEXT,fields_json TEXT,version INTEGER,expires_at TEXT);
CREATE TABLE areas(id TEXT PRIMARY KEY,owner_id TEXT,case_id TEXT,revision INTEGER,geometry_json TEXT);
CREATE TABLE jobs(id TEXT PRIMARY KEY,owner_id TEXT,kind TEXT,role TEXT,payload_json TEXT,dedupe TEXT,trace_id TEXT,via TEXT,state TEXT DEFAULT 'queued',UNIQUE(owner_id,role,dedupe));
CREATE TABLE alerts(id TEXT PRIMARY KEY,owner_id TEXT,context_type TEXT,context_id TEXT,ref_id TEXT);
CREATE TABLE events(name TEXT,data TEXT);
"""


def owner(request: Request):
    if request.headers.get("x-test-owner") not in ("me", "other"):
        raise HTTPException(401)
    return request.headers["x-test-owner"]


class Core:
    def __init__(self, root):
        self.root = root
        with self.tx() as tx:
            tx.executescript(BASE)
            for file in sorted(Path("autoeye/migrations").glob("02*.sql")):
                tx.executescript(file.read_text())

    @contextmanager
    def tx(self, write=True):
        conn = sqlite3.connect(self.root / "db.sqlite")
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            with conn:
                conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield conn
        finally:
            conn.close()

    def read(self):
        return self.tx(False)

    def enqueue(self, tx, *, owner_id, role, kind, payload, dedupe, trace_id, via="local"):
        tx.execute(
            "INSERT OR IGNORE INTO jobs VALUES(?,?,?,?,?,?,?,?,'queued')",
            (uid(), owner_id, kind, role, dumps(payload), dedupe, trace_id, via),
        )
        return dict(
            tx.execute(
                "SELECT * FROM jobs WHERE owner_id=? AND role=? AND dedupe=?", (owner_id, role, dedupe)
            ).fetchone()
        )

    def handoff(self, tx, *, parent, via, **kw):
        return self.enqueue(tx, owner_id=parent.owner_id, trace_id=parent.trace_id, via=via, **kw)

    def emit(self, tx, *, owner_id, name, entity_id, data, trace_id):
        return tx.execute("INSERT INTO events VALUES(?,?)", (name, dumps(data))).lastrowid

    def put(self, path, *, owner_id, kind, observed_at, time_basis, redaction, ttl_hours):
        mid = uid()
        dest = self.root / (mid + Path(path).suffix)
        shutil.move(path, dest)
        with self.tx() as tx:
            tx.execute(
                "INSERT INTO media VALUES (?,?,?,?,?,?,?,'ready',?)",
                (
                    mid,
                    owner_id,
                    kind,
                    digest(dest.read_bytes()),
                    dest.name,
                    observed_at,
                    time_basis,
                    redaction,
                ),
            )
        return {"id": mid}

    def photo(self, name="rear.jpg", owner_id="me"):
        path = self.root / (uid() + ".jpg")
        shutil.copyfile("fixtures/recovery/" + name, path)
        return self.put(
            path,
            owner_id=owner_id,
            kind="photo",
            observed_at=None,
            time_basis="unknown",
            redaction="original",
            ttl_hours=24,
        )["id"]

    def path(self, owner_id, media_id):
        with self.read() as tx:
            row = tx.execute(
                "SELECT relative_path FROM media WHERE id=? AND owner_id=? AND state='ready'",
                (media_id, owner_id),
            ).fetchone()
            if not row:
                raise HTTPException(404)
            return self.root / row[0]

    def jobs(self, kind):
        with self.read() as tx:
            return [
                SimpleNamespace(**dict(r), payload=json.loads(r["payload_json"]))
                for r in tx.execute("SELECT * FROM jobs WHERE kind=? ORDER BY rowid", (kind,))
            ]


@pytest.fixture
def core(tmp_path, monkeypatch):
    monkeypatch.setenv("AE_ROOT", str(tmp_path))
    monkeypatch.setenv("AE_MODE", "replay")
    monkeypatch.setenv("AE_SESSION_SECRET", "temporary-test-only-secret-32-characters")
    c = Core(tmp_path)
    mod = ModuleType("autoeye.core")
    mod.db = mod.events = mod.media = mod.jobs = c
    mod.auth = SimpleNamespace(owner=owner)
    monkeypatch.setitem(sys.modules, "autoeye.core", mod)
    monkeypatch.setattr(autoeye, "core", mod, raising=False)
    return c


@pytest.fixture
def body(core):
    from autoeye.recovery.service import add_vehicle

    mid = core.photo()
    with core.tx() as tx:
        v = add_vehicle(
            tx,
            "me",
            {"photo_ids": [mid], "features": ["rack", "sticker"], "body": "SUV", "color": "silver"},
        )
    return {
        "vehicle_id": v["id"],
        "origin": {"lat": 37.789, "lon": -122.398},
        "last_seen_at": now(-500),
        "owner_ack": True,
    }
