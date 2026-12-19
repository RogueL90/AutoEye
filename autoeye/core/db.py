"""Local SQLite (WAL) access shared by the API and every agent process.

    with db.tx() as tx:     # BEGIN IMMEDIATE, commit on success, rollback on error
        tx.execute(...)
    with db.read() as rd:   # read-only snapshot
        rd.execute(...)

Keep transactions short and free of network or decoding work.
"""

import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .. import config
from .util import iso, sha256_hex
from .locking import exclusive

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
_MIGRATION_NAME = re.compile(r"^(\d{3})_[a-z0-9_]+\.sql$")


class MigrationError(RuntimeError):
    pass


def db_path() -> Path:
    return config.root() / "autoeye.db"


def connect(path: Path | None = None) -> sqlite3.Connection:
    path = path or db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5.0, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


@contextmanager
def tx(path: Path | None = None):
    conn = connect(path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


@contextmanager
def read(path: Path | None = None):
    conn = connect(path)
    try:
        conn.execute("BEGIN")
        yield conn
    finally:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        conn.close()


def migration_files(directory: Path = MIGRATIONS) -> list[Path]:
    files = sorted(p for p in directory.glob("*.sql") if _MIGRATION_NAME.match(p.name))
    return files


def migrate(path: Path | None = None, directory: Path = MIGRATIONS) -> list[str]:
    """Apply new migrations in filename order under a startup lock.

    Applied files are checksummed; a changed applied file is refused.
    """
    path = path or db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_suffix(".migrate.lock"), "a+") as lock:
        exclusive(lock)
        conn = connect(path)
        try:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_versions ("
                "filename TEXT PRIMARY KEY, checksum TEXT NOT NULL, applied_at TEXT NOT NULL)"
            )
            applied = {r["filename"]: r["checksum"] for r in conn.execute("SELECT * FROM schema_versions")}
            done = []
            for file in migration_files(directory):
                sql = file.read_text()
                checksum = sha256_hex(sql)
                if file.name in applied:
                    if applied[file.name] != checksum:
                        raise MigrationError(
                            f"{file.name} changed after it was applied. Add a new migration instead."
                        )
                    continue
                conn.execute("BEGIN IMMEDIATE")
                try:
                    for statement in _statements(sql):
                        conn.execute(statement)
                    conn.execute(
                        "INSERT INTO schema_versions(filename, checksum, applied_at) VALUES (?,?,?)",
                        (file.name, checksum, iso()),
                    )
                    conn.execute("COMMIT")
                except BaseException:
                    conn.execute("ROLLBACK")
                    raise
                done.append(file.name)
            return done
        finally:
            conn.close()


def _statements(sql: str) -> list[str]:
    """Split a migration into statements so it runs inside our own transaction."""
    out, buf = [], []
    for line in sql.splitlines():
        buf.append(line)
        candidate = "\n".join(buf).strip()
        if candidate and sqlite3.complete_statement(candidate):
            if re.sub(r"--[^\n]*", "", candidate).strip(" ;\n"):
                out.append(candidate)
            buf = []
    rest = "\n".join(buf).strip()
    if re.sub(r"--[^\n]*", "", rest).strip(" ;\n"):
        raise MigrationError("migration ends with an incomplete statement")
    return out


def table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None
