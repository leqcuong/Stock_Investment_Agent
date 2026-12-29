"""Tests for scripts/fundamentals/fetch.py (spec v3 S11b) with a fake source: no network, no vnstock, no key.

Run with the vnstock environment:  & "$HOME\\.venv\\Scripts\\python.exe" -m unittest tests.test_fundamentals_fetch -v
"""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "fundamentals"))
import fetch as ff  # noqa: E402


class VnError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


CASH = ("cash_dividend", "2026-05-11 00:00:00+07:00", "2026-05-12 00:00:00+07:00", "2026-06-03 00:00:00+07:00", pd.NA,
        float("nan"), 500.0, float("nan"), "Chia cổ tức bằng tiền")
RIGHTS = ("rights_issue", "2025-12-08 00:00:00+07:00", "2025-12-09 00:00:00+07:00", pd.NaT, pd.NA, float("nan"), float("nan"),
          float("nan"), "Quyền mua, tỷ lệ quyền/cổ phiếu: 5/1")


class Fake:
    source = "fhsc"

    def __init__(self, values=None, errors=None):
        self.values, self.event_rows = values or {}, [CASH, RIGHTS]
        self.errors, self.calls = dict(errors or {}), []

    def events(self, symbol):
        if (symbol, "EVENTS") in self.errors:
            raise self.errors[(symbol, "EVENTS")]
        return self.event_rows, 1

    def read(self, symbol, statement):
        self.calls.append((symbol, statement))
        err = self.errors.get((symbol, statement))
        if err:
            if isinstance(err, list):
                e = err.pop(0)
                if not err:
                    del self.errors[(symbol, statement)]
                raise e
            raise err
        v = self.values.get((symbol, statement), 100.0)
        rows = [("2026-Q3", "IS_NET_REVENUE", "Doanh thu thuần", 1, 3, "VNĐ", v),
                ("2026-Q2", "IS_NET_REVENUE", "Doanh thu thuần", 1, 3, "VNĐ", 90.0),
                ("2026-Q2", "IS_BASIC_EARNINGS_PER_SHARE", "EPS", 1, 19, "VNĐ", float("nan"))]
        return rows, {"company_type": "regular", "envelope_sha256": "ab" * 32, "retrieved_at": "2026-12-25T09:18:42.981Z"}


