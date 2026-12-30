"""Tests for spec v3 S11b (which names' statements are read, when, and how a run is shown) and S11c (metrics from them).

Synthetic data only: fundamentals.sqlite is built here from scripts/fundamentals/schema.sql, the fetch script is faked.
No network, no vnstock, no key.
Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_fundamentals -v
"""
import contextlib
import datetime as dt
import io
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_snapshot import NOW, clean_env, make_crawl  # noqa: E402

from ai_stock_scanner import cli, scheduling  # noqa: E402
from ai_stock_scanner.alerts import run as rn  # noqa: E402
from ai_stock_scanner.backup import service as bk  # noqa: E402
from ai_stock_scanner.config import Settings  # noqa: E402
from ai_stock_scanner.holdings import commands as hc  # noqa: E402
from ai_stock_scanner.ingest import fundamentals as fu  # noqa: E402
from ai_stock_scanner.ingest.progress import running_tasks  # noqa: E402
from ai_stock_scanner.storage.db import init_database  # noqa: E402
from ai_stock_scanner.storage.schema import APP_STATE_MIGRATIONS  # noqa: E402
from ai_stock_scanner.ui import app as ui  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = (ROOT / "scripts" / "fundamentals" / "schema.sql").read_text(encoding="utf-8")
HOST = {"host": "127.0.0.1:8765"}
UTC_NOW = NOW.astimezone(dt.timezone.utc)


