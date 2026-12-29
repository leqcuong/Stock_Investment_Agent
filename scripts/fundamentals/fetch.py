"""Quarterly financial statements through vnstock (generation 6) into data/fundamentals.sqlite (spec v3 S11b).

The only writer of fundamentals.sqlite. Per symbol it reads, from the one source named by --source (fhsc):
  IS  income statement, quarterly       BS  balance sheet, quarterly       CF  cash flow, quarterly
  RATIO_Y  the source's annual ratios (P/E, P/B, EPS, ROE, dividend yield, ...); period = the year
  events   dividends, bonus shares and rights (spec v6 F17.5; fhsc lists them from about 2023)
About 20 s per statement (the client paces itself), so about 75 s per symbol.

Storage is append-only and point-in-time: fin_fetch has one row per statement read (done, failed or blocked); fin_line
keeps a value only when it differs from the latest value stored for the same (symbol, statement, period, line), with the
fetch that first saw it. A restated quarter therefore keeps both values and when each was seen. Statement values are VND;
ratio units are the source's own (see docs/THIRD_PARTY.md).

Reading the source needs the user's Open API key for it, stored by the user with `vnstock keys set <source>`; this script
never reads, prints or stores a key. An expired or refused key stops the run (status 'blocked', exit code 2); a quota
limit waits. The data is for the key holder's own use and is not redistributed.

Run with the vnstock venv (the app does this for `ai-scanner fundamentals`):
  & "$HOME\\.venv\\Scripts\\python.exe" -X utf8 scripts\\fundamentals\\fetch.py run --source fhsc --symbols FPT,VCB
  & "$HOME\\.venv\\Scripts\\python.exe" -X utf8 scripts\\fundamentals\\fetch.py status
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import re
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "backfill"))
from backfill import classify, prevent_sleep  # noqa: E402  - one error policy for every vnstock call

DB = ROOT / "data" / "fundamentals.sqlite"
LOGS = ROOT / "logs"
SOURCES = ("fhsc",)                       # vnstock 6 sources with Vietnamese financial statements and a key of their own
STATEMENTS = ("IS", "BS", "CF", "RATIO_Y")
EVENTS = "EVENTS"
METHOD = {"IS": "income_statement", "BS": "balance_sheet", "CF": "cash_flow"}
DELAY_S = 1.0                             # between statements; the vnstock client already paces its own requests
LIMIT_WAIT_S, LIMIT_MAX_WAIT_S = 60, 900
RETRY_WAITS = (10, 30)
STALE_LEASE = dt.timedelta(hours=12)
EXIT_OK, EXIT_STOPPED, EXIT_BUSY, EXIT_FAILED = 0, 2, 3, 4

SCHEMA = (Path(__file__).with_name("schema.sql")).read_text(encoding="utf-8")   # shared with the app's tests


class StopRun(Exception):
    """The source refused the key or the policy (or a quota limit persisted): stop the whole run."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.executescript(SCHEMA)
    return conn