class Fetch(unittest.TestCase):
    def setUp(self):
        self.db = Path(tempfile.mkdtemp()) / "fundamentals.sqlite"
        self.logs = []

    def fetcher(self, src):
        return ff.Fetcher(src, db=self.db, delay=0, sleep=lambda s: None, log=self.logs.append, retry_waits=(0,),
                          limit_wait_s=1, limit_max_wait_s=2)

    def q(self, sql, *a):
        c = sqlite3.connect(self.db)
        try:
            return c.execute(sql, a).fetchall()
        finally:
            c.close()

    def test_four_statements_per_symbol_and_only_changes_are_kept(self):
        f = self.fetcher(Fake())
        self.assertEqual(f.run(["FPT", "VCB"]), ff.EXIT_OK)
        self.assertEqual(len(f.src.calls), 8)
        self.assertEqual(self.q("SELECT COUNT(*), MIN(status), MAX(latest_period), MAX(n_periods) FROM fin_fetch")[0], (8, "done", "2026-Q3", 2))
        self.assertEqual(self.q("SELECT COUNT(*) FROM fin_line")[0][0], 24)
        self.assertEqual(self.q("SELECT value FROM fin_line WHERE line_id='IS_BASIC_EARNINGS_PER_SHARE' LIMIT 1")[0][0], None)  # NaN: missing
        f.src = Fake(values={("FPT", "IS"): 105.0})                                 # one restated quarter
        self.assertEqual(f.run(["FPT"]), ff.EXIT_OK)
        f.close()
        self.assertEqual(self.q("SELECT COUNT(*) FROM fin_line")[0][0], 25)
        self.assertEqual(self.q("SELECT value FROM fin_line WHERE symbol='FPT' AND statement='IS' AND period='2026-Q3' ORDER BY fetch_id"),
                         [(100.0,), (105.0,)])                                     # both values, each with when it was seen
        self.assertEqual(self.q("SELECT status, planned FROM fin_run ORDER BY run_id"), [("completed", 2), ("completed", 1)])

    def test_events_are_stored_as_a_list_and_again_only_when_it_changes(self):            # spec v6 F17.5
        f = self.fetcher(Fake())
        f.run(["FPT"])
        f.run(["FPT"])
        f.src.event_rows = [CASH]                                                          # the source corrected its list
        f.run(["FPT"])
        self.assertEqual(self.q("SELECT fetch_id, status, n_events, n_undated, set_fetch_id FROM event_fetch"),
                         [(1, "done", 2, 1, None), (2, "done", 2, 1, 1), (3, "done", 1, 1, None)])
        self.assertEqual(self.q("SELECT fetch_id, event_type, ex_date, payment_date, ratio, cash_per_share, title FROM corp_event "
                                "ORDER BY fetch_id, seq"),
                         [(1, "cash_dividend", "2026-05-11", "2026-06-03", None, 500.0, "Chia cổ tức bằng tiền"),
                          (1, "rights_issue", "2025-12-08", None, None, None, "Quyền mua, tỷ lệ quyền/cổ phiếu: 5/1"),
                          (3, "cash_dividend", "2026-05-11", "2026-06-03", None, 500.0, "Chia cổ tức bằng tiền")])
        for sql in ("UPDATE corp_event SET ratio=1", "DELETE FROM corp_event", "UPDATE event_fetch SET status='failed'",
                    "DELETE FROM event_fetch"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                f.db.execute(sql)
        f.close()

    def test_failed_events_make_the_run_partial_and_a_refused_key_stops_it(self):
        f = self.fetcher(Fake(errors={("FPT", "EVENTS"): VnError("NETWORK"), ("VCB", "EVENTS"): VnError("AUTH_KEY_EXPIRED")}))
        self.assertEqual(f.run(["FPT"]), ff.EXIT_FAILED)
        self.assertEqual(f.run(["VCB", "HPG"]), ff.EXIT_STOPPED)
        f.close()
        self.assertEqual(self.q("SELECT symbol, status, error_code FROM event_fetch"),
                         [("FPT", "failed", "NETWORK"), ("VCB", "blocked", "AUTH_KEY_EXPIRED")])
        self.assertNotIn(("HPG", "IS"), f.src.calls)

    def test_an_expired_key_stops_the_run(self):
        f = self.fetcher(Fake(errors={("VCB", "BS"): VnError("AUTH_KEY_EXPIRED")}))
        self.assertEqual(f.run(["FPT", "VCB", "HPG"]), ff.EXIT_STOPPED)
        f.close()
        self.assertNotIn(("HPG", "IS"), f.src.calls)
        self.assertEqual(self.q("SELECT symbol, statement, status, error_code FROM fin_fetch WHERE status<>'done'"),
                         [("VCB", "BS", "blocked", "AUTH_KEY_EXPIRED")])
        self.assertEqual(self.q("SELECT status, error_code FROM fin_run"), [("blocked", "AUTH_KEY_EXPIRED")])

    def test_a_quota_limit_waits_and_a_transient_failure_is_kept_as_failed(self):
        f = self.fetcher(Fake(errors={("FPT", "IS"): [VnError("RATE_LIMITED")], ("FPT", "CF"): VnError("NETWORK")}))
        self.assertEqual(f.run(["FPT"]), ff.EXIT_FAILED)
        f.close()
        self.assertEqual(self.q("SELECT statement, status FROM fin_fetch ORDER BY fetch_id"),
                         [("IS", "done"), ("BS", "done"), ("CF", "failed"), ("RATIO_Y", "done")])
        self.assertEqual(self.q("SELECT status FROM fin_run"), [("partial",)])

    def test_append_only_and_one_run_at_a_time(self):
        f = self.fetcher(Fake())
        f.run(["FPT"])
        for sql in ("UPDATE fin_line SET value=1", "DELETE FROM fin_line", "UPDATE fin_fetch SET status='failed'",
                    "DELETE FROM fin_fetch", "UPDATE fin_run SET status='running'"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                f.db.execute(sql)
        f.db.execute("INSERT INTO fin_run(source,started_at,status,planned) VALUES('fhsc','2999-01-01T00:00:00Z','running',1)")
        self.assertEqual(f.run(["FPT"]), ff.EXIT_BUSY)
        f.close()

    def test_ratio_rows_are_long_by_year(self):
        src = ff.VnstockStatements.__new__(ff.VnstockStatements)
        df = pd.DataFrame({"year": [2024, 2025], "quarter": pd.array([None, None], dtype="Int64"), "pe": [20.1, None],
                           "dividend_yield": [2.08, 1.31]})
        df.attrs = {"envelope_sha256": ["a", "b"], "retrieved_at": {"from": "x", "to": "2026-12-25T09:18:18.448Z"}}

        class Eq:
            def ratio(self, period):
                assert period == "annual"
                return df
        src.source, src._F = "fhsc", lambda s: type("F", (), {"equity": lambda self, sym: Eq()})()
        rows, meta = src.read("FPT", "RATIO_Y")
        self.assertIn(("2025", "dividend_yield", "dividend_yield", None, None, None, 1.31), rows)
        self.assertEqual(len(rows), 4)
        self.assertEqual(meta["retrieved_at"], "2026-12-25T09:18:18.448Z")
        self.assertEqual(len(meta["envelope_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
