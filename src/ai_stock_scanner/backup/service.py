"""Backup, verification and restore (ADR-004 item 8).

What is protected: `app_state.sqlite` (your trades, plans, outcomes: the only data that cannot be re-created),
`scanner.sqlite` (run history, alert events) and `fundamentals.sqlite` (financial statements with the date each value
was first seen: a restated quarter cannot be read again as it was). The price cache is re-downloadable and is not copied.

A copy is made with SQLite's online backup API, which takes a consistent snapshot even while another process writes
(WAL contents included). It is written into `<stamp>.partial`, checked, given a manifest with SHA-256 and row counts, and
only then renamed to `<stamp>`: a folder without a manifest is never trusted. A copy on the SAME drive as the data
protects against mistakes and corruption, not against losing the disk; the status says so.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ai_stock_scanner import __version__
from ai_stock_scanner.config import ROOT, Settings
from ai_stock_scanner.ingest.sessions import VN_TZ
from ai_stock_scanner.storage.db import MigrationError, connect, init_database, utc_z
from ai_stock_scanner.storage.schema import APP_STATE_MIGRATIONS, SCANNER_MIGRATIONS

# name: (db_kind, migrations) for the files this app migrates; fundamentals.sqlite is written by
# scripts/fundamentals/fetch.py with its own schema, so a drill checks it but does not migrate it.
FILES = {"app_state.sqlite": ("app_state", APP_STATE_MIGRATIONS), "scanner.sqlite": ("scanner", SCANNER_MIGRATIONS),
         "fundamentals.sqlite": (None, None)}
MANIFEST = "manifest.json"
DRILL_FILE = "last_restore_drill.json"
STAMP = "%Y%m%dT%H%M%SZ"


class BackupError(RuntimeError):
    pass


@dataclass
class BackupResult:
    status: str                      # ok | skipped | failed
    folder: Path | None = None
    message: str = ""
    same_drive: bool = False
    files: list[dict] = field(default_factory=list)


def backup_root(settings: Settings) -> Path:
    d = settings.backup.dir
    return (d if d.is_absolute() else ROOT / d) if d else settings.resolved_data_dir() / "backups"


def same_drive(settings: Settings) -> bool:
    a, b = backup_root(settings).resolve(), settings.resolved_data_dir().resolve()
    return (a.drive or "/").lower() == (b.drive or "/").lower()


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _tables(conn: sqlite3.Connection) -> list[str]:
    return [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def _counts(path: Path) -> dict[str, int]:
    c = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        return {t: c.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in _tables(c)}
    finally:
        c.close()


def check_file(path: Path) -> list[str]:
    """Problems found in one database copy (empty list = sound): SQLite integrity and foreign keys."""
    problems = []
    try:
        c = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    except sqlite3.DatabaseError as exc:
        return [f"cannot open: {exc}"]
    try:
        res = [r[0] for r in c.execute("PRAGMA integrity_check")]
        if res != ["ok"]:
            problems.append("integrity_check: " + "; ".join(res[:3]))
        fk = c.execute("PRAGMA foreign_key_check").fetchall()
        if fk:
            problems.append(f"foreign_key_check: {len(fk)} violation(s)")
    except sqlite3.DatabaseError as exc:
        problems.append(f"unreadable: {exc}")
    finally:
        c.close()
    return problems


def list_backups(settings: Settings) -> list[dict]:
    """Complete backups (those with a manifest), newest first. A `.partial` folder is a crash leftover and is ignored."""
    root = backup_root(settings)
    out = []
    if root.exists():
        for d in sorted(root.iterdir(), reverse=True):
            m = d / MANIFEST
            if d.is_dir() and not d.name.endswith(".partial") and m.exists():
                try:
                    out.append({**json.loads(m.read_text(encoding="utf-8")), "folder": d})
                except (OSError, ValueError):
                    continue
    return out


def backup_now(settings: Settings, now: dt.datetime, *, force: bool = False) -> BackupResult:
    """Copy both databases, verify the copies, write the manifest, prune old copies. Never raises for an expected failure."""
    root = backup_root(settings)
    sd = same_drive(settings)
    sources = {n: settings.resolved_data_dir() / n for n in FILES}
    missing = [n for n, p in sources.items() if not p.exists()]
    if missing == list(FILES):
        return BackupResult("skipped", None, "nothing to back up yet (no databases exist)", sd)
    prev = list_backups(settings)
    if prev and not force:
        age = now - dt.datetime.strptime(prev[0]["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        if age < dt.timedelta(minutes=settings.backup.min_interval_minutes):
            return BackupResult("skipped", prev[0]["folder"], f"a verified copy from {int(age.total_seconds() // 60)} minutes ago exists "
                                "(use --force to copy again)", sd)
    stamp = now.astimezone(dt.timezone.utc).strftime(STAMP)
    part = root / f"{stamp}.partial"
    final = root / stamp
    try:
        if final.exists():
            return BackupResult("skipped", final, "a copy with this timestamp already exists", sd)
        part.mkdir(parents=True, exist_ok=False)
        files = []
        for name, src in sources.items():
            if not src.exists():
                continue
            dst = part / name
            s = connect(src, readonly=True)
            d = sqlite3.connect(dst)
            try:
                s.backup(d)
            finally:
                d.close()
                s.close()
            fix = sqlite3.connect(dst)
            try:
                fix.execute("PRAGMA journal_mode=DELETE")          # one self-contained file, no -wal / -shm
            finally:
                fix.close()
            problems = check_file(dst)
            if problems:
                raise BackupError(f"{name}: the copy failed its check ({'; '.join(problems)})")
            files.append({"name": name, "bytes": dst.stat().st_size, "sha256": _sha256(dst), "rows": _counts(dst)})
        manifest = {"created_at": utc_z(now), "app_version": __version__, "sqlite_version": sqlite3.sqlite_version,
                    "same_drive_as_data": sd, "files": files}
        (part / MANIFEST).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        part.rename(final)
    except (OSError, sqlite3.DatabaseError, BackupError) as exc:
        shutil.rmtree(part, ignore_errors=True)
        return BackupResult("failed", None, f"{type(exc).__name__}: {str(exc)[:160]}", sd)
    _prune(settings)
    return BackupResult("ok", final, "verified copy written" + ("; it is on the same drive as the data" if sd else ""), sd, files)


def _prune(settings: Settings) -> None:
    """Keep the newest `keep` complete backups; remove older ones and stale partial folders. Never removes the only copy."""
    root = backup_root(settings)
    done = list_backups(settings)
    for old in done[settings.backup.keep:]:
        shutil.rmtree(old["folder"], ignore_errors=True)
    for d in root.glob("*.partial"):
        shutil.rmtree(d, ignore_errors=True)


def verify_backup(folder: Path) -> list[str]:
    """Re-check a stored backup: manifest present, every file present with the recorded hash, integrity and row counts."""
    m = folder / MANIFEST
    if not m.exists():
        return ["no manifest (incomplete backup)"]
    manifest = json.loads(m.read_text(encoding="utf-8"))
    problems = []
    for f in manifest["files"]:
        p = folder / f["name"]
        if not p.exists():
            problems.append(f"{f['name']}: missing")
            continue
        if _sha256(p) != f["sha256"]:
            problems.append(f"{f['name']}: file changed since it was written (hash differs)")
            continue
        problems += [f"{f['name']}: {x}" for x in check_file(p)]
        if _counts(p) != f["rows"]:
            problems.append(f"{f['name']}: row counts differ from the manifest")
    return problems


def backup_status(settings: Settings, now: dt.datetime) -> dict:
    """For the digest footer and the screens: none | ok | stale, when, where, and whether a restore drill was ever run."""
    b = list_backups(settings)
    drill = None
    f = backup_root(settings) / DRILL_FILE
    if f.exists():
        try:
            drill = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            drill = None
    if not b:
        return {"state": "none", "same_drive": same_drive(settings), "drill": drill}
    at = dt.datetime.strptime(b[0]["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    hours = (now - at).total_seconds() / 3600
    return {"state": "stale" if hours > settings.backup.max_age_hours else "ok", "at": at.astimezone(VN_TZ).strftime("%Y-%m-%d %H:%M"),
            "age_hours": round(hours, 1), "same_drive": b[0].get("same_drive_as_data", same_drive(settings)), "count": len(b),
            "folder": str(b[0]["folder"]), "drill": drill}


def footer_line(st: dict) -> str:
    """One honest line for the digest."""
    drive = " It is on the same drive as the data: it protects against mistakes, not against losing the disk." if st.get("same_drive") else ""
    if st["state"] == "none":
        return ("Backup: NONE yet. Your trade records exist only on this disk. Run `ai-scanner backup now`." + drive)
    drill = "" if (st.get("drill") or {}).get("passed") else " A restore drill has not been run."
    if st["state"] == "stale":
        return f"Backup: STALE, last verified copy {st['at']} ({st['age_hours']:.0f} h ago).{drive}{drill}"
    return f"Backup: last verified copy {st['at']}.{drive}{drill}"


# ------------------------------------------------------------------------------------------------ restore
def _restore_files(folder: Path, target: Path) -> list[str]:
    target.mkdir(parents=True, exist_ok=True)
    got = []
    for name in FILES:
        src = folder / name
        if src.exists():
            shutil.copy2(src, target / name)
            got.append(name)
    return got


def restore_drill(settings: Settings, now: dt.datetime, *, folder: Path | None = None) -> dict:
    """Prove a backup can actually be restored: verify it (hash, integrity, row counts against the manifest), copy it to a scratch folder and
    open and migrate it there. Touches nothing live. The result is recorded so the digest can say whether a drill was ever done."""
    b = list_backups(settings)
    src = folder or (b[0]["folder"] if b else None)
    result = {"at": utc_z(now), "passed": False, "folder": str(src) if src else None, "problems": []}
    if src is None:
        result["problems"].append("no backup exists to restore")
    else:
        result["problems"] += verify_backup(Path(src))
        if not result["problems"]:
            manifest = json.loads((Path(src) / MANIFEST).read_text(encoding="utf-8"))
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                _restore_files(Path(src), Path(tmp))
                for f in manifest["files"]:
                    kind, migs = FILES[f["name"]]
                    if kind is None:
                        continue
                    try:
                        init_database(Path(tmp) / f["name"], migs, db_kind=kind, data_mode="real").close()   # must open and upgrade
                    except (sqlite3.DatabaseError, MigrationError) as exc:
                        result["problems"].append(f"{f['name']}: does not open after restore ({str(exc)[:100]})")
                        continue

        result["passed"] = not result["problems"]
    root = backup_root(settings)
    try:
        root.mkdir(parents=True, exist_ok=True)
        (root / DRILL_FILE).write_text(json.dumps(result, indent=2), encoding="utf-8")
    except OSError:
        pass
    return result


def restore_live(settings: Settings, folder: Path, now: dt.datetime) -> dict:
    """Replace the live databases with a backup. The current files are moved aside (never deleted), and a restore epoch is
    written so alert events created before the restore are not pushed to an external channel again."""
    problems = verify_backup(folder)
    if problems:
        raise BackupError("the backup failed verification, nothing was changed: " + "; ".join(problems))
    data = settings.resolved_data_dir()
    if settings.scanner_db.exists():
        c = connect(settings.scanner_db, readonly=True)
        try:
            if c.execute("SELECT 1 FROM analysis_run WHERE status='running'").fetchone():
                raise BackupError("a run is active; wait for it to finish before restoring")
        except sqlite3.DatabaseError:
            pass
        finally:
            c.close()
    aside = data / f"pre-restore-{now.astimezone(dt.timezone.utc).strftime(STAMP)}"
    moved = []
    for name in FILES:
        if FILES[name][0] is None and not (folder / name).exists():
            continue                          # an older backup without statements leaves the live ones in place
        for suffix in ("", "-wal", "-shm"):
            p = data / (name + suffix)
            if p.exists():
                aside.mkdir(parents=True, exist_ok=True)
                shutil.move(str(p), str(aside / p.name))
                moved.append(p.name)
    restored = _restore_files(folder, data)
    if "scanner.sqlite" in restored:
        conn = init_database(settings.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")
        try:
            conn.execute("INSERT INTO restore_epoch(restored_at, source_folder) VALUES(?,?)", (utc_z(now), folder.name))
        finally:
            conn.close()
    if "app_state.sqlite" in restored:
        init_database(settings.app_state_db, APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="real").close()
    return {"restored": restored, "moved_aside": str(aside) if moved else None}
