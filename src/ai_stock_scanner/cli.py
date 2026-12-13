"""Command line entry point: `ai-scanner <command>`. Batch commands stay idempotent so a scheduler can nudge them."""
from __future__ import annotations

import argparse
import datetime as dt
import sqlite3
import sys
from pathlib import Path

from ai_stock_scanner import __version__
from ai_stock_scanner.config import ROOT, ConfigError, load_settings
from ai_stock_scanner.demo import render, run_demo
from ai_stock_scanner.ingest.calendar_sync import sync_calendar
from ai_stock_scanner.ingest.refresh import CRAWL_DELAY_S, refresh
from ai_stock_scanner.ingest.sessions import closed_dates, freshness_report, render_freshness
from ai_stock_scanner.storage.db import MigrationError, init_database, sqlite_wal_reset_safe
from ai_stock_scanner.storage.schema import APP_STATE_MIGRATIONS, SCANNER_MIGRATIONS


def cmd_check_sqlite(args) -> int:
    ok = sqlite_wal_reset_safe()
    print(f"SQLite {sqlite3.sqlite_version}: " + ("WAL-reset fix present" if ok else
          "WARNING: this build predates the WAL-reset fix (3.44.6 / 3.50.7 / 3.51.3); see ADR-004"))
    return 0 if ok else 1


def cmd_init_db(args) -> int:
    settings = load_settings(args.config)
    for path, migrations, kind in ((settings.scanner_db, SCANNER_MIGRATIONS, "scanner"),
                                   (settings.app_state_db, APP_STATE_MIGRATIONS, "app_state")):
        init_database(path, migrations, db_kind=kind, data_mode=args.data_mode).close()
        print(f"ready: {path} (data_mode={args.data_mode})")
    return 0


def cmd_demo(args) -> int:
    print(render(run_demo(Path(args.dir) if args.dir else ROOT / "data" / "demo")))
    return 0


def _now():
    return dt.datetime.now(dt.timezone.utc)


def cmd_freshness(args) -> int:
    settings = load_settings(args.config)
    f = freshness_report(settings.crawl_db, _now(), closed_dates(settings.scanner_db))
    print(render_freshness(f))
    return 0 if f.status == "FRESH" else 1


def cmd_calendar_sync(args) -> int:
    settings = load_settings(args.config)
    scanner = init_database(settings.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")
    try:
        r = sync_calendar(settings.crawl_db, scanner, _now())
    finally:
        scanner.close()
    print(f"calendar: {r.written} written, {r.resolved} resolved, {r.unconfirmed} unconfirmed, "
          f"{r.conflicts} conflicts left unchanged; observed through {r.coverage_to}")
    return 0 if r.conflicts == 0 else 1


def cmd_refresh(args) -> int:
    settings = load_settings(args.config)
    if args.all:
        n = 1500
        print(f"--all: about {n} calls at {CRAWL_DELAY_S} s spacing, roughly {n * CRAWL_DELAY_S / 3600:.1f} hours.")
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    r = refresh(settings, now=_now(), symbols=symbols, full=args.all)
    print(f"refresh: {r.status}" + (f" ({r.error_code})" if r.error_code else "") + f" - {r.message}")
    if r.freshness:
        from ai_stock_scanner.ingest.sessions import Freshness
        print(render_freshness(Freshness(**r.freshness)))
    return 0 if r.status in ("completed", "already_completed") else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ai-scanner", description="Local end-of-day scanner (analysis and alerts only).")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("check-sqlite", help="report whether this SQLite build has the WAL-reset fix").set_defaults(func=cmd_check_sqlite)
    q = sub.add_parser("init-db", help="create or migrate scanner.sqlite and app_state.sqlite")
    q.add_argument("--config", type=Path, default=None, help="YAML settings file (default: built-in defaults)")
    q.add_argument("--data-mode", choices=("fixture", "real"), default="real")
    q.set_defaults(func=cmd_init_db)
    for name, fn, text in (("freshness", cmd_freshness, "report how current the local daily bars are (read-only)"),
                           ("calendar-sync", cmd_calendar_sync, "derive the exchange calendar from observed bars")):
        c = sub.add_parser(name, help=text)
        c.add_argument("--config", type=Path, default=None)
        c.set_defaults(func=fn)
    r = sub.add_parser("refresh", help="top up daily bars through the vnstock environment, then report freshness")
    r.add_argument("--config", type=Path, default=None)
    r.add_argument("--symbols", default="", help="extra comma-separated symbols (indices and watchlist are always included)")
    r.add_argument("--all", action="store_true", help="every live symbol: about 4 hours at the 10 s crawl spacing")
    r.set_defaults(func=cmd_refresh)
    d = sub.add_parser("demo", help="run the labelled synthetic demo (no credentials, no real data)")
    d.add_argument("--dir", default=None, help="demo directory (default: data/demo)")
    d.set_defaults(func=cmd_demo)
    return p


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ConfigError, MigrationError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