def ts(days_ago: float) -> str:
    return (UTC_NOW - dt.timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def make_fund(path: Path, fetches=(), lines=(), running=None) -> None:
    """fetches: (symbol, statement, status, days_ago[, company_type]); lines: (symbol, statement, period, line_id, value
    [, days_ago]) stored against the latest fetch of that statement; running: (planned, started days_ago)."""
    c = sqlite3.connect(path)
    c.executescript(SCHEMA)
    c.execute("INSERT INTO fin_run(source,started_at,finished_at,status,planned) VALUES('fhsc',?,?,'completed',1)", (ts(30), ts(30)))
    ids = {}
    for f in fetches:
        sym, st, status, ago = f[:4]
        ids[(sym, st)] = c.execute(
            "INSERT INTO fin_fetch(run_id,symbol,statement,source,status,company_type,latest_period,fetched_at,retrieved_at) "
            "VALUES(1,?,?,'fhsc',?,?,?,?,?)", (sym, st, status, f[4] if len(f) > 4 else "regular", "2026-Q3", ts(ago), ts(ago))).lastrowid
    for ln in lines:
        sym, st, period, line_id, value = ln[:5]
        c.execute("INSERT INTO fin_line(symbol,statement,period,line_id,name,unit,value,fetch_id,first_seen_at) VALUES(?,?,?,?,?,?,?,?,?)",
                  (sym, st, period, line_id, line_id, "VNĐ", value, ids[(sym, st)], ts(ln[5] if len(ln) > 5 else 1)))
    if running:
        rid = c.execute("INSERT INTO fin_run(source,started_at,status,planned) VALUES('fhsc',?,'running',?)",
                        (ts(running[1]), running[0])).lastrowid
        for sym in running[2] if len(running) > 2 else ():
            for st in fu.STATEMENTS:
                c.execute("INSERT INTO fin_fetch(run_id,symbol,statement,source,status,fetched_at) VALUES(?,?,?,'fhsc','done',?)",
                          (rid, sym, st, ts(0)))
    c.commit()
    c.close()


class Scope(unittest.TestCase):
    def setUp(self):
        clean_env(self)
        self.s = Settings(data_dir=Path(tempfile.mkdtemp()), fundamentals={"source": "fhsc", "max_symbols": 50})
        make_crawl(self.s.crawl_db)
        app = init_database(self.s.app_state_db, APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="real")
        hc.add_trade(app, ticker="S05", side="buy", trade_date="2026-12-01", quantity=100, price_vnd=20_000, allow_unknown_ticker=True)
        hc.add_trade(app, ticker="E1VFVN30", side="buy", trade_date="2026-12-01", quantity=100, price_vnd=20_000, allow_unknown_ticker=True)
        hc.watchlist_add(app, ticker="S01")
        hc.watchlist_add(app, ticker="S33")
        app.close()
        rn.run_scan(self.s, now=NOW)

    def test_names_of_interest_in_order(self):
        got = fu.interest(self.s, NOW)
        self.assertEqual(got[0], "S05")                                       # held first
        self.assertNotIn("E1VFVN30", got)                                      # a fund code has no statements
        self.assertEqual(len(got), len(set(got)))
        self.assertLess(got.index("S01"), got.index("S30"))                    # watched before near-only names
        self.assertLessEqual({"S32", "S33", "S34", "S30", "S31"}, set(got))   # candidates and near names

    def test_the_other_ranked_names_follow_the_longest_unread_first(self):       # spec v6 F21: their numbers decide exclusions
        make_fund(self.s.fundamentals_db, fetches=[("S10", st, "done", 9) for st in fu.STATEMENTS] + [("S11", st, "done", 20) for st in fu.STATEMENTS])
        got = fu.interest(self.s, NOW)
        self.assertLess(got.index("S34"), got.index("S12"))
        self.assertEqual(got[-2:], ["S11", "S10"])

    def test_recent_names_are_skipped_unless_forced_and_the_cap_holds(self):
        make_fund(self.s.fundamentals_db, fetches=[("S05", st, "done", 2) for st in fu.STATEMENTS]
                  + [("S01", "IS", "done", 2)] + [("S32", st, "done", 9) for st in fu.STATEMENTS])
        todo, skipped = fu.plan(self.s, NOW)
        self.assertEqual(skipped, 1)
        self.assertNotIn("S05", todo)
        self.assertIn("S01", todo)                                             # only one statement read: still due
        self.assertIn("S32", todo)                                             # read 9 days ago, refetch after 7
        self.assertEqual(fu.plan(self.s, NOW, force=True)[0][0], "S05")
        capped = self.s.model_copy(update={"fundamentals": self.s.fundamentals.model_copy(update={"max_symbols": 2})})
        self.assertEqual(len(fu.plan(capped, NOW)[0]), 2)
        self.assertEqual(fu.plan(self.s, NOW, symbols=["FPT", "VCB"]), (["FPT", "VCB"], 0))

    def test_liquid_reads_every_name_that_was_ever_liquid_without_the_cap(self):          # spec v6 F17.4
        c = sqlite3.connect(self.s.crawl_db)
        c.execute("UPDATE symbols SET tier=2 WHERE symbol IN ('S01','S02','LOW','E1VFVN30')")
        c.execute("UPDATE symbols SET tier=4 WHERE symbol='STL'")                          # delisted, but it was liquid
        c.execute("UPDATE daily_bars SET volume=10 WHERE symbol='S02' AND d>='2026-06-01'")   # was liquid, no longer
        c.commit()
        c.close()
        capped = self.s.model_copy(update={"fundamentals": self.s.fundamentals.model_copy(update={"max_symbols": 1})})
        todo, _ = fu.plan(capped, NOW, liquid=True)
        self.assertEqual((sorted(todo), todo[-1]), (["S01", "S02", "STL"], "S02"))
        make_fund(self.s.fundamentals_db, fetches=[("S01", st, "done", 2) for st in fu.STATEMENTS])
        self.assertEqual(fu.plan(capped, NOW, liquid=True), (["STL", "S02"], 1))           # a second night continues

    def test_run_results(self):
        calls = []

        def fake(code):
            def f(settings, symbols):
                calls.append(symbols)
                if code == 2:
                    c = sqlite3.connect(settings.fundamentals_db)
                    c.executescript(SCHEMA)
                    c.execute("INSERT INTO fin_run(source,started_at,finished_at,status,planned,error_code) "
                              "VALUES('fhsc','2026-12-11T09:00:00Z','2026-12-11T09:01:00Z','blocked',1,'AUTH_KEY_EXPIRED')")
                    c.commit()
                    c.close()
                return code
            return f
        r = fu.run_fundamentals(self.s, now=NOW, symbols=["FPT"], fetch=fake(0))
        self.assertEqual((r.status, r.symbols, calls), ("completed", ["FPT"], [["FPT"]]))
        r = fu.run_fundamentals(self.s, now=NOW, symbols=["FPT"], fetch=fake(2))
        self.assertEqual(r.status, "blocked")
        self.assertIn("(AUTH_KEY_EXPIRED)", r.message)
        self.assertIn("vnstock keys check fhsc", r.message)
        self.assertEqual(fu.run_fundamentals(self.s, now=NOW, symbols=["FPT"], fetch=fake(4)).status, "partial")
        off = Settings(data_dir=self.s.data_dir)
        self.assertEqual(fu.run_fundamentals(off, now=NOW, fetch=fake(0)).status, "blocked")
        self.assertEqual(len(calls), 3)                                        # no source: nothing is called

    def test_a_running_fetch_shows_on_system_and_does_not_block_the_daily_run(self):
        make_fund(self.s.fundamentals_db, running=(4, 1 / 24, ["S05"]))
        (t,) = running_tasks(self.s, NOW)
        self.assertEqual((t["kind"], t["planned"], t["done"], t["failed"], t["eta_s"]), ("fundamentals", 4, 1, 0, 3 * 3600))
        page = ui.App(self.s, now_fn=lambda: NOW, port=8765, token="t").handle("GET", "/system", HOST).text
        self.assertIn("Tải báo cáo tài chính: xong 1/4 mã. Còn khoảng 3 giờ", page)
        self.assertNotEqual(rn.run_scan(self.s, now=NOW + dt.timedelta(hours=1)).status, "busy")

    def test_cli_plan(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(["fundamentals", "--plan", "--symbols", "fpt,vcb"])
        self.assertIn("would read 2 name(s), about 2 min: FPT, VCB", out.getvalue())


class Operations(unittest.TestCase):
    def test_weekly_task(self):
        xml = scheduling.fundamentals_task_xml(Path("C:/x/ai-scanner.exe"), Path("C:/x"), first_day=dt.date(2026, 12, 25))
        self.assertIn("<StartBoundary>2026-12-26T09:00:00</StartBoundary>", xml)          # the next Saturday
        self.assertIn("<DaysOfWeek><Saturday /></DaysOfWeek>", xml)
        self.assertIn("<Arguments>fundamentals</Arguments>", xml)
        xml = scheduling.backtest_task_xml(Path("C:/x/ai-scanner.exe"), Path("C:/x"), first_day=dt.date(2026, 12, 25))   # spec v6 F21.1
        self.assertIn("<StartBoundary>2026-12-26T11:00:00</StartBoundary>", xml)
        self.assertIn("<Arguments>backtest run</Arguments>", xml)
        self.assertIn("<LogonType>InteractiveToken</LogonType>", xml)
        self.assertIn("<Arguments>run --auto --quiet</Arguments>", scheduling.task_xml(Path("a.exe"), Path("."), first_day=dt.date(2026, 12, 25)))

    def test_backup_keeps_the_statements_and_the_drill_passes(self):
        root = Path(tempfile.mkdtemp())
        s = Settings(data_dir=root / "data", backup={"dir": root / "bk"})
        init_database(s.app_state_db, APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="real").close()
        make_fund(s.fundamentals_db, fetches=[("FPT", "IS", "done", 1)], lines=[("FPT", "IS", "2026-Q3", "IS_NET_REVENUE", 1e12)])
        r = bk.backup_now(s, UTC_NOW)
        self.assertEqual(r.status, "ok")
        self.assertIn("fundamentals.sqlite", [f["name"] for f in r.files])
        self.assertTrue(bk.restore_drill(s, UTC_NOW)["passed"])


# ---------------------------------------------------------------------------------------------------------- S11c
from ai_stock_scanner.analysis import commentary as cm  # noqa: E402
from ai_stock_scanner.analysis import fundamentals as fa  # noqa: E402
from ai_stock_scanner.storage.db import connect  # noqa: E402
from test_board import BoardCase  # noqa: E402

QS = ["2024-Q3", "2024-Q4", "2025-Q1", "2025-Q2", "2025-Q3", "2025-Q4", "2026-Q1", "2026-Q2", "2026-Q3"]
B = 1e9


def company(sym, *, last_profit=150 * B, last_shares=1e8, cf=True, ctype="regular"):
    """Revenue 1,000 bn a quarter (1,200 in 2026-Q3), parent profit 100 bn (last_profit in 2026-Q3), 100 m shares,
    equity 5,000 bn, assets 10,000 bn (11,000 in 2026-Q3), operating cash flow 120 bn, dividend yield 2.08% (2025)."""
    lines = []
    for q in QS:
        last = q == QS[-1]
        profit = last_profit if last else 100 * B
        shares = last_shares if last else 1e8
        lines += [(sym, "IS", q, "IS_NET_REVENUE", 1200 * B if last else 1000 * B), (sym, "IS", q, "IS_GROSS_PROFIT", 300 * B),
                  (sym, "IS", q, "IS_OPERATING_PROFIT", 180 * B), (sym, "IS", q, "IS_NET_PROFIT_AFTER_TAX", profit + 10 * B),
                  (sym, "IS", q, "IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY", profit),
                  (sym, "IS", q, "IS_BASIC_EARNINGS_PER_SHARE", round(profit / shares)),
                  (sym, "BS", q, "BS_EQUITY", 5000 * B), (sym, "BS", q, "BS_TOTAL_ASSETS", 11000 * B if last else 10000 * B),
                  (sym, "BS", q, "BS_SHORT_TERM_ASSETS", 4000 * B), (sym, "BS", q, "BS_SHORT_TERM_LIABILITIES", 2000 * B),
                  (sym, "BS", q, "BS_TOTAL_LIABILITIES", 6000 * B)]
        if cf:
            lines.append((sym, "CF", q, "CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES", 120 * B))
    lines += [(sym, "RATIO_Y", "2025", "dividend_yield", 2.08), (sym, "RATIO_Y", "2025", "eps", 4100.0)]
    fetches = [(sym, st, "done", 3, ctype) for st in ("IS", "BS", "RATIO_Y") + (("CF",) if cf else ())]
    return fetches, lines


def statements(*companies, extra=None):
    path = Path(tempfile.mkdtemp()) / "fundamentals.sqlite"
    fetches, lines = [], []
    for f, ln in companies:
        fetches += f
        lines += ln
    make_fund(path, fetches=fetches, lines=lines)
    if extra:
        c = sqlite3.connect(path)
        c.executescript(extra)
        c.close()
    return path


def load(path, sym):
    c = connect(path, readonly=True)
    try:
        return fa.load(c, sym)
    finally:
        c.close()


def by_id(mets):
    return {m["id"]: m for m in mets}


class Metrics(unittest.TestCase):
    def test_hand_computed_values(self):                                                  # A-F5-c
        fs = load(statements(company("AAA")), "AAA")
        m = by_id(fa.metrics(fs, close_kvnd=90.0))
        self.assertAlmostEqual(m["M01"]["value"], 0.20)
        self.assertAlmostEqual(m["M02"]["value"], 0.50)
        self.assertAlmostEqual(m["M03"]["value"], 0.25)
        self.assertEqual(m["M04"]["flags"], ["NOT_EBIT"])
        self.assertAlmostEqual(m["M05"]["value"], 0.125)
        self.assertAlmostEqual(m["M06"]["value"], 450 / 5000)
        self.assertEqual(m["M06"]["flags"], ["BASIS_UNKNOWN"])
        self.assertAlmostEqual(m["M07"]["value"], 490 / 10200)
        self.assertAlmostEqual(m["M08"]["value"], 2.0)
        self.assertEqual(m["M09"]["value"], 2000 * B)
        self.assertAlmostEqual(m["M10"]["value"], 1.2)
        self.assertAlmostEqual(m["M11"]["value"], 0.10)
        self.assertAlmostEqual(m["M12"]["value"], 480 / 450)
        self.assertAlmostEqual(m["M13"]["value"], (490 - 480) / 10200)
        self.assertEqual(m["M14"]["value"], 4500)                                         # VND: 1,000 x 3 + 1,500
        self.assertAlmostEqual(m["M15"]["value"], 20.0)                                   # 90 thousand VND x 1,000 / 4,500
        self.assertEqual(m["M16"]["value"], 1e8)
        self.assertAlmostEqual(m["M17"]["value"], 90_000 / (5000 * B / 1e8))
        self.assertAlmostEqual(m["M21"]["value"], 0.0208)
        self.assertEqual(m["M21"]["period"], "2025")
        for k in ("M18", "M19", "M20"):
            self.assertEqual((m[k]["value"], m[k]["reason"]), (None, "MISSING_LINE"))
        self.assertEqual(fa.fmt(m["M15"]), "20,00×")
        self.assertEqual(fa.fmt(m["M14"]), "4.500 đ")
        self.assertEqual(fa.quarters(fs)[-1], {"period": "2026-Q3", "revenue": 1200 * B, "profit": 150 * B})
        self.assertEqual(len(fa.quarters(fs)), 8)

    def test_losses_give_no_pe(self):                                                     # A-F5-a
        fs = load(statements(company("AAA", last_profit=-5000 * B)), "AAA")
        m = by_id(fa.metrics(fs, close_kvnd=90.0))
        self.assertLess(m["M14"]["value"], 0)
        self.assertEqual((m["M15"]["value"], m["M15"]["reason"]), (None, "NOT_MEANINGFUL"))
        self.assertEqual(fa.fmt(m["M15"]), "— (không có ý nghĩa (LN âm hoặc gần 0))")
        notes = fa.comments(fs, list(m.values()), dt.date(2026, 11, 1))
        self.assertIn("LN cổ đông mẹ Q3/2026: chuyển lỗ (-5.000 tỷ, cùng kỳ lãi 100 tỷ).", [n["text"] for n in notes])

    def test_a_bank_has_no_margins(self):                                                 # A-F5-b
        fs = load(statements(company("VCX", ctype="bank")), "VCX")
        m = by_id(fa.metrics(fs, close_kvnd=90.0))
        for k in ("M03", "M04", "M05", "M08", "M09"):                                      # not meaningful for a bank (R07 table 5.3)
            self.assertEqual((m[k]["value"], m[k]["reason"]), (None, "NOT_COMPUTABLE_SECTOR"), k)
        self.assertIsNotNone(m["M06"]["value"])
        self.assertIsNotNone(m["M15"]["value"])

    def test_a_missing_line_is_never_zero(self):                                          # A-F5-e
        fs = load(statements(company("AAA", cf=False)), "AAA")
        m = by_id(fa.metrics(fs, close_kvnd=None))
        self.assertEqual((m["M12"]["value"], m["M12"]["reason"]), (None, "MISSING_LINE"))
        self.assertEqual((m["M15"]["value"], m["M15"]["reason"]), (None, "NO_PRICE"))
        for x in m.values():
            if x["value"] is None:
                self.assertTrue(fa.fmt(x).startswith("— ("), x["id"])
                self.assertIsNotNone(x["reason"], x["id"])
        self.assertTrue(load(statements(company("AAA")), "ZZZ") is None)

    def test_share_count_change_and_corporate_action_after_the_period(self):
        fs = load(statements(company("AAA", last_shares=1.25e8)), "AAA")
        m = by_id(fa.metrics(fs, close_kvnd=90.0, rebased_on="2026-10-15"))
        self.assertEqual(m["M14"]["flags"], ["SHARE_COUNT_CHANGED", "DERIVED"])
        self.assertAlmostEqual(m["M14"]["value"], 450 * B / 1.25e8)                      # parent profit TTM / latest shares
        self.assertIn("CA_AFTER_PERIOD", m["M15"]["flags"])
        self.assertNotIn("CA_AFTER_PERIOD", by_id(fa.metrics(fs, close_kvnd=90.0, rebased_on="2026-09-01"))["M15"]["flags"])

    def test_without_quarterly_eps_the_annual_one_is_used(self):
        f, ln = company("VCX", ctype="bank")
        fs = load(statements((f, [x for x in ln if x[3] != "IS_BASIC_EARNINGS_PER_SHARE"])), "VCX")
        m = by_id(fa.metrics(fs, close_kvnd=82.0))
        self.assertEqual((m["M14"]["value"], m["M14"]["flags"]), (4100.0, ["SOURCE_ANNUAL"]))
        self.assertAlmostEqual(m["M15"]["value"], 82_000 / 4100)
        self.assertEqual(m["M17"]["reason"], "MISSING_LINE")

    def test_a_blank_quarterly_eps_line_uses_the_annual_one(self):
        # FHSC sends IS_BASIC_EARNINGS_PER_SHARE for companies but leaves every quarter blank
        f, ln = company("AAA")
        eps = "IS_BASIC_EARNINGS_PER_SHARE"
        fs = load(statements((f, [x[:4] + (None,) if x[3] == eps else x for x in ln])), "AAA")
        m = by_id(fa.metrics(fs, close_kvnd=82.0))
        self.assertEqual((m["M14"]["value"], m["M14"]["flags"]), (4100.0, ["SOURCE_ANNUAL"]))
        self.assertAlmostEqual(m["M15"]["value"], 82_000 / 4100)
        # one blank quarter in the last four is a gap, not a source that never fills the line
        fs = load(statements((f, [x[:4] + (None,) if x[3] == eps and x[2] == "2026-Q1" else x for x in ln])), "AAA")
        m = by_id(fa.metrics(fs, close_kvnd=82.0))
        self.assertEqual((m["M14"]["value"], m["M14"]["reason"]), (None, "INSUFFICIENT_QUARTERS"))

    def test_an_expired_key_keeps_the_old_numbers_with_their_date(self):                  # A-F5-d
        extra = ("INSERT INTO fin_fetch(run_id,symbol,statement,source,status,error_code,fetched_at) "
                 "VALUES(1,'AAA','IS','fhsc','blocked','AUTH_KEY_EXPIRED','2026-12-11T09:00:00Z');")
        fs = load(statements(company("AAA"), extra=extra), "AAA")
        self.assertEqual(fs.failed, {"IS": "AUTH_KEY_EXPIRED"})
        mets = fa.metrics(fs, close_kvnd=90.0)
        self.assertAlmostEqual(by_id(mets)["M15"]["value"], 20.0)
        text = fa.render_text(fs, mets, fa.comments(fs, mets, dt.date(2026, 12, 11)))
        self.assertIn("không thành công (AUTH_KEY_EXPIRED)", text)
        self.assertIn("kỳ Q3/2026, lấy ngày ", text)

    def test_comments_are_descriptive(self):
        fs = load(statements(company("AAA")), "AAA")
        mets = fa.metrics(fs, close_kvnd=90.0)
        notes = fa.comments(fs, mets, dt.date(2027, 3, 1))
        self.assertEqual([n["code"] for n in notes], ["F01", "F02", "F04"])
        self.assertIn("tăng 50,0% so với cùng kỳ", notes[1]["text"])
        neg = statements(company("NEG"), extra=(                                          # a restated balance sheet
            "INSERT INTO fin_fetch(run_id,symbol,statement,source,status,fetched_at) VALUES(1,'NEG','BS','fhsc','done','2026-12-11T00:00:00Z');"
            "INSERT INTO fin_line(symbol,statement,period,line_id,value,fetch_id,first_seen_at) VALUES('NEG','BS','2026-Q3','BS_EQUITY',"
            "-1,(SELECT MAX(fetch_id) FROM fin_fetch),'2026-12-11T00:00:00Z');"))
        fsn = load(neg, "NEG")
        self.assertIn("F03", [n["code"] for n in fa.comments(fsn, fa.metrics(fsn, close_kvnd=1.0), dt.date(2026, 11, 1))])
        words = [n["text"].lower() for n in notes] + [x.lower() for x in fa.LABELS.values()] + \
            [x.lower() for x in fa.FLAG_TEXT.values()] + [x.lower() for x in fa.REASON_TEXT.values()]
        self.assertFalse([w for w in words if any(f in w for f in cm.FORBIDDEN)])


class FinancialsTab(BoardCase):
    def setUp(self):
        super().setUp()
        f, ln = company("S30")
        make_fund(self.s.fundamentals_db, fetches=f, lines=ln)

    def test_tab_overview_and_analyze(self):
        t = self.board(g="all", t="S30", tab="fin").text
        for x in ("Kỳ Q3/2026", "<svg width=\"560\"", "Doanh thu thuần", "P/E", "EV/EBITDA", "— (nguồn không có dòng này)",
                  "Q4/2024", "không phân phối lại"):
            self.assertIn(x, t)
        self.assertNotIn("Q3/2024</td>", t)                                                # 8 quarters only
        ov = self.board(g="all", t="S30", tab="ov").text
        self.assertIn("P/E", ov)
        self.assertIn("EPS (TTM) (Q3/2026)", ov)
        self.assertIn("Chưa có báo cáo tài chính", self.board(g="all", t="S31", tab="fin").text)
        text = cli._financial_text(self.s, "S30", {"close": 90.0})
        self.assertIn("TÀI CHÍNH", text)
        self.assertIn("M15 P/E", text)
        self.assertIn("20,00×", text)


if __name__ == "__main__":
    unittest.main()
