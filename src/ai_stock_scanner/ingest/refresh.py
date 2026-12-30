"""The refresh run: tops up daily bars through the separate vnstock environment, then reports freshness.

Policy (ADR-005, ADR-004):
  * vnstock is never imported here; it runs as a subprocess in its own environment, probed first (64-bit, importable).
  * vnstock generation 6 needs a named source (`vnstock.source`); without one the refresh is blocked, never guessed.
  * A condition that needs a human (licence, auth, expired build, broken environment) is `blocked`: it consumes no
    retry budget, keeps the last good data, and never claims fresh data. Only an error code is stored, never raw text.
  * `completed` only when the newest bar equals the expected session; anything less is `partial`.
  * The command is idempotent: a second default-scope call does nothing once the session is completed and covered. An explicit wider
    request (--all, --symbols, --rebase) still runs and is recorded as the next data vintage of that session.
  * Default scope (spec v6 F17.1): indices, watchlist, held names, open buy plans and every liquid name (`liquid_symbols`),
    about 215 symbols or 36 minutes at the 10 s crawl spacing. Named symbols replace the liquid part, so they stay quick. A
    full-universe top-up is about 4 hours and needs an explicit flag. The number of symbols planned is noted on the
    running row, for the progress shown on System.
  * The data-source session (TCBS opens one a day with an OTP) is read with `session_status`: the source's auth kind,
    whether the session is valid and its seconds left. The probe prints those three fields only; no key is read.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import statistics
import subprocess
from dataclasses import dataclass
from typing import Callable

from ai_stock_scanner import __version__
from ai_stock_scanner.analysis.features import ORDINARY_TICKER, PRICE_UNIT
from ai_stock_scanner.analysis.snapshot import _batch_filter
from ai_stock_scanner.config import ROOT, Settings
from ai_stock_scanner.holdings.commands import load_trades, watchlist_tickers
from ai_stock_scanner.holdings.ledger import replay
from ai_stock_scanner.ingest.calendar_sync import sync_calendar
from ai_stock_scanner.ingest.sessions import INDEX_SYMBOLS, VN_TZ, closed_dates, expected_session, freshness_report
from ai_stock_scanner.plans.store import active_setups
from ai_stock_scanner.storage.db import connect, init_database, utc_z
from ai_stock_scanner.storage.schema import SCANNER_MIGRATIONS

BACKFILL = ROOT / "scripts" / "backfill" / "backfill.py"
WORLD_FETCH = ROOT / "scripts" / "context" / "fetch.py"
WORLD_TIMEOUT_S = 120
CRAWL_DELAY_S = 10
LIQUID_DAILY_VND = 2_000_000_000    # refreshed daily (spec v7 H3: sizes "Lớn" and "Vừa"); far below the ranking gate, a median of 10 bn
LIQUID_RECENT_DAYS = 45             # a name whose last bar is older than this (halted, delisted) is not topped up daily
STALE_LEASE = dt.timedelta(hours=12)
ERROR_CODE = re.compile(r"\(([A-Z][A-Z0-9_]{3,})\)")
PROBE = "import struct,sys,vnstock;print(struct.calcsize('P')*8)"
SESSION_PROBE = ("import json,sys;from vnstock import _oapi;r=[x for x in _oapi.status() if x.get('source')==sys.argv[1]];"
                 "print(json.dumps({k:(r[0].get(k) if r else None) for k in ('auth','session','expires_in_s')}))")
KEY_PROBE = ("import json,sys;from vnstock import _oapi;r=_oapi.key_rotation(sys.argv[1]) or {};"
             "print(json.dumps({k:r.get(k) for k in ('days_left','due_on')}))")
SESSION_KINDS = ("otp_token", "password_token")    # sources whose session the user opens (vnstock auth <source>)
SESSION_VALID = "còn hạn"                           # vnstock's own word for a valid session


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


def session_status(settings: Settings, now: dt.datetime) -> dict:
    """{source, state, expires_at, hours_left}. state: OK | SOON (under `vnstock.session_warn_hours`) | EXPIRED |
    NONE (no source chosen, or the source needs no session) | UNKNOWN (cannot be read; nothing else depends on it)."""
    src = settings.vnstock.source
    if not src:
        return {"source": None, "state": "NONE"}
    try:
        p = _run([str(settings.vnstock.resolved_python()), "-I", "-X", "utf8", "-c", SESSION_PROBE, str(src)], 60)
        r = json.loads(p.stdout.strip().splitlines()[-1])
    except (subprocess.TimeoutExpired, OSError, ValueError, IndexError):
        return {"source": src, "state": "UNKNOWN"}
    if r.get("auth") not in SESSION_KINDS:
        return {"source": src, "state": "NONE"}
    if r.get("session") != SESSION_VALID or not r.get("expires_in_s"):
        return {"source": src, "state": "EXPIRED"}
    left = int(r["expires_in_s"])
    return {"source": src, "state": "SOON" if left < settings.vnstock.session_warn_hours * 3600 else "OK",
            "expires_at": (now + dt.timedelta(seconds=left)).astimezone(VN_TZ).isoformat(timespec="minutes"),
            "hours_left": round(left / 3600, 1)}


def key_status(settings: Settings) -> dict | None:
    """Countdown to the day the financial-statement source retires its Open API key (spec v3 S11a):
    {source, state OK|SOON|DUE|UNKNOWN, days_left, due_on}; None when no such source is set or its key does not expire.
    Only the date fields are read; the key itself never leaves the vnstock environment."""
    src = settings.fundamentals.source
    if not src:
        return None
    try:
        p = _run([str(settings.vnstock.resolved_python()), "-I", "-X", "utf8", "-c", KEY_PROBE, src], 60)
        r = json.loads(p.stdout.strip().splitlines()[-1])
    except (subprocess.TimeoutExpired, OSError, ValueError, IndexError):
        return {"source": src, "state": "UNKNOWN"}
    if not isinstance(r.get("days_left"), int):
        return None
    left = r["days_left"]
    return {"source": src, "state": "DUE" if left <= 0 else "SOON" if left <= settings.fundamentals.key_warn_days else "OK",
            "days_left": left, "due_on": r.get("due_on")}


def _planned(settings: Settings, scope: list[str] | None) -> int | None:
    """Symbols a refresh will fetch: the scope, or every live tier (0-3) of the crawl cache for --all."""
    if scope is not None:
        return len(scope)
    if not settings.crawl_db.exists():
        return None
    conn = connect(settings.crawl_db, readonly=True)
    try:
        return conn.execute("SELECT COUNT(*) FROM symbols WHERE tier IN (0,1,2,3)").fetchone()[0]
    except Exception:
        return None
    finally:
        conn.close()


def crawl_daily(settings: Settings, symbols: list[str] | None, rebase: bool = False) -> int:
    """Run the backfill daily phase in the vnstock environment. `symbols=None` means every live tier (long).
    `rebase` lets the crawler replace (after archiving) the history of symbols the basis check refuses."""
    cmd = [str(settings.vnstock.resolved_python()), "-X", "utf8", str(BACKFILL), "run", "--phase", "daily",
           "--source", str(settings.vnstock.source)]
    cmd += ["--symbols", ",".join(symbols)] if symbols else ["--tiers", "0,1,2,3"]
    cmd += ["--rebase"] if rebase else []
    return subprocess.run(cmd, cwd=str(ROOT)).returncode


def fetch_world(settings: Settings) -> None:
    """Foreign flow and the world figures (spec v7 F26) into data/world.json. Best effort: whatever goes wrong, the refresh stands."""
    cmd = [str(settings.vnstock.resolved_python()), "-X", "utf8", str(WORLD_FETCH), "--source", str(settings.fundamentals.source),
           "--out", str(settings.world_file)]
    try:
        r = _run(cmd, WORLD_TIMEOUT_S)
        print(r.stdout.strip() if r.returncode == 0 else f"context: not read (exit {r.returncode})")
    except (subprocess.TimeoutExpired, OSError) as exc:
        print(f"context: not read ({type(exc).__name__})")


def watchlist_symbols(settings: Settings) -> list[str]:
    if not settings.app_state_db.exists():
        return []
    conn = connect(settings.app_state_db, readonly=True)
    try:
        return watchlist_tickers(conn)
    except Exception:
        return []
    finally:
        conn.close()


def owned_symbols(settings: Settings, session: str) -> list[str]:
    """Held names and names with an open buy plan: their prices matter even when they are not liquid."""
    if not settings.app_state_db.exists():
        return []
    conn = connect(settings.app_state_db, readonly=True)
    try:
        held = [t for t, p in replay(load_trades(conn)).items() if p.quantity > 0]
    except Exception:                                    # noqa: BLE001 - as watchlist_symbols: never stops a refresh
        held = []
    finally:
        conn.close()
    return held + [p["ticker"] for p in active_setups(settings.scanner_db, settings.app_state_db, session)]


def liquid_symbols(settings: Settings) -> list[str]:
    """Listed ordinary names whose mean turnover over their last 20 stored bars reaches LIQUID_DAILY_VND."""
    if not settings.crawl_db.exists():
        return []
    conn = connect(settings.crawl_db, readonly=True)
    try:
        bf, bp = _batch_filter(conn)
        newest = conn.execute(f"SELECT MAX(d) FROM daily_bars WHERE symbol='VNINDEX'{bf}", bp).fetchone()[0]
        if not newest:
            return []
        since = (dt.date.fromisoformat(newest) - dt.timedelta(days=LIQUID_RECENT_DAYS)).isoformat()
        out = []
        for (sym,) in conn.execute("SELECT symbol FROM symbols WHERE tier IN (1,2,3) ORDER BY symbol").fetchall():
            if not ORDINARY_TICKER.match(sym):
                continue
            bars = conn.execute(f"SELECT d, close, volume FROM daily_bars WHERE symbol=?{bf} ORDER BY d DESC LIMIT 20",
                                (sym, *bp)).fetchall()
            if len(bars) == 20 and bars[0][0] >= since and statistics.fmean(
                    (c or 0) * (v or 0) * PRICE_UNIT for _, c, v in bars) >= LIQUID_DAILY_VND:
                out.append(sym)
        return out
    finally:
        conn.close()


def liquid_coverage(settings: Settings, day: str) -> float:
    """Share of the liquid names with a bar on `day` (1.0 when there is none to look at)."""
    names = liquid_symbols(settings)
    if not names:
        return 1.0
    conn = connect(settings.crawl_db, readonly=True)
    try:
        bf, bp = _batch_filter(conn)
        return sum(conn.execute(f"SELECT 1 FROM daily_bars WHERE symbol=? AND d=?{bf}", (s, day, *bp)).fetchone() is not None
                   for s in names) / len(names)
    finally:
        conn.close()


def refresh(settings: Settings, *, now: dt.datetime, symbols: list[str] | None = None, full: bool = False,
            health: Callable[[Settings], Health] = vnstock_health,
            crawl: Callable[..., int] = crawl_daily,
            trigger: str = "manual", rebase: bool = False,
            session: Callable[[Settings, dt.datetime], dict] | None = None, world: Callable[[Settings], None] | None = None) -> RefreshResult:
    scanner = init_database(settings.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")
    try:
        closed = closed_dates(settings.scanner_db)
        session_day = expected_session(now, closed).isoformat()
        done = scanner.execute("SELECT run_id FROM analysis_run WHERE kind='ingest' AND session_date=? AND "
                               "status='completed'", (session_day,)).fetchone()
        default_scope = not (full or symbols or rebase)    # a wider or explicit request is never skipped
        # a quick `--symbols` run also completes the session once the index is fresh: it must not stand in for the full one
        if done and default_scope and liquid_coverage(settings, session_day) >= settings.analysis.coverage_min:
            return RefreshResult("already_completed", done[0], None, None, f"session {session_day} is already refreshed")
        lease_floor = utc_z(now - STALE_LEASE)          # a run that never finished (crash, power loss) is abandoned
        scanner.execute("UPDATE analysis_run SET status='abandoned', finished_at=?, error_code='STALE_LEASE' "
                        "WHERE status='running' AND started_at<?", (utc_z(now), lease_floor))
        if scanner.execute("SELECT 1 FROM analysis_run WHERE status='running'").fetchone():
            return RefreshResult("busy", None, "RUN_ACTIVE", None, "another run is active; not starting a second writer")
        attempt = 1 + scanner.execute("SELECT COUNT(*) FROM analysis_run WHERE kind='ingest' AND session_date=?",
                                      (session_day,)).fetchone()[0]
        # A wider request after a completed one is a new data vintage of the same session (ux_completed).
        vintage = scanner.execute("SELECT COALESCE(MAX(vintage_seq)+1, 0) FROM analysis_run WHERE kind='ingest' AND "
                                  "session_date=? AND status='completed'", (session_day,)).fetchone()[0]
        scanner.execute("INSERT INTO analysis_run(kind,session_date,trigger,status,attempt,started_at,code_version,"
                        "vintage_seq,supersedes_run_id) VALUES('ingest',?,?,'running',?,?,?,?,?)",
                        (session_day, trigger, attempt, utc_z(now), __version__, vintage, done[0] if done else None))
        run_id = scanner.execute("SELECT max(run_id) FROM analysis_run").fetchone()[0]

        def finish(status, code=None, fresh=None, message=""):
            data_cutoff = session_day if status == "completed" else None
            scanner.execute(
                "UPDATE analysis_run SET status=?, finished_at=?, data_cutoff=?, coverage_json=?, is_partial=?, "
                "error_code=? WHERE run_id=?",
                (status, utc_z(dt.datetime.now(dt.timezone.utc)), data_cutoff, json.dumps(fresh) if fresh else None,
                 int(status == "partial"), code, run_id))
            return RefreshResult(status, run_id, code, fresh, message)

        try:
            r = _execute(settings, now, session_day, symbols, full, health, crawl, closed, finish, scanner, rebase,
                         session or session_status)
            if settings.fundamentals.source and r.status in ("completed", "partial"):      # the same key as the statements
                (world or fetch_world)(settings)
            return r
        except Exception as exc:
            finish("failed", type(exc).__name__.upper()[:60])   # class name only, never message text
            raise
    finally:
        scanner.close()


def _execute(settings, now, session_day, symbols, full, health, crawl, closed, finish, scanner, rebase=False,
             session=session_status) -> RefreshResult:
    if settings.vnstock.source is None:
        fresh = freshness_report(settings.crawl_db, now, closed).as_dict()
        return finish("blocked", "VNSTOCK_SOURCE_MISSING", fresh,
                      "blocked: no data source chosen. Store your key with `vnstock keys set <source>`, then set "
                      "vnstock.source (dnse, fhsc, ssi or tcbs) in the config file or AIS_VNSTOCK__SOURCE.")
    h = health(settings)
    if not h.ok:
        fresh = freshness_report(settings.crawl_db, now, closed).as_dict()
        return finish("blocked", h.code, fresh,
                      f"blocked: {h.code}. Needs your action; last good data is kept and nothing is marked fresh.")

    scope = None if full else sorted(set(INDEX_SYMBOLS) | set(watchlist_symbols(settings)) | set(
        symbols or [*owned_symbols(settings, session_day), *liquid_symbols(settings)]))
    scanner.execute("UPDATE analysis_run SET coverage_json=? WHERE kind='ingest' AND status='running'",
                    (json.dumps({"planned": _planned(settings, scope)}),))
    rc = crawl(settings, scope, rebase=True) if rebase else crawl(settings, scope)
    if settings.crawl_db.exists():
        sync_calendar(settings.crawl_db, scanner, now)
        closed = closed_dates(settings.scanner_db)
    fresh = freshness_report(settings.crawl_db, now, closed).as_dict()
    if rc == 2:
        if session(settings, now).get("state") == "EXPIRED":
            return finish("blocked", "VNSTOCK_SOURCE_OTP", fresh,
                          f"blocked: the {settings.vnstock.source} session has ended. Open one in your own terminal with "
                          f"`vnstock auth {settings.vnstock.source}`, then refresh again.")
        return finish("blocked", "CRAWL_STOPPED", fresh,
                      "the crawler stopped on a policy, auth, source-key or tier problem")
    if rc == 4:
        return finish("partial", "BASIS_MISMATCH", fresh,
                      "some symbols were not written: their new bars disagree with the stored history (different "
                      "price basis or unit, or a re-adjustment); see the crawl log. Needs your decision: "
                      "`ai-scanner refresh --rebase` replaces their history from the source (old rows are archived).")
    if rc not in (0, 3):
        return finish("failed", "CRAWL_FAILED", fresh, f"the crawler exited with code {rc}")
    if rc == 0 and fresh["status"] == "FRESH":
        return finish("completed", None, fresh, "refreshed")
    return finish("partial", "CRAWL_MAX_CALLS" if rc == 3 else "STALE_AFTER_CRAWL", fresh,
                  "newest bar is behind the expected session; rerun to resume")
