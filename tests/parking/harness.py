"""Contract stand-ins only for isolated parking tests. Never loaded by the application."""

import hashlib
import importlib
import json
import shutil
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType, SimpleNamespace

from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

import autoeye.parking
from autoeye.parking import sources
from autoeye.parking.common import dumps, offset, stamp, uid

SCHEMA = """
CREATE TABLE owners(id TEXT PRIMARY KEY);
INSERT INTO owners VALUES('me'),('other');
CREATE TABLE vehicles(id TEXT PRIMARY KEY,owner_id TEXT);
INSERT INTO vehicles VALUES('veh-demo','me'),('other-vehicle','other');
CREATE TABLE cases(id TEXT PRIMARY KEY,owner_id TEXT,watch_id TEXT,incident_id TEXT,
    state TEXT, revision INTEGER, search_until TEXT, area_id TEXT, created_at TEXT,
    origin_json TEXT,last_seen_at TEXT);
CREATE TABLE areas(id TEXT PRIMARY KEY,owner_id TEXT,case_id TEXT,revision INTEGER,geometry_json TEXT,origin_json TEXT);
CREATE TABLE sources(id TEXT PRIMARY KEY,case_id TEXT,camera_id TEXT,kind TEXT,media_id TEXT,
    observed_at TEXT,time_basis TEXT,point_json TEXT,dedupe_key TEXT,UNIQUE(case_id,dedupe_key));
CREATE TABLE media(id TEXT PRIMARY KEY,owner_id TEXT,kind TEXT,relative_path TEXT,bytes INTEGER,
    observed_at TEXT,time_basis TEXT,sha256 TEXT,expires_at TEXT,state TEXT DEFAULT 'ready');
CREATE TABLE media_refs(media_id TEXT REFERENCES media(id),parent_type TEXT,parent_id TEXT,
    PRIMARY KEY(media_id,parent_type,parent_id));
CREATE TABLE jobs(id TEXT PRIMARY KEY,owner_id TEXT,role TEXT,kind TEXT,payload_json TEXT,dedupe TEXT,
    trace_id TEXT,via TEXT,state TEXT,available_at TEXT,UNIQUE(owner_id,role,dedupe));
CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT,owner_id TEXT,name TEXT,entity_id TEXT,
    data_json TEXT,trace_id TEXT,at TEXT);
"""


def owner(request: Request):
    if not request.headers.get("x-test-user"):
        raise HTTPException(401)
    return request.headers["x-test-user"]


