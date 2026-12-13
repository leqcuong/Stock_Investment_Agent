"""The refresh run: tops up daily bars through the separate vnstock environment, then reports freshness.

Policy (ADR-005, ADR-004):
  * vnstock is never imported here; it runs as a subprocess in its own environment, probed first (64-bit, importable).
  * A condition that needs a human (licence, auth, expired build, broken environment) is `blocked`: it consumes no
    retry budget, keeps the last good data, and never claims fresh data. Only an error code is stored, never raw text.
  * `completed` only when the newest bar equals the expected session; anything less is `partial`.
  * The command is idempotent: a second call for a completed session does nothing.
  * Scope is indices plus named symbols. A full-universe top-up is about 4 hours at the 10 s crawl spacing and needs
    an explicit flag.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ai_stock_scanner import __version__
from ai_stock_scanner.config import ROOT, Settings
from ai_stock_scanner.ingest.calendar_sync import sync_calendar
from ai_stock_scanner.ingest.sessions import INDEX_SYMBOLS, closed_dates, expected_session, freshness_report
from ai_stock_scanner.storage.db import connect, init_database, utc_z
from ai_stock_scanner.storage.schema import SCANNER_MIGRATIONS

BACKFILL = ROOT / "scripts" / "backfill" / "backfill.py"
CRAWL_DELAY_S = 10
STALE_LEASE = dt.timedelta(hours=12)
ERROR_CODE = re.compile(r"\(([A-Z][A-Z0-9_]{3,})\)")
PROBE = "import struct,sys,vnstock;print(struct.calcsize('P')*8)"


@dataclass(frozen=True)
class Health:
    ok: bool
    code: str | None = None      # only a short code is kept, never raw tool output


@dataclass
class RefreshResult:
    status: str                  # completed | partial | blocked | failed | already_completed | busy
    run_id: int | None
    error_code: str | None
    freshness: dict | None
    message: str


def _run(cmd, timeout):
    env = {**os.environ, "PYTHONUTF8": "1"}
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, env=env)


def vnstock_health(settings: Settings) -> Health:
    """Probe the vnstock environment and its licence state without printing or storing any key or raw text."""
    py = settings.vnstock.resolved_python()
    if not py.exists():
        return Health(False, "VNSTOCK_ENV_MISSING")
    try:
        probe = _run([str(py), "-I", "-c", PROBE], 120)
        if probe.returncode != 0 or probe.stdout.strip() != "64":
            return Health(False, "VNSTOCK_ENV_INVALID")
        exe = py.parent / "vnstock.exe"
        status = _run([str(exe if exe.exists() else py), *([] if exe.exists() else ["-m", "vnstock"]), "status"], 120)
    except (subprocess.TimeoutExpired, OSError):
        return Health(False, "VNSTOCK_STATUS_TIMEOUT")
    if status.returncode == 0:
        return Health(True)
    m = ERROR_CODE.search(status.stdout + "\n" + status.stderr)
    return Health(False, m.group(1) if m else "VNSTOCK_STATUS_FAILED")


def crawl_daily(settings: Settings, symbols: list[str] | None) -> int:
    """Run the backfill daily phase in the vnstock environment. `symbols=None` means every live tier (long)."""
    cmd = [str(settings.vnstock.resolved_python()), "-X", "utf8", str(BACKFILL), "run", "--phase", "daily"]
    cmd += ["--symbols", ",".join(symbols)] if symbols else ["--tiers", "0,1,2,3"]
    return subprocess.run(cmd, cwd=str(ROOT)).returncode


def watchlist_symbols(settings: Settings) -> list[str]:
    if not settings.app_state_db.exists():
        return []
    conn = connect(settings.app_state_db, readonly=True)
    try:
        return [r[0] for r in conn.execute("SELECT ticker FROM watchlist ORDER BY ticker")]
    except Exception:
        return []
    finally:
        conn.close()


def refresh(settings: Settings, *, now: dt.datetime, symbols: list[str] | None = None, full: bool = False,
            health: Callable[[Settings], Health] = vnstock_health,
            crawl: Callable[[Settings, list[str] | None], int] = crawl_daily,
            trigger: str = "manual") -> RefreshResult:
    scanner = init_database(settings.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")
    try:
        closed = closed_dates(settings.scanner_db)
        session = expected_session(now, closed).isoformat()
        done = scanner.execute("SELECT run_id FROM analysis_run WHERE kind='ingest' AND session_date=? AND "
                               "status='completed'", (session,)).fetchone()
        if done:
            return RefreshResult("already_completed", done[0], None, None, f"session {session} is already refreshed")
        lease_floor = utc_z(now - STALE_LEASE)          # a run that never finished (crash, power loss) is abandoned
        scanner.execute("UPDATE analysis_run SET status='abandoned', finished_at=?, error_code='STALE_LEASE' "
                        "WHERE status='running' AND started_at<?", (utc_z(now), lease_floor))
        if scanner.execute("SELECT 1 FROM analysis_run WHERE status='running'").fetchone():
            return RefreshResult("busy", None, "RUN_ACTIVE", None, "another run is active; not starting a second writer")
        attempt = 1 + scanner.execute("SELECT COUNT(*) FROM analysis_run WHERE kind='ingest' AND session_date=?",
                                      (session,)).fetchone()[0]
        scanner.execute("INSERT INTO analysis_run(kind,session_date,trigger,status,attempt,started_at,code_version) "
                        "VALUES('ingest',?,?,'running',?,?,?)", (session, trigger, attempt, utc_z(now), __version__))
        run_id = scanner.execute("SELECT max(run_id) FROM analysis_run").fetchone()[0]

        def finish(status, code=None, fresh=None, message=""):
            data_cutoff = session if status == "completed" else None
            scanner.execute(
                "UPDATE analysis_run SET status=?, finished_at=?, data_cutoff=?, coverage_json=?, is_partial=?, "
                "error_code=? WHERE run_id=?",
                (status, utc_z(dt.datetime.now(dt.timezone.utc)), data_cutoff, json.dumps(fresh) if fresh else None,
                 int(status == "partial"), code, run_id))
            return RefreshResult(status, run_id, code, fresh, message)

        try:
            return _execute(settings, now, symbols, full, health, crawl, closed, finish, scanner)
        except Exception as exc:
            finish("failed", type(exc).__name__.upper()[:60])   # class name only, never message text
            raise
    finally:
        scanner.close()


def _execute(settings, now, symbols, full, health, crawl, closed, finish, scanner) -> RefreshResult:
    h = health(settings)
    if not h.ok:
        fresh = freshness_report(settings.crawl_db, now, closed).as_dict()
        return finish("blocked", h.code, fresh,
                      f"blocked: {h.code}. Needs your action; last good data is kept and nothing is marked fresh.")

    scope = None if full else sorted(set(INDEX_SYMBOLS) | set(symbols or []) | set(watchlist_symbols(settings)))
    rc = crawl(settings, scope)
    if settings.crawl_db.exists():
        sync_calendar(settings.crawl_db, scanner, now)
        closed = closed_dates(settings.scanner_db)
    fresh = freshness_report(settings.crawl_db, now, closed).as_dict()
    if rc == 2:
        return finish("blocked", "CRAWL_STOPPED", fresh, "the crawler stopped on a policy, auth or tier problem")
    if rc not in (0, 3):
        return finish("failed", "CRAWL_FAILED", fresh, f"the crawler exited with code {rc}")
    if rc == 0 and fresh["status"] == "FRESH":
        return finish("completed", None, fresh, "refreshed")
    return finish("partial", "CRAWL_MAX_CALLS" if rc == 3 else "STALE_AFTER_CRAWL", fresh,
                  "newest bar is behind the expected session; rerun to resume")
