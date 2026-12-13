"""Connections, UTC instants and a small checksum migrator (ADR-004). Plain sqlite3, no ORM."""
from __future__ import annotations

import datetime as dt
import hashlib
import sqlite3
from pathlib import Path

# SQLite builds with the WAL-reset bug fixed (3.44.6, 3.50.7, 3.51.3 and later); see ADR-004.
SQLITE_PATCHED_LINES = ((3, 44, 6), (3, 50, 7), (3, 51, 3))


class MigrationError(RuntimeError):
    pass


def sqlite_wal_reset_safe(version: tuple[int, int, int] | None = None) -> bool:
    v = version or sqlite3.sqlite_version_info
    for fixed in SQLITE_PATCHED_LINES:
        if v[:2] == fixed[:2]:
            return v >= fixed
    return v >= SQLITE_PATCHED_LINES[-1]


def utc_z(now: dt.datetime | None = None) -> str:
    """Fixed-width UTC instant `YYYY-MM-DDTHH:MM:SSZ`; the only instant format stored."""
    now = now or dt.datetime.now(dt.timezone.utc)
    if now.tzinfo is None:
        raise ValueError("naive datetime: pass an aware one")
    return now.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect(path: Path | str, *, readonly: bool = False) -> sqlite3.Connection:
    """Autocommit connection (transactions are explicit). Readers use mode=ro."""
    path = Path(path)
    if readonly:
        conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, isolation_level=None)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, isolation_level=None)
        conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA recursive_triggers=ON")   # makes REPLACE fire the delete guards
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def _sha(sql: str) -> str:
    return hashlib.sha256(sql.encode("utf-8")).hexdigest()


def migrate(conn: sqlite3.Connection, migrations: list[tuple[int, str]]) -> list[int]:
    """Apply missing migrations in order, each in one transaction. An applied migration whose text changed is refused."""
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migration(version INTEGER PRIMARY KEY, sha256 TEXT NOT NULL, "
                 "applied_at TEXT NOT NULL CHECK(applied_at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T"
                 "[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z'))")
    done = dict(conn.execute("SELECT version, sha256 FROM schema_migration"))
    applied = []
    for version, sql in sorted(migrations):
        if version in done:
            if done[version] != _sha(sql):
                raise MigrationError(f"migration {version} was edited after it was applied")
            continue
        conn.execute("BEGIN")
        try:
            for stmt in _statements(sql):
                conn.execute(stmt)
            conn.execute("INSERT INTO schema_migration VALUES(?,?,?)", (version, _sha(sql), utc_z()))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        applied.append(version)
    return applied


def _statements(sql: str):
    """Split a script into complete statements (handles triggers with BEGIN...END)."""
    buf = ""
    for line in sql.splitlines(keepends=True):
        buf += line
        if sqlite3.complete_statement(buf):
            stmt = buf.strip()
            if stmt:
                yield stmt
            buf = ""
    if buf.strip():
        raise MigrationError("incomplete statement at end of migration")


def init_database(path: Path | str, migrations: list[tuple[int, str]], *, db_kind: str, data_mode: str) -> sqlite3.Connection:
    """Create or open a database, migrate it, and pin `meta.data_mode` (fixture | real), which is immutable."""
    if data_mode not in ("fixture", "real"):
        raise ValueError("data_mode must be 'fixture' or 'real'")
    conn = connect(path)
    migrate(conn, migrations)
    row = conn.execute("SELECT value FROM meta WHERE key='data_mode'").fetchone()
    if row is None:
        conn.execute("INSERT INTO meta VALUES('data_mode', ?)", (data_mode,))
        conn.execute("INSERT INTO meta VALUES('db_kind', ?)", (db_kind,))
    elif row[0] != data_mode:
        conn.close()
        raise MigrationError(f"{Path(path).name} holds data_mode={row[0]!r}; refusing to open it as {data_mode!r}")
    return conn