class Platform:
    def __init__(self, root):
        self.root = root
        with self.tx() as tx:
            tx.executescript("PRAGMA journal_mode=WAL;" + SCHEMA)
            tx.executescript(Path("autoeye/migrations/010_parking.sql").read_text())
            tx.executescript(Path("autoeye/migrations/011_history.sql").read_text())
            tx.executescript(
                Path("autoeye/migrations/012_history_boundary.sql").read_text()
            )
            tx.executescript(
                Path("autoeye/migrations/013_parking_commands.sql").read_text()
            )
            sources.seed(tx)

    @contextmanager
    def tx(self, write=True):
        tx = sqlite3.connect(self.root / "test.sqlite", timeout=10)
        tx.row_factory = sqlite3.Row
        tx.execute("PRAGMA foreign_keys=ON")
        try:
            with tx:
                tx.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield tx
        finally:
            tx.close()

    def read(self):
        return self.tx(False)

    def emit(self, tx, *, owner_id, name, entity_id, data, trace_id):
        return tx.execute(
            "INSERT INTO events(owner_id,name,entity_id,data_json,trace_id,at) VALUES (?,?,?,?,?,?)",
            (owner_id, name, entity_id, dumps(data), trace_id, stamp()),
        ).lastrowid

    def enqueue(
        self, tx, *, owner_id, role, kind, payload, dedupe, trace_id, via="local"
    ):
        tx.execute(
            """INSERT OR IGNORE INTO jobs VALUES (?,?,?,?,?,?,?,?,'queued',?)""",
            (
                uid(),
                owner_id,
                role,
                kind,
                dumps(payload),
                dedupe,
                trace_id,
                via,
                stamp(),
            ),
        )
        return dict(
            tx.execute(
                "SELECT * FROM jobs WHERE owner_id=? AND role=? AND dedupe=?",
                (owner_id, role, dedupe),
            ).fetchone()
        )

    def handoff(self, tx, *, parent, role, kind, payload, dedupe, via):
        return self.enqueue(
            tx,
            owner_id=parent.owner_id,
            role=role,
            kind=kind,
            payload=payload,
            dedupe=dedupe,
            trace_id=parent.trace_id,
            via=via,
        )

    def put(
        self, path, *, owner_id, kind, observed_at, time_basis, redaction, ttl_hours
    ):
        data = Path(path).read_bytes()
        key = uid()
        target = self.root / (key + Path(path).suffix)
        shutil.move(path, target)
        with self.tx() as tx:
            tx.execute(
                """INSERT INTO media(id,owner_id,kind,relative_path,bytes,observed_at,time_basis,sha256,expires_at)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    key,
                    owner_id,
                    kind,
                    target.name,
                    len(data),
                    observed_at,
                    time_basis,
                    hashlib.sha256(data).hexdigest(),
                    offset(stamp(), ttl_hours * 3600000),
                ),
            )
        return {"id": key}

    def path(self, owner_id, media_id):
        with self.read() as tx:
            row = tx.execute(
                "SELECT relative_path FROM media WHERE id=? AND owner_id=? AND state='ready'",
                (media_id, owner_id),
            ).fetchone()
        if not row:
            raise HTTPException(404)
        return self.root / row[0]

    def rows(self, sql, *args):
        with self.read() as tx:
            return [dict(row) for row in tx.execute(sql, args)]

    def jobs(self, kind):
        return [
            SimpleNamespace(**row, payload=json.loads(row["payload_json"]), attempt=1)
            for row in self.rows("SELECT * FROM jobs WHERE kind=? ORDER BY rowid", kind)
        ]

    def case_snapshot(self, tx, owner_id, case_id):
        result = tx.execute(
            "SELECT * FROM cases WHERE id=? AND owner_id=?", (case_id, owner_id)
        ).fetchone()
        if not result:
            raise HTTPException(404)
        return {**dict(result), "origin": json.loads(result["origin_json"])}

    def register_source(
        self,
        tx,
        *,
        owner_id,
        case_id,
        kind,
        media_id,
        point,
        observed_at,
        time_basis,
        camera_id=None,
    ):
        self.case_snapshot(tx, owner_id, case_id)
        digest = tx.execute(
            "SELECT sha256 FROM media WHERE id=? AND owner_id=?", (media_id, owner_id)
        ).fetchone()[0]
        key = dumps([kind, camera_id, digest, observed_at])
        sid = uid()
        created = tx.execute(
            "INSERT OR IGNORE INTO sources VALUES (?,?,?,?,?,?,?,?,?)",
            (
                sid,
                case_id,
                camera_id,
                kind,
                media_id,
                observed_at,
                time_basis,
                dumps(point),
                key,
            ),
        ).rowcount
        if created:
            tx.execute("INSERT INTO media_refs VALUES (?,'source',?)", (media_id, sid))
        return tx.execute(
            "SELECT id FROM sources WHERE case_id=? AND dedupe_key=?", (case_id, key)
        ).fetchone()[0], bool(created)


@contextmanager
def isolated(root, patch):
    patch.setenv("AE_MODE", "replay")
    patch.delenv("AE_SOURCE_MANIFEST", raising=False)
    patch.setenv("AE_ROOT", str(root))
    patch.setenv("AE_CAPTURE_CHUNK_SECONDS", "4")
    patch.setenv("AE_MIN_FREE_MB", "1")
    stub = Platform(root)
    core = ModuleType("autoeye.core")
    core.auth = SimpleNamespace(owner=owner)
    core.media = core.db = core.jobs = core.events = stub
    patch.setitem(sys.modules, "autoeye.core", core)
    recovery = ModuleType("autoeye.recovery")
    recovery.ingest = stub
    patch.setitem(sys.modules, "autoeye.recovery", recovery)
    patch.setitem(sys.modules, "autoeye.recovery.ingest", stub)
    # Import freshly for each independent app, then restore any real team modules.
    modules = (
        "routes",
        "work",
        "capture",
        "agents",
        "render",
        "guard",
        "search",
        "inspection",
    )
    for name in modules:
        patch.delitem(sys.modules, f"autoeye.parking.{name}", raising=False)
        patch.delattr(autoeye.parking, name, raising=False)
    app = FastAPI()
    router = importlib.import_module("autoeye.parking.routes").router
    app.include_router(router, prefix="/ae/v1")
    try:
        with TestClient(
            app, base_url="http://testserver/ae/v1/", headers={"x-test-user": "me"}
        ) as client:
            stub.client = client
            yield stub
    finally:
        for name in modules:
            sys.modules.pop(f"autoeye.parking.{name}", None)
            if hasattr(autoeye.parking, name):
                delattr(autoeye.parking, name)