# --------------------------------------------------------------------------------------------------- source
class VnstockStatements:
    """Thin wrapper over vnstock generation 6 `Fundamental(source).equity(symbol)`. Returns rows
    [(period, line_id, name, level, order, unit, value)] and meta {company_type, envelope_sha256, retrieved_at}."""

    def __init__(self, source: str):
        if source not in SOURCES:
            raise ValueError(f"unknown source {source!r}; expected one of {', '.join(SOURCES)}")
        from vnstock import Fundamental, Reference  # imported late so tests need no vnstock
        self.source, self._F, self._R = source, Fundamental, Reference

    @staticmethod
    def _meta(df) -> dict:
        a = getattr(df, "attrs", {}) or {}
        env = a.get("envelope_sha256")
        got = a.get("retrieved_at")
        return {"company_type": a.get("company_type"),
                "envelope_sha256": hashlib.sha256("".join(env).encode()).hexdigest() if isinstance(env, list) else env,
                "retrieved_at": got.get("to") if isinstance(got, dict) else got}

    def read(self, symbol: str, statement: str):
        eq = self._F(self.source).equity(symbol)
        if statement == "RATIO_Y":
            df = eq.ratio(period="annual")
            rows = []
            for rec in df.to_dict("records"):
                year = rec.get("year")
                for k, v in rec.items():
                    if k not in ("year", "quarter") and year is not None:
                        rows.append((str(int(year)), k, k, None, None, None, v))
            return rows, self._meta(df)
        df = getattr(eq, METHOD[statement])(period="quarter")
        rows = [(r["period"], r["id"], r["name"], r["level"], r["order"], r["unit"], r["value"]) for r in df.to_dict("records")]
        return rows, self._meta(df)

    def events(self, symbol: str):
        """([(event_type, ex_date, record_date, payment_date, ratio_text, ratio, cash_per_share, exercise_price, title)],
        rows dropped by the client for want of a date)."""
        df = self._R(self.source).company(symbol).events(compat="v6")
        rows = [(r["event_type"], r["ex_right_date"], r["record_date"], r["payment_date"], r["ratio_text"], r["ratio"],
                 r["cash_per_share"], r["exercise_price"], r["event_title"]) for r in df.to_dict("records")]
        return rows, int((getattr(df, "attrs", {}) or {}).get("rows_dropped_missing_required") or 0)


def _text(v) -> str | None:
    s = "" if v is None else str(v).strip()
    return None if s in ("", "<NA>", "nan", "NaT", "None") else s


def _day(v) -> str | None:
    m = re.match(r"\d{4}-\d{2}-\d{2}", str(v))
    return m.group(0) if m else None


