"""Tests for the S1 data refresh slice: session rules, freshness, observed-bars calendar, refresh run.

Synthetic databases and fake health/crawl functions only: no network, no vnstock, no real data.
Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_ingest -v
"""
import datetime as dt
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_stock_scanner.config import Settings  # noqa: E402
from ai_stock_scanner.holdings import commands as hc  # noqa: E402
from ai_stock_scanner.ingest import calendar_sync as cal  # noqa: E402
from ai_stock_scanner.ingest import refresh as rf  # noqa: E402
from ai_stock_scanner.ingest import sessions as ss  # noqa: E402
from ai_stock_scanner.storage.db import connect, init_database  # noqa: E402
from ai_stock_scanner.storage.schema import APP_STATE_MIGRATIONS, SCANNER_MIGRATIONS  # noqa: E402

VN = ss.VN_TZ
D = dt.date


def at(y, m, d, hh=16, mm=0):
    return dt.datetime(y, m, d, hh, mm, tzinfo=VN)


def weekdays(start: dt.date, end: dt.date):
    d = start
    while d <= end:
        if d.weekday() < 5:
            yield d.isoformat()
        d += dt.timedelta(days=1)


def make_crawl_db(path: Path, index_dates=(), equity=None, symbols=None):
    """equity: {symbol: [dates]}; symbols: {symbol: exchange}. Mirrors the backfill's daily_bars / symbols tables."""
    conn = sqlite3.connect(path)
    conn.executescript(
        "CREATE TABLE IF NOT EXISTS symbols(symbol TEXT PRIMARY KEY, exchange TEXT, organ_name TEXT, icb_code_lv2 TEXT,"
        " in_vn100 INTEGER, tier INTEGER, snapshot_at TEXT);"
        "CREATE TABLE IF NOT EXISTS daily_bars(symbol TEXT, d TEXT, batch TEXT, open REAL, high REAL, low REAL,"
        " close REAL, volume INTEGER, source TEXT, retrieved_at TEXT, PRIMARY KEY(symbol,d,batch)) WITHOUT ROWID;")
    add_bars(conn, "VNINDEX", index_dates)
    for sym, dates in (equity or {}).items():
        add_bars(conn, sym, dates)
    for sym, ex in (symbols or {}).items():
        conn.execute("INSERT OR IGNORE INTO symbols(symbol,exchange,tier) VALUES(?,?,2)", (sym, ex))
    conn.commit()
    conn.close()


def add_bars(conn, symbol, dates):
    conn.executemany("INSERT OR IGNORE INTO daily_bars VALUES(?,?,?,?,?,?,?,?,?,?)",
                     [(symbol, d, "b", 1, 1, 1, 1, 100, "t", "x") for d in dates])


class TestSessionRules(unittest.TestCase):
    def test_expected_session_by_clock_and_weekday(self):
        self.assertEqual(ss.expected_session(at(2026, 12, 13, 10)), D(2026, 12, 11))        # Sunday -> Friday
        self.assertEqual(ss.expected_session(at(2026, 12, 11, 14, 0)), D(2026, 12, 10))     # before the close
        self.assertEqual(ss.expected_session(at(2026, 12, 11, 15, 30)), D(2026, 12, 11))    # at the data-ready time
        self.assertEqual(ss.expected_session(at(2026, 12, 14, 9, 0)), D(2026, 12, 11))      # Monday morning

    def test_known_closed_days_are_skipped(self):
        self.assertEqual(ss.expected_session(at(2026, 12, 14, 16), {D(2026, 12, 14)}), D(2026, 12, 11))

    def test_sessions_between_counts_weekdays_only(self):
        got = ss.sessions_between(D(2026, 12, 4), D(2026, 12, 14))
        self.assertEqual(got, [D(2026, 12, 7), D(2026, 12, 8), D(2026, 12, 9), D(2026, 12, 10), D(2026, 12, 11),
                               D(2026, 12, 14)])
        self.assertEqual(len(ss.sessions_between(D(2026, 12, 4), D(2026, 12, 14), {D(2026, 12, 8)})), 5)

    def test_aware_time_zone_is_respected(self):
        utc = dt.datetime(2026, 12, 11, 9, 0, tzinfo=dt.timezone.utc)      # 16:00 in Ho Chi Minh City
        self.assertEqual(ss.expected_session(utc), D(2026, 12, 11))


