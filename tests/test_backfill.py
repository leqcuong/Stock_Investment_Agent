"""Tests for scripts/backfill/backfill.py using a fake source (no network, no vnstock).

Run: & "$HOME\\.venv\\Scripts\\python.exe" -m unittest discover -s tests -v
"""
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "backfill"))
import backfill as bf  # noqa: E402

TODAY = dt.date(2026, 11, 5)


class VnError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def make_df(rows):
    return pd.DataFrame(rows, columns=["time", "open", "high", "low", "close", "volume"])


def day_df(start, end):
    days = pd.bdate_range(start, end, tz="Asia/Ho_Chi_Minh") + pd.Timedelta(hours=7)
    return make_df([(t, 10.0, 11.0, 9.0, 10.5, 1000) for t in days])


class FakeSource:
    """Minute source with a fixed density of bars per calendar day; enforces a 20,000-row cap."""

    def __init__(self, per_day=100, errors=None):
        self.per_day, self.errors, self.calls = per_day, list(errors or []), []

    def _maybe_raise(self):
        if self.errors:
            e = self.errors.pop(0)
            if e:
                raise VnError(e)

    def daily(self, symbol, start, end, is_index=False):
        self.calls.append(("daily", symbol, start, end))
        self._maybe_raise()
        return day_df(start, end), {"source": "fake", "truncated": False}

    def minute(self, symbol, start, end):
        self.calls.append(("1m", symbol, start, end))
        self._maybe_raise()
        n_days = (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days + 1
        n = min(self.per_day * n_days, 20_000)
        base = pd.Timestamp(start, tz="Asia/Ho_Chi_Minh") + pd.Timedelta(hours=9)
        times = [base + pd.Timedelta(minutes=i) for i in range(n)]
        df = make_df([(t, 10.0, 11.0, 9.0, 10.5, 10) for t in times])
        return df, {"source": "fake", "truncated": self.per_day * n_days > 20_000}


class ScaledSource(FakeSource):
    """Daily bars like FakeSource with prices multiplied by `scale` (a different unit or basis) plus `delta`;
    `first_day` drops earlier rows (a stock that did not trade in the overlap)."""

    def __init__(self, scale=1.0, delta=0.0, first_day=None, **kw):
        super().__init__(**kw)
        self.scale, self.delta, self.first_day = scale, delta, first_day

    def daily(self, symbol, start, end, is_index=False):
        df, meta = super().daily(symbol, start, end, is_index)
        for c in ("open", "high", "low", "close"):
            df[c] = df[c] * self.scale + self.delta
        if self.first_day:
            df = df[df["time"].dt.strftime("%Y-%m-%d") >= self.first_day].reset_index(drop=True)
        return df, meta


class Named(Exception):
    """An exception whose class name imitates a vnstock 6 error class (tests need no vnstock)."""


def vn6_error(class_name, code=None):
    exc = type(class_name, (Named,), {})(class_name)
    exc.code = code
    return exc


class UniverseSource:
    def __init__(self, uni=None, vn100=None, error=None):
        self.uni, self.vn100, self.error = uni, vn100, error

    def universe(self):
        if self.error:
            raise self.error
        return self.uni, self.vn100


OPEN = []


def new_bf(src, tmp, **kw):
    kw.setdefault("sleep", lambda s: None)
    kw.setdefault("today", TODAY)
    kw.setdefault("log", lambda m: None)
    b = bf.Backfill(src, daily_db=Path(tmp) / "d.sqlite", intra_db=Path(tmp) / "i.sqlite", **kw)
    OPEN.append(b)
    return b


def add_symbol(b, symbol, tier, exchange="HOSE"):
    b.db.execute("INSERT OR REPLACE INTO symbols VALUES(?,?,?,?,?,?,?)", (symbol, exchange, symbol, "", 0, tier, "t"))
    b.db.commit()


class BackfillTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.tmp = self._tmp.name

    def tearDown(self):
        while OPEN:
            OPEN.pop().close()           # Windows cannot delete a SQLite file that is still open
        self._tmp.cleanup()

    def count(self, b, table, conn="db"):
        return getattr(b, conn).execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def test_rerun_does_not_duplicate_bars_or_refetch(self):
        src = FakeSource()
        b = new_bf(src, self.tmp)
        add_symbol(b, "AAA", 2)
        b.run(["daily"], [2])
        first = self.count(b, "daily_bars")
        self.assertGreater(first, 1000)
        calls_after_first = len(src.calls)
        b.run(["daily"], [2])                       # cursor is at end date -> nothing to fetch
        self.assertEqual(len(src.calls), calls_after_first)
        self.assertEqual(self.count(b, "daily_bars"), first)

    def test_duplicate_insert_is_ignored(self):
        b = new_bf(FakeSource(), self.tmp)
        df = day_df("2024-01-01", "2024-01-31")
        b._store_daily("AAA", df, {"source": "x"})
        b._store_daily("AAA", df, {"source": "x"})
        self.assertEqual(self.count(b, "daily_bars"), len(df))

    def test_truncated_window_is_split_not_stored(self):
        src = FakeSource(per_day=500)               # 500/day: an 80-day window would need 40,000 > cap
        b = new_bf(src, self.tmp)
        add_symbol(b, "AAA", 1)
        b.do_minute("AAA", 1)
        stored = self.count(b, "bars_1m", "idb")
        jobs = b.db.execute("SELECT win_start, win_end, rows FROM crawl_job WHERE kind='1m' ORDER BY win_start").fetchall()
        self.assertTrue(all(r[2] < bf.TRUNC_ROWS for r in jobs), "a truncated window must never be marked done")
        self.assertEqual(stored, sum(r[2] for r in jobs))
        # windows must be contiguous with no gap or overlap
        for prev, nxt in zip(jobs, jobs[1:]):
            self.assertEqual(dt.date.fromisoformat(prev[1]) + dt.timedelta(days=1), dt.date.fromisoformat(nxt[0]))
        self.assertEqual(jobs[-1][1], TODAY.isoformat())

    def test_empty_windows_widen_and_complete(self):
        src = FakeSource(per_day=0)
        b = new_bf(src, self.tmp)
        add_symbol(b, "THIN", 3, "UPCOM")
        self.assertEqual(b.do_minute("THIN", 3), "done")
        self.assertLessEqual(len(src.calls), 6)     # 480-day then 800-day windows, not hundreds of calls

    def test_resume_continues_after_last_done_window(self):
        src = FakeSource(per_day=100)
        b = new_bf(src, self.tmp)
        add_symbol(b, "AAA", 1)
        self.assertEqual(b.run(["1m"], [1], max_calls=2), 3)
        self.assertEqual(b.calls, 2)
        done = b.db.execute("SELECT MAX(win_end) FROM crawl_job WHERE status='done'").fetchone()[0]
        self.assertLess(done, TODAY.isoformat())
        src2 = FakeSource(per_day=100)
        b2 = new_bf(src2, self.tmp)
        b2.run(["1m"], [1])
        first_call_start = src2.calls[0][2]
        self.assertEqual(first_call_start, (dt.date.fromisoformat(done) + dt.timedelta(days=1)).isoformat())

    def test_quota_limit_waits_then_continues(self):
        waits = []
        src = FakeSource(errors=["VNSTOCK_AUTH_DAILY_LIMIT", None])
        b = new_bf(src, self.tmp, sleep=waits.append, delay=0)
        add_symbol(b, "AAA", 2)
        self.assertEqual(b.do_daily("AAA", 2), "done")
        self.assertIn(b.limit_wait_s, waits)

    def test_quota_limit_forever_stops_the_run(self):
        src = FakeSource(errors=["VNSTOCK_AUTH_DAILY_LIMIT"] * 50)
        b = new_bf(src, self.tmp, limit_max_wait_s=3600)
        add_symbol(b, "AAA", 2)
        self.assertEqual(b.run(["daily"], [2]), 2)
        self.assertEqual(self.count(b, "daily_bars"), 0)

    def test_fatal_error_stops_run(self):
        for code in ("VNSTOCK_RELEASE_EXPIRED", "VNSTOCK_TIER_ROUTE", "VNSTOCK_AUTH_CREDENTIAL_INVALID"):
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
                b = new_bf(FakeSource(errors=[code]), t)
                add_symbol(b, "AAA", 2)
                add_symbol(b, "BBB", 2)
                self.assertEqual(b.run(["daily"], [2]), 2, code)
                self.assertEqual(self.count(b, "crawl_job"), 0, "no job may be recorded as done after a fatal stop")
                OPEN.pop().close()

    def test_transient_error_fails_symbol_and_moves_on(self):
        src = FakeSource(errors=["NETWORK"] * 4)    # 1 try + 3 retries all fail for the first symbol
        b = new_bf(src, self.tmp)
        add_symbol(b, "AAA", 2)
        add_symbol(b, "BBB", 2)
        self.assertEqual(b.run(["daily"], [2]), 0)
        st = dict(b.db.execute("SELECT symbol, status FROM crawl_job").fetchall())
        self.assertEqual(st, {"AAA": "failed", "BBB": "done"})
        b.run(["daily"], [2])                        # a later run retries the failed symbol
        st = dict(b.db.execute("SELECT symbol, status FROM crawl_job WHERE status='done'").fetchall())
        self.assertEqual(set(st), {"AAA", "BBB"})

    def test_pacing_enforces_delay_between_calls(self):
        waits, clock = [], [0.0]
        b = new_bf(FakeSource(), self.tmp, delay=10, sleep=lambda s: (waits.append(s), clock.__setitem__(0, clock[0] + s)),
                   monotonic=lambda: clock[0])
        add_symbol(b, "AAA", 2)
        add_symbol(b, "BBB", 2)
        b.run(["daily"], [2])
        self.assertEqual(waits, [10])                # first call immediate, second waits the full delay

    def test_delisted_symbol_is_fetched_once(self):
        src = FakeSource()
        b = new_bf(src, self.tmp)
        add_symbol(b, "OLD", 4, "DELISTED")
        b.run(["daily"], [4])
        n = len(src.calls)
        b.run(["daily"], [4])
        self.assertEqual(len(src.calls), n)

    def test_index_is_fetched_in_contiguous_windows(self):
        src = FakeSource()
        b = new_bf(src, self.tmp)
        add_symbol(b, "VNINDEX", 0, "INDEX")
        self.assertEqual(b.do_daily("VNINDEX", 0), "done")
        wins = [(c[2], c[3]) for c in src.calls if c[0] == "daily"]
        self.assertGreater(len(wins), 3)
        self.assertEqual(wins[0][0], bf.DAILY_START)
        self.assertEqual(wins[-1][1], TODAY.isoformat())
        for (a, z), (a2, _) in zip(wins, wins[1:]):
            self.assertEqual(dt.date.fromisoformat(z) + dt.timedelta(days=1), dt.date.fromisoformat(a2))
        for a, z in wins:
            self.assertLessEqual((dt.date.fromisoformat(z) - dt.date.fromisoformat(a)).days + 1, bf.INDEX_WINDOW_DAYS)

    def test_equity_daily_is_a_single_call(self):
        src = FakeSource()
        b = new_bf(src, self.tmp)
        add_symbol(b, "AAA", 2)
        b.do_daily("AAA", 2)
        self.assertEqual(len([c for c in src.calls if c[0] == "daily"]), 1)

    def test_last_complete_session_date(self):
        tz = bf.VN_TZ
        self.assertEqual(bf.last_complete_session_date(dt.datetime(2026, 11, 5, 10, 0, tzinfo=tz)), dt.date(2026, 11, 4))
        self.assertEqual(bf.last_complete_session_date(dt.datetime(2026, 11, 5, 16, 0, tzinfo=tz)), dt.date(2026, 11, 5))

    def test_classify(self):
        self.assertEqual(bf.classify(VnError("VNSTOCK_AUTH_HOURLY_LIMIT")), "limit")
        self.assertEqual(bf.classify(VnError("VNSTOCK_RELEASE_EXPIRED")), "fatal")
        self.assertEqual(bf.classify(ConnectionError("x")), "transient")

    def test_classify_generation6_errors(self):
        # codes and class names observed from vnstock 6.0.4 (CredentialError when no source key is stored)
        self.assertEqual(bf.classify(vn6_error("CredentialError", "VNSTOCK_CREDENTIAL_MISSING")), "fatal")
        self.assertEqual(bf.classify(vn6_error("UnsupportedError", "VNSTOCK_ROUTE_UNSUPPORTED")), "fatal")
        self.assertEqual(bf.classify(vn6_error("InputError", "VNSTOCK_INPUT_PARAM")), "fatal")
        self.assertEqual(bf.classify(vn6_error("EntitlementError")), "fatal")
        self.assertEqual(bf.classify(VnError("VNSTOCK_SOURCE_OTP")), "fatal")          # tcbs: daily OTP session
        self.assertEqual(bf.classify(vn6_error("OtpRequiredError")), "fatal")
        self.assertEqual(bf.classify(vn6_error("RateLimitError")), "limit")
        self.assertEqual(bf.classify(vn6_error("NetworkError")), "transient")
        self.assertTrue(bf.unsupported(vn6_error("UnsupportedError")))
        self.assertTrue(bf.unsupported(VnError("VNSTOCK_ROUTE_UNSUPPORTED")))
        self.assertFalse(bf.unsupported(vn6_error("CredentialError", "VNSTOCK_CREDENTIAL_MISSING")))

    def test_missing_source_key_stops_the_run_without_writing(self):
        class NoKeySource(FakeSource):
            def daily(self, symbol, start, end, is_index=False):
                raise vn6_error("CredentialError", "VNSTOCK_CREDENTIAL_MISSING")

        b = new_bf(NoKeySource(), self.tmp)
        add_symbol(b, "AAA", 2)
        add_symbol(b, "BBB", 2)
        self.assertEqual(b.run(["daily"], [2]), 2)
        self.assertEqual(self.count(b, "crawl_job"), 0)
        self.assertEqual(self.count(b, "daily_bars"), 0)


class BasisCheckTests(unittest.TestCase):
    """A top-up re-reads OVERLAP_DAYS of stored bars and writes only when they agree (price basis and unit)."""

    LATER = TODAY + dt.timedelta(days=7)

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.tmp = self._tmp.name
        b = new_bf(FakeSource(), self.tmp)                     # history up to TODAY, closes 10.5 (thousand VND)
        add_symbol(b, "AAA", 2)
        add_symbol(b, "VNINDEX", 0, "INDEX")
        b.run(["daily"], [0, 2])
        self.before = b.db.execute("SELECT COUNT(*) FROM daily_bars WHERE symbol='AAA'").fetchone()[0]

    def tearDown(self):
        while OPEN:
            OPEN.pop().close()
        self._tmp.cleanup()

    def topup(self, src, tiers=(2,)):
        b = new_bf(src, self.tmp, today=self.LATER)
        return b, b.run(["daily"], list(tiers))

    def rows(self, b, symbol="AAA"):
        return b.db.execute("SELECT COUNT(*) FROM daily_bars WHERE symbol=?", (symbol,)).fetchone()[0]

    def test_agreeing_topup_rereads_the_overlap_and_stores_new_days(self):
        src = FakeSource()
        b, rc = self.topup(src, tiers=(0, 2))
        self.assertEqual(rc, 0)
        starts = {c[1]: c[2] for c in src.calls}
        overlap_start = (TODAY - dt.timedelta(days=bf.OVERLAP_DAYS)).isoformat()
        self.assertEqual(starts["AAA"], overlap_start)
        self.assertEqual(starts["VNINDEX"], overlap_start)
        self.assertEqual(self.rows(b), self.before + 5)        # 5 new weekdays, overlap rows not duplicated

    def test_rounding_inside_tolerance_is_accepted(self):
        b, rc = self.topup(ScaledSource(delta=0.004))          # 4 VND on a 10,500 VND close
        self.assertEqual(rc, 0)
        self.assertEqual(self.rows(b), self.before + 5)

    def test_different_unit_is_refused_and_nothing_is_written(self):
        b, rc = self.topup(ScaledSource(scale=1000))           # VND instead of thousand VND
        self.assertEqual(rc, bf.EXIT_MISMATCH)
        self.assertEqual(self.rows(b), self.before)
        job = b.db.execute("SELECT status, error_code, error_msg FROM crawl_job WHERE symbol='AAA' "
                           "AND status='mismatch'").fetchone()
        self.assertEqual(job[:2], ("mismatch", "BASIS_MISMATCH"))
        self.assertIn("1000", job[2])
        self.assertEqual(b.mismatches, ["AAA"])

    def test_readjusted_history_is_refused(self):
        b, rc = self.topup(ScaledSource(scale=0.97))           # a 3% re-adjustment after a dividend
        self.assertEqual(rc, bf.EXIT_MISMATCH)
        self.assertEqual(self.rows(b), self.before)

    def test_refused_symbol_is_checked_again_next_run_and_recovers(self):
        self.topup(ScaledSource(scale=1000))
        b, rc = self.topup(FakeSource())                       # the cursor did not move, so the check runs again
        self.assertEqual(rc, 0)
        self.assertEqual(self.rows(b), self.before + 5)

    def test_unit_change_is_caught_without_an_overlapping_day(self):
        first_new = (TODAY + dt.timedelta(days=1)).isoformat()
        b, rc = self.topup(ScaledSource(scale=1000, first_day=first_new))
        self.assertEqual(rc, bf.EXIT_MISMATCH)
        self.assertEqual(self.rows(b), self.before)
        b2, rc2 = self.topup(ScaledSource(scale=1.05, first_day=first_new))   # a normal move is not refused
        self.assertEqual(rc2, 0)

    def test_empty_topup_keeps_the_cursor(self):
        b, _ = self.topup(ScaledSource(first_day="2099-01-01"))          # the source sends no bars at all
        self.assertEqual(b.db.execute("SELECT status, error_code FROM crawl_job WHERE symbol='AAA' AND status!='done'")
                         .fetchone(), ("empty", "NO_BARS"))
        self.assertEqual(b._cursor("daily", "AAA"), TODAY)
        src = FakeSource()
        b2, rc = self.topup(src)                                          # a later run asks for the same days again
        self.assertEqual(rc, 0)
        self.assertEqual(src.calls[0][2], (TODAY - dt.timedelta(days=bf.OVERLAP_DAYS)).isoformat())
        self.assertEqual(self.rows(b2), self.before + 5)

    def rebase(self, src):
        b = new_bf(src, self.tmp, today=self.LATER)
        return b, b.run(["daily"], [2], rebase=True)

    def test_rebase_replaces_a_readjusted_history_and_archives_the_old_rows(self):
        b, rc = self.rebase(ScaledSource(scale=0.97))
        self.assertEqual(rc, 0)
        self.assertEqual(b.rebased, ["AAA"])
        expected = len(pd.bdate_range(bf.DAILY_START, self.LATER))
        self.assertEqual(self.rows(b), expected)                      # full history through the new end date
        closes = {r[0] for r in b.db.execute("SELECT DISTINCT round(close,4) FROM daily_bars WHERE symbol='AAA'")}
        self.assertEqual(closes, {round(10.5 * 0.97, 4)})               # one consistent series, no old rows left
        arch = b.db.execute("SELECT COUNT(*), MIN(reason) FROM daily_bars_superseded WHERE symbol='AAA'").fetchone()
        self.assertEqual(arch[0], self.before)
        self.assertIn("re-adjustment", arch[1])
        self.assertEqual(b._cursor("daily", "AAA"), self.LATER)
        self.assertEqual(b.db.execute("SELECT status FROM crawl_job WHERE kind='rebase'").fetchone()[0], "done")
        b2, rc2 = self.topup(ScaledSource(scale=0.97))                  # the next top-up agrees with the new series
        self.assertEqual(rc2, 0)
        self.assertEqual(b2.mismatches, [])

    def test_rebase_refuses_a_different_unit(self):
        b, rc = self.rebase(ScaledSource(scale=1000))
        self.assertEqual(rc, bf.EXIT_MISMATCH)
        self.assertEqual(self.rows(b), self.before)
        self.assertEqual(b.db.execute("SELECT COUNT(*) FROM daily_bars_superseded").fetchone()[0], 0)
        self.assertEqual(b.db.execute("SELECT status, error_code FROM crawl_job WHERE kind='rebase'").fetchone(),
                         ("refused", "REBASE_REFUSED"))

    def test_rebase_accepts_a_large_split(self):
        b, rc = self.rebase(ScaledSource(scale=0.48))          # a 1:1 bonus issue roughly halves the adjusted history
        self.assertEqual((rc, b.rebased), (0, ["AAA"]))

    def test_rebase_refuses_a_shorter_history(self):
        b, rc = self.rebase(ScaledSource(scale=0.97, first_day="2024-01-01"))
        self.assertEqual(rc, bf.EXIT_MISMATCH)
        self.assertEqual(self.rows(b), self.before)

    def test_rebase_leaves_agreeing_symbols_alone(self):
        b, rc = self.rebase(FakeSource())
        self.assertEqual((rc, b.rebased), (0, []))
        self.assertEqual(self.rows(b), self.before + 5)
        self.assertEqual(b.db.execute("SELECT COUNT(*) FROM daily_bars_superseded").fetchone()[0], 0)

    OLD = dt.date(2015, 1, 1)

    def extend(self, src, tiers=(2,)):
        b = new_bf(src, self.tmp)
        return b, b.run(["daily"], list(tiers), since=self.OLD)

    def test_extend_adds_older_bars_and_changes_no_stored_one(self):
        src = FakeSource()
        kept = OPEN[-1].db.execute("SELECT * FROM daily_bars WHERE symbol='AAA' ORDER BY d").fetchall()
        b, rc = self.extend(src)
        self.assertEqual((rc, len(src.calls)), (0, 1))
        self.assertEqual(self.rows(b), len(pd.bdate_range(self.OLD, TODAY)))
        self.assertEqual(b.db.execute("SELECT * FROM daily_bars WHERE symbol='AAA' AND d>=? ORDER BY d", (kept[0][1],)).fetchall(), kept)
        self.assertEqual(b._cursor("daily", "AAA"), TODAY)                  # the daily top-up goes on from where it was
        again = FakeSource()
        self.assertEqual((self.extend(again)[1], again.calls), (0, []))      # a second run has nothing left to do

    def test_extend_refuses_another_basis_or_a_source_that_starts_later(self):
        for src in (ScaledSource(scale=0.97), ScaledSource(first_day="2021-01-01")):
            b, rc = self.extend(src)
            self.assertEqual((rc, self.rows(b)), (bf.EXIT_MISMATCH, self.before))

    def test_extend_reads_an_index_in_windows_without_a_gap(self):
        src = FakeSource()
        b, rc = self.extend(src, (0,))
        self.assertEqual(rc, 0)
        self.assertGreater(len(src.calls), 1)
        self.assertEqual(self.rows(b, "VNINDEX"), len(pd.bdate_range(self.OLD, TODAY)))
        for c in src.calls:
            self.assertLessEqual((dt.date.fromisoformat(c[3]) - dt.date.fromisoformat(c[2])).days, bf.INDEX_WINDOW_DAYS)

    def test_rebase_after_an_extension_keeps_the_older_years(self):
        self.extend(FakeSource())
        b, rc = self.rebase(ScaledSource(scale=0.97))
        self.assertEqual((rc, b.rebased), (0, ["AAA"]))
        self.assertEqual(self.rows(b), len(pd.bdate_range(self.OLD, self.LATER)))

    def test_fresh_symbol_has_nothing_to_check(self):
        b = new_bf(ScaledSource(scale=1000), self.tmp, today=self.LATER)
        add_symbol(b, "NEW", 2)
        self.assertEqual(b.do_daily("NEW", 2), "done")


class RefsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.tmp = self._tmp.name

    def tearDown(self):
        while OPEN:
            OPEN.pop().close()
        self._tmp.cleanup()

    def stored(self, b):
        return {r[0]: r[1:] for r in b.db.execute("SELECT symbol, exchange, organ_name, icb_code_lv2, in_vn100 FROM symbols")}

    def test_source_without_symbol_list_keeps_the_stored_one(self):
        b = new_bf(UniverseSource(error=vn6_error("UnsupportedError", "VNSTOCK_ROUTE_UNSUPPORTED")), self.tmp)
        b.db.execute("INSERT INTO symbols VALUES('FPT','HOSE','FPT Corp','8300',1,1,'t')")
        self.assertEqual(b.refs(), 1)
        self.assertEqual(self.stored(b)["FPT"], ("HOSE", "FPT Corp", "8300", 1))

    def test_other_errors_are_not_swallowed(self):
        b = new_bf(UniverseSource(error=vn6_error("CredentialError", "VNSTOCK_CREDENTIAL_MISSING")), self.tmp)
        with self.assertRaises(Named):
            b.refs()

    def test_new_list_without_icb_keeps_stored_sector_and_vn100_flags(self):
        uni = pd.DataFrame({"symbol": ["FPT", "AAA"], "exchange": ["HOSE", "HNX"], "organ_name": ["", "A Co"]})
        b = new_bf(UniverseSource(uni=uni, vn100=None), self.tmp)
        b.db.execute("INSERT INTO symbols VALUES('FPT','HOSE','FPT Corp','8300',1,1,'t')")
        b.refs()
        got = self.stored(b)
        self.assertEqual(got["FPT"], ("HOSE", "FPT Corp", "8300", 1))   # name, sector and VN100 flag kept
        self.assertEqual(got["AAA"], ("HNX", "A Co", "", 0))
        self.assertIn("VNINDEX", got)


class MainTests(unittest.TestCase):
    def test_run_without_a_source_exits_2_before_importing_vnstock(self):
        import contextlib
        import io
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(bf.main(["run", "--phase", "daily", "--symbols", "FPT"]), 2)
        self.assertIn("--source", err.getvalue())

    def test_unknown_source_is_rejected(self):
        import contextlib
        import io
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            bf.main(["run", "--source", "vci"])


if __name__ == "__main__":
    unittest.main()