def _num(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else f


def _int(v) -> int | None:
    try:
        return None if v is None or (isinstance(v, float) and math.isnan(v)) else int(v)
    except (TypeError, ValueError):
        return None


def _same(a: float | None, b: float | None) -> bool:
    if a is None or b is None:
        return a is b
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


# --------------------------------------------------------------------------------------------------- run
class Fetcher:
    def __init__(self, source, db: Path = DB, delay: float = DELAY_S, sleep=time.sleep, log=None,
                 limit_wait_s: int = LIMIT_WAIT_S, limit_max_wait_s: int = LIMIT_MAX_WAIT_S, retry_waits=RETRY_WAITS):
        self.src, self.db, self.delay, self._sleep = source, connect(db), delay, sleep
        self.log = log or self._log
        self.limit_wait_s, self.limit_max_wait_s, self.retry_waits = limit_wait_s, limit_max_wait_s, retry_waits

    @staticmethod
    def _log(msg: str) -> None:
        line = f"{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {msg}"
        print(line, flush=True)
        LOGS.mkdir(exist_ok=True)
        with open(LOGS / "fundamentals.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def close(self):
        self.db.close()

    def _call(self, symbol: str, statement: str):
        """Returns (rows, meta), or (rows, undated) for EVENTS, or raises StopRun / RuntimeError(code)."""
        attempt, waited = 0, 0
        while True:
            try:
                return self.src.events(symbol) if statement == EVENTS else self.src.read(symbol, statement)
            except KeyboardInterrupt:
                raise
            except Exception as e:  # noqa: BLE001 - classified below
                kind, code = classify(e), str(getattr(e, "code", "") or type(e).__name__)
                if kind == "fatal":
                    raise StopRun(code) from e
                if kind == "limit":
                    if waited >= self.limit_max_wait_s:
                        raise StopRun(f"RATE_LIMIT_PERSISTED:{code}") from e
                    self.log(f"quota limit ({code}); waiting {self.limit_wait_s} s")
                    self._sleep(self.limit_wait_s)
                    waited += self.limit_wait_s
                    continue
                if attempt < len(self.retry_waits):
                    self.log(f"{symbol} {statement}: transient error {code}; retry {attempt + 1}/{len(self.retry_waits)}")
                    self._sleep(self.retry_waits[attempt])
                    attempt += 1
                    continue
                raise RuntimeError(code) from e

    def _latest(self, symbol: str, statement: str) -> dict[tuple[str, str], float | None]:
        rows = self.db.execute(
            "SELECT period, line_id, value FROM (SELECT period, line_id, value, ROW_NUMBER() OVER (PARTITION BY period, line_id "
            "ORDER BY fetch_id DESC) AS rn FROM fin_line WHERE symbol=? AND statement=?) WHERE rn=1", (symbol, statement))
        return {(p, i): v for p, i, v in rows}

    def _record(self, run_id, symbol, statement, status, *, code=None, rows=(), meta=None) -> int:
        """One fin_fetch row and its changed lines, in one transaction. Returns the number of lines stored."""
        meta, now = meta or {}, utc_now()
        rows = [(str(p), str(i), n, _int(lv), _int(o), u, _num(v)) for p, i, n, lv, o, u, v in rows if p and i]
        prior = self._latest(symbol, statement) if rows else {}
        changed = [r for r in rows if (r[0], r[1]) not in prior or not _same(prior[(r[0], r[1])], r[6])]
        periods = sorted({r[0] for r in rows})
        self.db.execute("BEGIN IMMEDIATE")
        try:
            fid = self.db.execute(
                "INSERT INTO fin_fetch(run_id,symbol,statement,source,status,error_code,company_type,latest_period,n_periods,"
                "n_changed,envelope_sha256,retrieved_at,fetched_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (run_id, symbol, statement, self.src.source, status, code, meta.get("company_type"), periods[-1] if periods else None,
                 len(periods), len(changed), meta.get("envelope_sha256"), meta.get("retrieved_at"), now)).lastrowid
            self.db.executemany("INSERT INTO fin_line VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                                [(symbol, statement, p, i, n, lv, o, u, v, fid, now) for p, i, n, lv, o, u, v in changed])
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        return len(changed)

    def _record_events(self, run_id, symbol, status, *, code=None, rows=(), undated=None) -> bool:
        """One event_fetch row, plus the event list when it differs from the last one stored. True when it did."""
        now = utc_now()
        clean = sorted({(_text(t), _day(x), _day(r), _day(p), _text(rt), _num(ra), _num(ca), _num(ep), _text(ti))
                        for t, x, r, p, rt, ra, ca, ep, ti in rows if _text(t)}, key=repr)
        sha = hashlib.sha256(json.dumps(clean, ensure_ascii=False).encode()).hexdigest() if status == "done" else None
        prior = self.db.execute("SELECT COALESCE(set_fetch_id, fetch_id), content_sha256 FROM event_fetch WHERE symbol=? AND "
                                "status='done' ORDER BY fetch_id DESC LIMIT 1", (symbol,)).fetchone()
        same = bool(sha and prior and prior[1] == sha)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            fid = self.db.execute(
                "INSERT INTO event_fetch(run_id,symbol,source,status,error_code,n_events,n_undated,content_sha256,set_fetch_id,"
                "fetched_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (run_id, symbol, self.src.source, status, code, len(clean) if sha else None, undated, sha,
                 prior[0] if same else None, now)).lastrowid
            if sha and not same:
                self.db.executemany("INSERT INTO corp_event(fetch_id,seq,symbol,event_type,ex_date,record_date,payment_date,"
                                    "ratio_text,ratio,cash_per_share,exercise_price,title) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                                    [(fid, i, symbol, *r) for i, r in enumerate(clean)])
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        return bool(sha) and not same

    def _start(self, planned: int) -> int | None:
        floor = (dt.datetime.now(dt.timezone.utc) - STALE_LEASE).strftime("%Y-%m-%dT%H:%M:%S")
        self.db.execute("UPDATE fin_run SET status='abandoned', finished_at=?, error_code='STALE_LEASE' "
                        "WHERE status='running' AND started_at<?", (utc_now(), floor))
        if self.db.execute("SELECT 1 FROM fin_run WHERE status='running'").fetchone():
            return None
        return self.db.execute("INSERT INTO fin_run(source,started_at,status,planned) VALUES(?,?,'running',?)",
                               (self.src.source, utc_now(), planned)).lastrowid

    def _finish(self, run_id: int, status: str, code: str | None = None) -> None:
        self.db.execute("UPDATE fin_run SET status=?, finished_at=?, error_code=? WHERE run_id=?", (status, utc_now(), code, run_id))

    def run(self, symbols: list[str]) -> int:
        """Exit code: 0 every statement stored, 2 stopped (key, policy or quota: the rest is not read), 3 another fetch is
        running, 4 finished but some statements failed (they are retried next run)."""
        run_id = self._start(len(symbols))
        if run_id is None:
            self.log("another fundamentals fetch is running; nothing done")
            return EXIT_BUSY
        self.log(f"run {run_id}: {len(symbols)} symbol(s) from {self.src.source}")
        failed = 0
        try:
            for k, sym in enumerate(symbols, 1):
                for st in STATEMENTS:
                    try:
                        rows, meta = self._call(sym, st)
                    except StopRun as e:
                        self._record(run_id, sym, st, "blocked", code=e.code[:80])
                        self.log(f"STOPPED at {sym} {st}: {e.code}")
                        self._finish(run_id, "blocked", e.code[:80])
                        return EXIT_STOPPED
                    except RuntimeError as e:
                        failed += 1
                        self._record(run_id, sym, st, "failed", code=str(e)[:80])
                        self.log(f"{sym} {st}: failed ({e})")
                    else:
                        n = self._record(run_id, sym, st, "done", rows=rows, meta=meta)
                        self.log(f"{sym} {st}: {len({r[0] for r in rows})} period(s), {n} new or changed value(s)")
                    self._sleep(self.delay)
                try:
                    rows, undated = self._call(sym, EVENTS)
                except StopRun as e:
                    self._record_events(run_id, sym, "blocked", code=e.code[:80])
                    self.log(f"STOPPED at {sym} events: {e.code}")
                    self._finish(run_id, "blocked", e.code[:80])
                    return EXIT_STOPPED
                except RuntimeError as e:
                    failed += 1
                    self._record_events(run_id, sym, "failed", code=str(e)[:80])
                    self.log(f"{sym} events: failed ({e})")
                else:
                    new = self._record_events(run_id, sym, "done", rows=rows, undated=undated)
                    self.log(f"{sym} events: {len(rows)}{' (new list)' if new else ' (unchanged)'}")
                self._sleep(self.delay)
                self.log(f"{k}/{len(symbols)} {sym} done")
        except KeyboardInterrupt:
            self._finish(run_id, "abandoned", "INTERRUPTED")
            raise
        self._finish(run_id, "partial" if failed else "completed", f"{failed} statement(s) failed" if failed else None)
        return EXIT_FAILED if failed else EXIT_OK

    def status(self) -> str:
        r = self.db.execute("SELECT run_id, status, started_at, finished_at, planned, error_code FROM fin_run ORDER BY run_id DESC LIMIT 1").fetchone()
        n = self.db.execute("SELECT COUNT(DISTINCT symbol), COUNT(*) FROM fin_fetch WHERE status='done'").fetchone()
        return json.dumps({"last_run": dict(zip(("run_id", "status", "started_at", "finished_at", "planned", "error_code"), r)) if r else None,
                           "symbols": n[0], "statements_done": n[1]})


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["run", "status"])
    ap.add_argument("--source", choices=SOURCES, default=None, help="needs your key: vnstock keys set <source>")
    ap.add_argument("--symbols", default="", help="comma list, in the order to fetch")
    ap.add_argument("--db", type=Path, default=DB)
    ap.add_argument("--delay", type=float, default=DELAY_S)
    args = ap.parse_args(argv)
    if args.command == "status":
        f = Fetcher(None, db=args.db)
        print(f.status())
        f.close()
        return EXIT_OK
    syms = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    if not args.source or not syms:
        print("pass --source and --symbols", file=sys.stderr)
        return EXIT_STOPPED
    prevent_sleep()
    f = Fetcher(VnstockStatements(args.source), db=args.db, delay=args.delay)
    try:
        return f.run(syms)
    finally:
        f.close()


if __name__ == "__main__":
    sys.exit(main())