class TestFreshness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "crawl.sqlite"

    def test_fresh_stale_and_empty(self):
        days = list(weekdays(D(2026, 12, 1), D(2026, 12, 11)))
        make_crawl_db(self.db, days, {"AAA": days, "BBB": days[:-1]}, {"AAA": "HOSE", "BBB": "HOSE"})
        f = ss.freshness_report(self.db, at(2026, 12, 13))
        self.assertEqual((f.status, f.sessions_behind, f.latest_bar), ("FRESH", 0, "2026-12-11"))
        self.assertEqual((f.symbols_on_latest, f.symbols_recently_active, f.coverage), (1, 2, 0.5))
        stale = ss.freshness_report(self.db, at(2026, 12, 15))
        self.assertEqual((stale.status, stale.sessions_behind), ("STALE", 2))      # 14th and 15th
        self.assertIn("may be presented as current", ss.render_freshness(stale))

    def test_index_symbols_are_not_counted_as_stocks(self):
        make_crawl_db(self.db, ["2026-12-11"], {"VN30": ["2026-12-11"], "AAA": ["2026-12-11"]})
        self.assertEqual(ss.freshness_report(self.db, at(2026, 12, 11)).symbols_on_latest, 1)

    def test_missing_or_empty_cache_is_empty_not_fresh(self):
        self.assertEqual(ss.freshness_report(Path(self.tmp.name) / "none.sqlite", at(2026, 12, 11)).status, "EMPTY")
        make_crawl_db(self.db)
        self.assertEqual(ss.freshness_report(self.db, at(2026, 12, 11)).status, "EMPTY")

    def test_known_holiday_is_not_counted_as_behind(self):
        make_crawl_db(self.db, ["2026-12-10"])
        self.assertEqual(ss.freshness_report(self.db, at(2026, 12, 11)).sessions_behind, 1)
        self.assertEqual(ss.freshness_report(self.db, at(2026, 12, 11), {D(2026, 12, 11)}).sessions_behind, 0)

    def test_crawl_cache_is_opened_read_only(self):
        make_crawl_db(self.db, ["2026-12-11"])
        before = self.db.read_bytes()
        ss.freshness_report(self.db, at(2026, 12, 11))
        self.assertEqual(self.db.read_bytes(), before)


class TestCalendar(unittest.TestCase):
    def test_derive_rows_rules(self):
        index = {"2026-12-07", "2026-12-08", "2026-12-10", "2026-12-11"}    # the 9th: no index bar and no equity bars
        rows = {d: (s, src) for d, s, src in cal.derive_rows(index, {}, D(2026, 12, 15))}
        self.assertEqual(rows["2026-12-07"], ("open", "observed_bars"))
        self.assertEqual(rows["2026-12-09"], ("closed", "observed_no_bars"))
        self.assertEqual(rows["2026-12-12"], ("closed", "rule_weekend"))
        self.assertEqual(rows["2026-12-14"][0], "unconfirmed")               # after the last observed bar
        self.assertEqual(rows["2026-12-15"][0], "unconfirmed")

    def test_missing_index_bar_alone_does_not_close_a_day(self):
        index = {"2026-12-07", "2026-12-09"}
        rows = {d: s for d, s, _ in cal.derive_rows(index, {"2026-12-08": 50}, D(2026, 12, 9))}
        self.assertEqual(rows["2026-12-08"], "open")                         # equity bars show the market traded
        rows = {d: s for d, s, _ in cal.derive_rows(index, {"2026-12-08": 3}, D(2026, 12, 9))}
        self.assertEqual(rows["2026-12-08"], "closed")                       # 3 stray bars are below the threshold

    def test_no_observations_gives_no_rows(self):
        self.assertEqual(cal.derive_rows(set(), {}, D(2026, 12, 11)), [])

    def test_sync_is_idempotent_resolves_unconfirmed_and_reports_conflicts(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            crawl = Path(t) / "c.sqlite"
            make_crawl_db(crawl, ["2026-12-09", "2026-12-10"])
            scanner = init_database(Path(t) / "s.sqlite", SCANNER_MIGRATIONS, db_kind="scanner", data_mode="fixture")
            try:
                now = at(2026, 12, 11)
                r1 = cal.sync_calendar(crawl, scanner, now, exchanges=("HOSE",))
                self.assertGreater(r1.written, 0)
                self.assertEqual(r1.unconfirmed, 1)                          # Dec 11 has no bar yet
                self.assertEqual(cal.sync_calendar(crawl, scanner, now, exchanges=("HOSE",)).written, 0)
                add = sqlite3.connect(crawl)
                add_bars(add, "VNINDEX", ["2026-12-11"])
                add.commit()
                add.close()
                r2 = cal.sync_calendar(crawl, scanner, now, exchanges=("HOSE",))
                self.assertEqual((r2.resolved, r2.unconfirmed), (1, 0))
                self.assertEqual(scanner.execute("SELECT state FROM exchange_session WHERE exchange='HOSE' AND "
                                                 "session_date='2026-12-11'").fetchone()[0], "open")
                scanner.execute("UPDATE exchange_session SET state='closed', source='manual' WHERE "
                                "session_date='2026-12-10'")
                r3 = cal.sync_calendar(crawl, scanner, now, exchanges=("HOSE",))
                self.assertEqual(r3.conflicts, 1)                            # reported, not overwritten
                self.assertEqual(scanner.execute("SELECT state FROM exchange_session WHERE session_date="
                                                 "'2026-12-10'").fetchone()[0], "closed")
                self.assertEqual(scanner.execute("SELECT coverage_to FROM calendar_coverage").fetchone()[0], "2026-12-11")
            finally:
                scanner.close()


class TestRefreshRun(unittest.TestCase):
    NOW = at(2026, 12, 14, 16)           # Monday after the close: the expected session is 2026-12-14

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.settings = Settings(data_dir=Path(self.tmp.name), vnstock={"source": "tcbs"})
        days = list(weekdays(D(2026, 12, 1), D(2026, 12, 11)))
        make_crawl_db(self.settings.crawl_db, days, {"AAA": days}, {"AAA": "HOSE"})
        self.calls = []
        patch = mock.patch.object(rf, "fetch_world")             # never the network, whatever source this machine has set
        self.world = patch.start()
        self.addCleanup(patch.stop)

    def runs(self):
        c = connect(self.settings.scanner_db, readonly=True)
        try:
            return c.execute("SELECT status, error_code, data_cutoff, is_partial, attempt FROM analysis_run "
                             "ORDER BY run_id").fetchall()
        finally:
            c.close()

    def crawl_to(self, last_day, rc=0):
        def fake(settings, symbols):
            self.calls.append(symbols)
            conn = sqlite3.connect(settings.crawl_db)
            add_bars(conn, "VNINDEX", weekdays(D(2026, 12, 12), last_day))
            add_bars(conn, "AAA", weekdays(D(2026, 12, 12), last_day))
            conn.commit()
            conn.close()
            return rc
        return fake

    def test_blocked_licence_keeps_data_and_never_claims_fresh(self):
        r = rf.refresh(self.settings, now=self.NOW, health=lambda s: rf.Health(False, "VNSTOCK_AUTH_PROTOCOL"),
                       crawl=self.crawl_to(D(2026, 12, 14)))
        self.assertEqual((r.status, r.error_code), ("blocked", "VNSTOCK_AUTH_PROTOCOL"))
        self.assertEqual(self.calls, [])                                   # no crawl was attempted
        self.world.assert_not_called()
        self.assertEqual(r.freshness["status"], "STALE")
        self.assertEqual(self.runs(), [("blocked", "VNSTOCK_AUTH_PROTOCOL", None, 0, 1)])

    def test_blocked_runs_do_not_consume_retries_and_recover_when_fixed(self):
        bad = lambda s: rf.Health(False, "VNSTOCK_AUTH_PROTOCOL")  # noqa: E731
        for _ in range(3):
            rf.refresh(self.settings, now=self.NOW, health=bad, crawl=self.crawl_to(D(2026, 12, 14)))
        r = rf.refresh(self.settings, now=self.NOW, health=lambda s: rf.Health(True), crawl=self.crawl_to(D(2026, 12, 14)))
        self.assertEqual(r.status, "completed")
        self.assertEqual([x[0] for x in self.runs()], ["blocked"] * 3 + ["completed"])

    def test_completed_run_and_idempotent_second_call(self):
        ok = lambda s: rf.Health(True)  # noqa: E731
        r = rf.refresh(self.settings, now=self.NOW, health=ok, crawl=self.crawl_to(D(2026, 12, 14)))
        self.assertEqual(r.status, "completed")
        self.assertEqual(self.runs(), [("completed", None, "2026-12-14", 0, 1)])
        again = rf.refresh(self.settings, now=self.NOW, health=ok, crawl=self.crawl_to(D(2026, 12, 14)))
        self.assertEqual(again.status, "already_completed")
        self.assertEqual(len(self.calls), 1)                               # the crawler did not run twice
        c = connect(self.settings.scanner_db, readonly=True)
        self.addCleanup(c.close)
        self.assertEqual(c.execute("SELECT state FROM exchange_session WHERE exchange='HOSE' AND "
                                   "session_date='2026-12-14'").fetchone()[0], "open")   # calendar synced

    def test_partial_when_the_crawl_stops_early_or_leaves_data_behind(self):
        ok = lambda s: rf.Health(True)  # noqa: E731
        r = rf.refresh(self.settings, now=self.NOW, health=ok, crawl=self.crawl_to(D(2026, 12, 12), rc=3))
        self.assertEqual((r.status, r.error_code), ("partial", "CRAWL_MAX_CALLS"))
        r = rf.refresh(self.settings, now=self.NOW, health=ok, crawl=self.crawl_to(D(2026, 12, 12), rc=0))
        self.assertEqual((r.status, r.error_code), ("partial", "STALE_AFTER_CRAWL"))
        self.assertEqual([x[3] for x in self.runs()], [1, 1])
        self.assertEqual([x[4] for x in self.runs()], [1, 2])               # attempts are counted per session

    def test_crawler_policy_stop_is_blocked_and_other_codes_fail(self):
        ok = lambda s: rf.Health(True)  # noqa: E731
        self.assertEqual(rf.refresh(self.settings, now=self.NOW, health=ok, crawl=lambda s, y: 2).status, "blocked")
        self.assertEqual(rf.refresh(self.settings, now=self.NOW, health=ok, crawl=lambda s, y: 1).status, "failed")

    def test_crash_never_leaves_a_run_stuck_in_running(self):
        def boom(settings, symbols):
            raise RuntimeError("secret detail must not be stored")
        with self.assertRaises(RuntimeError):
            rf.refresh(self.settings, now=self.NOW, health=lambda s: rf.Health(True), crawl=boom)
        rows = self.runs()
        self.assertEqual(rows[0][0], "failed")
        self.assertEqual(rows[0][1], "RUNTIMEERROR")                         # class name only
        again = rf.refresh(self.settings, now=self.NOW, health=lambda s: rf.Health(True), crawl=self.crawl_to(D(2026, 12, 14)))
        self.assertEqual(again.status, "completed")

    def test_second_writer_is_refused_and_a_dead_lease_is_recovered(self):
        init_database(self.settings.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real").close()
        c = connect(self.settings.scanner_db)
        started = lambda t: t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
        c.execute("INSERT INTO analysis_run(kind,session_date,trigger,status,started_at) VALUES('scan','2026-12-14',"
                  "'manual','running',?)", (started(self.NOW - dt.timedelta(hours=1)),))
        r = rf.refresh(self.settings, now=self.NOW, health=lambda s: rf.Health(True), crawl=self.crawl_to(D(2026, 12, 14)))
        self.assertEqual((r.status, r.error_code), ("busy", "RUN_ACTIVE"))
        c.execute("UPDATE analysis_run SET started_at=? WHERE status='running'", (started(self.NOW - dt.timedelta(hours=13)),))
        r = rf.refresh(self.settings, now=self.NOW, health=lambda s: rf.Health(True), crawl=self.crawl_to(D(2026, 12, 14)))
        self.assertEqual(r.status, "completed")
        self.assertEqual(c.execute("SELECT status, error_code FROM analysis_run WHERE kind='scan'").fetchone(),
                         ("abandoned", "STALE_LEASE"))
        c.close()

    def test_scope_is_indices_plus_named_symbols_and_full_is_explicit(self):
        ok = lambda s: rf.Health(True)  # noqa: E731
        rf.refresh(self.settings, now=self.NOW, health=ok, crawl=self.crawl_to(D(2026, 12, 14)), symbols=["fpt"])
        self.assertEqual(self.calls[0], sorted(set(ss.INDEX_SYMBOLS) | {"fpt"}))
        self.calls.clear()
        rf.refresh(self.settings, now=at(2026, 12, 15), health=ok, crawl=self.crawl_to(D(2026, 12, 15)), full=True)
        self.assertEqual(self.calls, [None])

    def test_the_default_scope_reads_liquid_and_owned_names_but_named_symbols_stay_quick(self):   # A-F17-a
        days = list(weekdays(D(2026, 11, 2), D(2026, 12, 11)))
        conn = sqlite3.connect(self.settings.crawl_db)
        for sym, vol, tier, ds in (("LIQ", 200_000, 2, days), ("THN", 80_000, 2, days), ("DEL", 900_000, 4, days),
                                   ("OLD", 900_000, 3, list(weekdays(D(2026, 8, 3), D(2026, 9, 11)))), ("NEW", 900_000, 2, days[-19:]),
                                   ("E1VFVN30", 900_000, 1, days)):
            conn.execute("INSERT INTO symbols(symbol,exchange,tier) VALUES(?,'HOSE',?)", (sym, tier))
            conn.executemany("INSERT INTO daily_bars VALUES(?,?,'b',20,20,20,20,?,'t','x')", [(sym, d, vol) for d in ds])
        conn.commit()
        conn.close()
        self.assertEqual(rf.liquid_symbols(self.settings), ["LIQ"])                 # 4 bn; THN trades 1.6 bn a day
        self.assertEqual(rf.liquid_coverage(self.settings, "2026-12-11"), 1.0)
        self.assertEqual(rf.liquid_coverage(self.settings, "2026-12-14"), 0.0)
        app = init_database(self.settings.app_state_db, APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="real")
        hc.add_trade(app, ticker="THN", side="buy", trade_date="2026-12-01", quantity=100, price_vnd=20_000, allow_unknown_ticker=True)
        app.close()
        ok = lambda s: rf.Health(True)  # noqa: E731
        rf.refresh(self.settings, now=self.NOW, health=ok, crawl=self.crawl_to(D(2026, 12, 14)))
        self.assertEqual(self.calls[0], sorted([*ss.INDEX_SYMBOLS, "LIQ", "THN"]))
        rf.refresh(self.settings, now=at(2026, 12, 15), health=ok, crawl=self.crawl_to(D(2026, 12, 15)), symbols=["AAA"])
        self.assertEqual(self.calls[1], sorted([*ss.INDEX_SYMBOLS, "AAA"]))

    def test_error_code_is_extracted_without_keeping_raw_text(self):
        text = "Lỗi (VNSTOCK_AUTH_PROTOCOL): Máy chủ giấy phép trả về phản hồi không mong đợi\n  → pip install -U vnstock"
        self.assertEqual(rf.ERROR_CODE.search(text).group(1), "VNSTOCK_AUTH_PROTOCOL")

    def settings_ignoring_env(self, **kw):
        """Settings as the file/arguments give them: an AIS_VNSTOCK__SOURCE set on this machine would win."""
        from unittest import mock
        env = {k: v for k, v in os.environ.items() if k.upper() != "AIS_VNSTOCK__SOURCE"}
        with mock.patch.dict(os.environ, env, clear=True):
            return Settings(data_dir=Path(self.tmp.name), **kw)

    def test_no_source_chosen_is_blocked_before_any_call(self):
        s = self.settings_ignoring_env()
        self.assertIsNone(s.vnstock.source)
        probed = []
        r = rf.refresh(s, now=self.NOW, health=lambda x: probed.append(x) or rf.Health(True),
                       crawl=self.crawl_to(D(2026, 12, 14)))
        self.assertEqual((r.status, r.error_code), ("blocked", "VNSTOCK_SOURCE_MISSING"))
        self.assertEqual((self.calls, probed), ([], []))
        self.assertEqual(r.freshness["status"], "STALE")

    def test_unknown_source_is_refused_by_the_settings(self):
        with self.assertRaises(ValueError):
            self.settings_ignoring_env(vnstock={"source": "vci"})

    def test_basis_mismatch_is_partial_and_never_fresh(self):
        ok = lambda s: rf.Health(True)  # noqa: E731
        r = rf.refresh(self.settings, now=self.NOW, health=ok, crawl=self.crawl_to(D(2026, 12, 14), rc=4))
        self.assertEqual((r.status, r.error_code), ("partial", "BASIS_MISMATCH"))
        self.assertIsNone(self.runs()[-1][2])                               # no data cutoff is claimed

    def test_wider_request_after_a_completed_one_runs_as_the_next_vintage(self):
        ok = lambda s: rf.Health(True)  # noqa: E731
        first = rf.refresh(self.settings, now=self.NOW, health=ok, crawl=self.crawl_to(D(2026, 12, 14)))
        self.assertEqual(first.status, "completed")
        self.assertEqual(rf.refresh(self.settings, now=self.NOW, health=ok,
                                    crawl=self.crawl_to(D(2026, 12, 14))).status, "already_completed")
        wide = rf.refresh(self.settings, now=self.NOW, health=ok, crawl=self.crawl_to(D(2026, 12, 14)), full=True)
        self.assertEqual(wide.status, "completed")
        self.assertEqual(self.calls, [sorted(ss.INDEX_SYMBOLS), None])
        c = connect(self.settings.scanner_db, readonly=True)
        self.addCleanup(c.close)
        self.assertEqual(c.execute("SELECT vintage_seq, supersedes_run_id FROM analysis_run WHERE status='completed' "
                                   "ORDER BY run_id").fetchall(), [(0, None), (1, first.run_id)])

    def test_a_quick_refresh_does_not_stand_in_for_the_scheduled_one(self):                 # spec v6 A-F17-a
        from unittest import mock
        kw = dict(now=self.NOW, health=lambda s: rf.Health(True), crawl=self.crawl_to(D(2026, 12, 14)))
        self.assertEqual(rf.refresh(self.settings, symbols=["FPT"], **kw).status, "completed")
        with mock.patch.object(rf, "liquid_coverage", return_value=0.1):
            self.assertEqual(rf.refresh(self.settings, **kw).status, "completed")
        self.assertEqual(rf.refresh(self.settings, **kw).status, "already_completed")
        self.assertEqual(len(self.calls), 2)

    def test_rebase_is_passed_to_the_crawler_only_when_asked(self):
        ok = lambda s: rf.Health(True)  # noqa: E731
        seen = []

        def crawl(settings, symbols, **kw):
            seen.append(kw)
            return self.crawl_to(D(2026, 12, 14))(settings, symbols)
        rf.refresh(self.settings, now=self.NOW, health=ok, crawl=crawl)
        rf.refresh(self.settings, now=self.NOW, health=ok, crawl=crawl, rebase=True)
        self.assertEqual(seen, [{}, {"rebase": True}])
        from unittest import mock
        with mock.patch.object(rf.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            rf.crawl_daily(self.settings, None, rebase=True)
        self.assertIn("--rebase", run.call_args.args[0])

    def test_crawler_is_given_the_configured_source(self):
        from unittest import mock
        with mock.patch.object(rf.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            rf.crawl_daily(self.settings, ["VNINDEX", "FPT"])
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[cmd.index("--source") + 1], self.settings.vnstock.source)   # AIS_ env may override
        self.assertEqual(cmd[cmd.index("--symbols") + 1], "VNINDEX,FPT")

    def test_missing_vnstock_environment_is_reported_as_blocked_input(self):
        s = Settings(data_dir=Path(self.tmp.name), vnstock={"python": Path(self.tmp.name) / "nope" / "python.exe"})
        self.assertEqual(rf.vnstock_health(s), rf.Health(False, "VNSTOCK_ENV_MISSING"))


if __name__ == "__main__":
    unittest.main()
