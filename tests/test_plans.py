"""Tests for the S4 buy-plan slice: entry band, default stop, candidate rule, sizing adapter and engine parity, plan storage
and status, fills against plans, digest wiring, and the CLI path.

Synthetic data only: no network, no vnstock, no real data.
Run with the app environment:  & ".venv\\Scripts\\python.exe" -B -m unittest tests.test_plans -v
"""
import ast
import csv
import datetime as dt
import importlib.util
import io
import json
import math
import random
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction as F
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_holdings import series  # noqa: E402

from ai_stock_scanner import cli  # noqa: E402
from ai_stock_scanner.alerts import run as rn  # noqa: E402
from ai_stock_scanner.config import Account, Settings, Sizing  # noqa: E402
from ai_stock_scanner.holdings import commands as hc  # noqa: E402
from ai_stock_scanner.ingest.sessions import VN_TZ  # noqa: E402
from ai_stock_scanner.plans import entry as en  # noqa: E402
from ai_stock_scanner.plans import report as rp  # noqa: E402
from ai_stock_scanner.plans import sizing_inputs as si  # noqa: E402
from ai_stock_scanner.plans import store  # noqa: E402
from ai_stock_scanner.plans.build import build_plans  # noqa: E402
from ai_stock_scanner.sizing import engine as eng  # noqa: E402
from ai_stock_scanner.storage.db import connect, init_database  # noqa: E402
from ai_stock_scanner.storage.schema import APP_STATE_MIGRATIONS, SCANNER_MIGRATIONS  # noqa: E402

D = dt.date


def at(y, m, d, hh=16, mm=0):
    return dt.datetime(y, m, d, hh, mm, tzinfo=VN_TZ)


# ------------------------------------------------------------------------------------------------ pure rules
def baseline_oracle():
    """The real tick/band/entry functions of scripts/scan/rs20_scan.py, extracted without importing pandas."""
    tree = ast.parse((ROOT / "scripts" / "scan" / "rs20_scan.py").read_text(encoding="utf-8"))
    keep = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in ("tick_size", "floor_to_tick", "ceil_to_tick", "entry_plan"))
            or (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in ("BAND", "ENTRY_CAP") for t in n.targets))]
    ns = {"math": math}
    exec(compile(ast.Module(body=keep, type_ignores=[]), "rs20_scan_extract", "exec"), ns)
    return ns


class TestEntryBand(unittest.TestCase):
    def test_known_values(self):
        b = en.entry_band("HOSE", 100_000)
        self.assertEqual((b["floor_vnd"], b["ceiling_vnd"], b["entry_cap_vnd"], b["tick"]), (93_000, 107_000, 102_000, 100))
        b = en.entry_band("HOSE", 12_500)
        self.assertEqual(b["entry_cap_vnd"], 12_750)               # 1.02 x 12,500 = 12,750 on a 50 tick
        self.assertFalse(b["unobtainable"])

    def test_cap_rounds_down_to_the_tick_never_up(self):
        for close in (9_990, 10_030, 49_950, 50_100, 12_345):
            b = en.entry_band("HOSE", close)
            self.assertLessEqual(b["entry_cap_vnd"], 1.02 * close + 1e-6)
            self.assertEqual(b["entry_cap_vnd"] % b["tick"], 0)

    def test_unresolved_venue_uses_the_hose_band(self):
        self.assertEqual(en.entry_band(None, 100_000)["ceiling_vnd"], 107_000)

    def test_matches_the_baseline_scan_function_exactly(self):
        o = baseline_oracle()
        rng = random.Random(7)
        for _ in range(400):
            ex = rng.choice(["HOSE", "HNX", "UPCOM"])
            close = rng.choice([rng.randint(1_000, 9_999), rng.randint(10_000, 49_950), rng.randint(50_000, 400_000)])
            ref, mine = o["entry_plan"](ex, float(close)), en.entry_band(ex, close)
            self.assertEqual((ref["entry_limit_cap"], ref["ceiling"], ref["floor"]),
                             (mine["entry_cap_vnd"], mine["ceiling_vnd"], mine["floor_vnd"]), (ex, close))


class TestDefaultStop(unittest.TestCase):
    R = Sizing()

    def test_two_atr_within_the_clip(self):
        stop, pct = en.default_stop("HOSE", 127_500, 0.04, self.R)          # 8% below the cap
        self.assertEqual(stop, 117_300)
        self.assertAlmostEqual(pct, 1 - 117_300 / 127_500)

    def test_clipped_to_three_and_twelve_percent(self):
        lo, _ = en.default_stop("HOSE", 100_000, 0.001, self.R)
        hi, _ = en.default_stop("HOSE", 100_000, 0.30, self.R)
        self.assertLessEqual(lo, 97_000)
        self.assertGreater(lo, 96_500)
        self.assertLessEqual(hi, 88_000)
        self.assertGreater(hi, 87_500)

    def test_always_below_the_cap_and_on_the_tick(self):
        for cap in (9_900, 12_750, 49_950, 102_000):
            for natr in (0.0, 0.02, 0.05, 0.5):
                stop, _ = en.default_stop("HOSE", cap, natr, self.R)
                self.assertLess(stop, cap)
                self.assertEqual(stop % (10 if stop < 10_000 else 50 if stop < 50_000 else 100), 0)


def cand(sym, score, pct=99.0, trend=True, close=125_000, natr=0.04, ex="HOSE"):
    return en.Candidate(sym, ex, close, 0.3, close - 5_000, natr, 5e10, score, pct, trend)


class TestPick(unittest.TestCase):
    def test_rule_threshold_trend_order_and_limit(self):
        cs = [cand("AAA", 0.30), cand("BBB", 0.50), cand("CCC", 0.40, pct=89.9), cand("DDD", 0.45, trend=False),
              cand("EEE", 0.50), cand("FFF", 0.20), cand("GGG", 0.10), cand("HHH", 0.05), cand("III", 0.01)]
        got = [c.symbol for c in en.pick(cs, Sizing())]
        self.assertEqual(got, ["BBB", "EEE", "AAA", "FFF", "GGG"])         # equal scores by symbol; top 5; CCC and DDD out

    def test_percentile_boundary_is_inclusive(self):
        self.assertEqual([c.symbol for c in en.pick([cand("AAA", 0.3, pct=90.0)], Sizing())], ["AAA"])

    def test_thresholds_come_from_the_settings(self):
        r = Sizing(max_candidates=1, min_percentile=95.0)
        got = en.pick([cand("AAA", 0.3, pct=94.0), cand("BBB", 0.2), cand("CCC", 0.4)], r)
        self.assertEqual([c.symbol for c in got], ["CCC"])


class TestScanFile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)

    def write(self, name, rows, header=None):
        p = Path(self.tmp.name) / name
        header = header or ["symbol", "exchange", "close", "r20", "sma20", "prior_high20", "natr14", "turnover_median_vnd",
                            "score", "percentile", "trend_ok"]
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)
        return p

    def test_reads_thousand_vnd_as_whole_vnd(self):
        p = self.write("rs20_sma20_2026-11-05.csv", [["NKG", "HOSE", "12.5", "0.366", "11.333", "12.5", "0.043", "7.1e10", "0.365", "99.6", "True"]])
        c = en.read_scan_csv(p)[0]
        self.assertEqual((c.symbol, c.close_vnd, c.sma20_vnd, c.trend_ok), ("NKG", 12_500, 11_333, True))

    def test_missing_column_and_bad_row_are_named(self):
        p = self.write("x_2026-11-05.csv", [["A", "HOSE", "1"]], header=["symbol", "exchange", "close"])
        with self.assertRaisesRegex(en.ScanFileError, "missing columns"):
            en.read_scan_csv(p)
        p = self.write("y_2026-11-05.csv", [["A", "HOSE", "abc", "0.1", "1", "1", "0.1", "1", "0.1", "99", "True"]])
        with self.assertRaisesRegex(en.ScanFileError, "line 2"):
            en.read_scan_csv(p)

    def test_signal_date_comes_from_the_file_name(self):
        self.assertEqual(en.signal_date_from_name(Path("rs20_sma20_2026-11-05.csv")), "2026-11-05")
        self.assertIsNone(en.signal_date_from_name(Path("candidates.csv")))

    def test_content_hash_is_stable_and_sensitive(self):
        a = {"x": 1, "y": [1, 2]}
        self.assertEqual(en.content_hash(a), en.content_hash({"y": [1, 2], "x": 1}))
        self.assertNotEqual(en.content_hash(a), en.content_hash({"x": 1, "y": [1, 3]}))


# ------------------------------------------------------------------------------------------------ sizing adapter
class TestSizingInputs(unittest.TestCase):
    def test_sigma20_needs_twenty_returns_and_is_quantised(self):
        flat = [("d", 100.0, 1)] * 21
        self.assertEqual(si.sigma20(flat), F(0))
        self.assertIsNone(si.sigma20([("d", 100.0, 1)] * 20))              # 19 returns: unknown, never 0
        wob = [("d", 100.0 + (i % 2), 1) for i in range(21)]
        s = si.sigma20(wob)
        self.assertEqual(s.denominator, 10**6 // math.gcd(s.numerator, 10**6))
        self.assertGreater(s, 0)

    def test_median20_volume_needs_twenty_values(self):
        self.assertIsNone(si.median20_volume([("d", 1.0, 5)] * 19))
        self.assertIsNone(si.median20_volume([("d", 1.0, None)] * 25))
        self.assertEqual(si.median20_volume([("d", 1.0, v) for v in range(1, 22)]), 11)    # last 20 values 2..21: median 11.5, kept as 11 (rounds the cap down)

    def test_effective_sigma(self):
        self.assertEqual(si.effective_sigma(F(2, 100), F(1, 100)), (F(2, 100), None))
        self.assertEqual(si.effective_sigma(F(1, 100), F(1, 100)), (F(2, 100), None))             # index floor binds
        self.assertEqual(si.effective_sigma(None, F(1, 100)), (F(2, 100), "OWN_SIGMA_UNKNOWN"))
        self.assertEqual(si.effective_sigma(F(1, 100), None), (F(1, 100), "INDEX_SIGMA_UNKNOWN"))
        self.assertEqual(si.effective_sigma(None, None), (None, None))

    def test_engine_config_uses_exact_fractions_from_decimal_settings(self):
        c = si.engine_config(Sizing(fee_buy_rate=0.0015, risk_per_trade=0.005))
        self.assertEqual((c.fee_buy_rate, c.r_trade, c.vol_m, c.gap_allowance), (F(3, 2000), F(1, 200), F(3), F(1, 40)))


def research_module():
    path = ROOT / "research" / "notes" / "R10_evidence" / "r10_sizing" / "sizing_ref.py"
    if not path.exists():
        return None
    spec = importlib.util.spec_from_file_location("sizing_ref_research", path)
    m = importlib.util.module_from_spec(spec)
    sys.modules["sizing_ref_research"] = m          # dataclasses resolve their own module through sys.modules
    spec.loader.exec_module(m)
    return m


@unittest.skipIf(research_module() is None, "research sizing_ref.py not present")
class TestEngineParity(unittest.TestCase):
    """The vendored engine must give the research reference's answer on random plans (so the copy cannot drift)."""

    def test_same_result_on_random_inputs(self):
        ref, rng = research_module(), random.Random(11)
        for i in range(300):
            ex = rng.choice(["HOSE", "HNX", "UPCOM"])
            price = rng.choice([rng.randrange(5_000, 9_990, 10), rng.randrange(10_000, 49_950, 50), rng.randrange(50_000, 300_000, 100)])
            stop = max(100, int(price * rng.uniform(0.80, 0.98)))
            sig = rng.choice([None, F(rng.randint(5, 60), 1000)])
            equity = rng.choice([None, 100_000_000, 500_000_000, 2_000_000_000])
            vol = rng.choice([None, rng.randint(20_000, 5_000_000)])
            cashv = rng.choice([None, equity or 0, (equity or 0) // 5])
            kw_cfg = dict(vol_m=F(3), gap_allowance=F(25, 1000))
            outs = []
            for m in (eng, ref):
                acct = (None if equity is None else m.Account(equity=equity, settled_cash=cashv, unsettled=(), debt=0, positions=(), pending=()))
                plan = m.Plan("XXX", ex, price, stop, "RAW_ESTIMATED", 0, ("1",), 0, None, sig)
                r = m.size_position(plan, acct, m.Market(median20_volume=vol), m.Config(**kw_cfg))
                outs.append((r.status, r.q_allowed, tuple(r.binding), r.completeness, tuple(r.reasons)))
            self.assertEqual(outs[0], outs[1], (i, ex, price, stop, sig, equity, vol, cashv))


# ------------------------------------------------------------------------------------------------ build and store
class PlanCase(unittest.TestCase):
    NOW = at(2026, 11, 6, 16)                        # Friday after the close; the next session is Monday 2026-11-09

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.s = self.settings()
        self.make_crawl()
        self.app = init_database(self.s.app_state_db, APP_STATE_MIGRATIONS, db_kind="app_state", data_mode="real")
        self.addCleanup(lambda: self.app.close())

    def settings(self, **account):
        return Settings(data_dir=self.dir, account=Account(**account))

    def make_crawl(self, last=D(2026, 11, 6), n=45, volume=5_000_000, syms=("AAA", "BBB")):
        crawl = sqlite3.connect(self.s.crawl_db)
        crawl.executescript(
            "CREATE TABLE symbols(symbol TEXT PRIMARY KEY, exchange TEXT, organ_name TEXT, icb_code_lv2 TEXT, in_vn100 INTEGER, tier INTEGER, snapshot_at TEXT);"
            "CREATE TABLE daily_bars(symbol TEXT, d TEXT, batch TEXT, open REAL, high REAL, low REAL, close REAL, volume INTEGER,"
            " source TEXT, retrieved_at TEXT, PRIMARY KEY(symbol,d,batch)) WITHOUT ROWID;")
        for k, sym in enumerate(syms):
            crawl.execute("INSERT INTO symbols VALUES(?,?,?,?,?,?,?)", (sym, "HOSE", sym, f"ICB{k}", 0, 2, "x"))
        crawl.execute("INSERT INTO symbols VALUES('VNINDEX','INDEX','VNINDEX',NULL,0,2,'x')")
        for sym in (*syms, "VNINDEX"):
            top = {"AAA": 125.0, "BBB": 50.0}.get(sym, 1200.0)
            closes = [top * (0.8 + 0.2 * i / (n - 1)) + (0.6 if i % 2 else -0.6) * top / 100 for i in range(n)]
            closes[-1] = top
            for b, c in zip(series(last, closes, rng=top * 0.01), closes):
                crawl.execute("INSERT INTO daily_bars VALUES(?,?,?,?,?,?,?,?,?,?)", (sym, b.d.isoformat(), "b", b.open, b.high, b.low, b.close, volume, "t", "x"))
        crawl.commit()
        crawl.close()

    def csv(self, rows=None, name="rs20_sma20_2026-11-06.csv"):
        rows = rows if rows is not None else [("AAA", 125.0, 0.40, 99.0), ("BBB", 50.0, 0.30, 95.0)]
        p = self.dir / name
        with open(p, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["symbol", "exchange", "close", "r20", "sma20", "prior_high20", "natr14", "turnover_median_vnd", "score", "percentile", "trend_ok"])
            for sym, close, score, pct in rows:
                w.writerow([sym, "HOSE", close, score, close * 0.95, close, 0.04, 5e10, score, pct, "True"])
        return p

    def build(self, settings=None, **kw):
        return build_plans(settings or self.s, kw.pop("path", None) or self.csv(), kw.pop("now", self.NOW), **kw)

    def scanner(self):
        c = connect(self.s.scanner_db, readonly=True)
        self.addCleanup(c.close)
        return c

    def rows(self, sql):
        return self.scanner().execute(sql).fetchall()


class TestBuildPlans(PlanCase):
    def test_a_current_scan_builds_saves_and_labels_the_plans(self):
        r = self.build()
        self.assertFalse(r.stale)
        self.assertEqual([p["ticker"] for p in r.plans], ["AAA", "BBB"])              # best score first
        a = r.plans[0]
        self.assertEqual((a["signal_session"], a["entry_session"], a["time_exit_session"]), ("2026-11-06", "2026-11-09", "2026-11-23"))
        self.assertEqual((a["signal_close_vnd"], a["entry_cap_vnd"], a["floor_vnd"], a["ceiling_vnd"]), (125_000, 127_500, 116_300, 133_700))
        self.assertLess(a["stop_vnd"], a["entry_cap_vnd"])
        self.assertEqual(r.saved, {"AAA": "created", "BBB": "created"})
        self.assertEqual(self.rows("SELECT ticker, rev FROM entry_plan ORDER BY ticker"), [("AAA", 0), ("BBB", 0)])

    def test_without_equity_the_size_is_cannot_assess_with_labelled_examples(self):
        p = self.build().plans[0]
        pers = p["sizing"]["personal"]
        self.assertEqual((pers["status"], pers["q_allowed"]), ("CANNOT_ASSESS", None))          # unknown is never zero
        self.assertIn("EQUITY_UNKNOWN", " ".join(pers["reasons"]))
        self.assertEqual([h["reference_equity_vnd"] for h in p["sizing"]["hypothetical"]], [100_000_000, 500_000_000, 2_000_000_000])
        text = rp.render_plan(p)
        self.assertIn("CANNOT BE ASSESSED", text)
        self.assertIn("NOT your size", text)

    def test_rerunning_identical_inputs_creates_nothing(self):
        self.build()
        again = self.build()
        self.assertEqual(again.saved, {"AAA": "unchanged", "BBB": "unchanged"})
        self.assertEqual(self.rows("SELECT COUNT(*) FROM entry_plan"), [(2,)])

    def test_changed_inputs_make_a_new_revision_and_keep_the_old_one(self):
        self.build()
        s2 = self.settings(equity_vnd=1_000_000_000, cash_vnd=1_000_000_000, debt_vnd=0, as_of=D(2026, 11, 6))
        r = self.build(settings=s2)
        self.assertEqual(r.saved["AAA"], "revised")
        self.assertEqual(self.rows("SELECT ticker, rev FROM entry_plan WHERE ticker='AAA' ORDER BY rev"), [("AAA", 0), ("AAA", 1)])
        keys = [p["plan_key"] for p in store.latest_plans(self.scanner())]
        self.assertEqual(sorted(keys), ["AAA|2026-11-06|r1", "BBB|2026-11-06|r1"])      # equity changes every plan's size

    def test_stale_scan_is_a_preview_and_saves_nothing(self):
        r = self.build(path=self.csv(name="rs20_sma20_2026-11-05.csv"))
        self.assertTrue(r.stale)
        self.assertIn("2026-11-05", " ".join(r.stale_reasons))
        self.assertEqual(len(r.plans), 2)
        self.assertEqual(r.saved, {})
        self.assertFalse(self.s.scanner_db.exists() and self.rows("SELECT COUNT(*) FROM entry_plan")[0][0])
        self.assertIn("STALE_INPUT", rp.render_build(r))

    def test_stale_prices_block_saving_even_when_the_file_date_is_right(self):
        (self.dir / "market_daily.sqlite").unlink()
        self.make_crawl(last=D(2026, 11, 3))
        r = self.build()
        self.assertTrue(r.stale)
        self.assertEqual(r.saved, {})
        self.assertEqual(r.plans[0]["sizing"]["personal"]["status"], "CANNOT_ASSESS")           # a stale price is never sized

    def test_no_candidate_is_reported_as_nothing_about_the_market(self):
        r = self.build(path=self.csv(rows=[("AAA", 125.0, 0.4, 80.0)]))
        self.assertEqual(r.plans, [])
        self.assertIn("says nothing about the market", " ".join(r.notes))

    def test_file_name_without_a_date_is_refused(self):
        with self.assertRaisesRegex(en.ScanFileError, "must end with _YYYY-MM-DD"):
            self.build(path=self.csv(name="candidates.csv"))

    def test_saved_plan_cannot_be_edited_or_deleted(self):
        self.build()
        c = init_database(self.s.scanner_db, SCANNER_MIGRATIONS, db_kind="scanner", data_mode="real")
        self.addCleanup(c.close)
        with self.assertRaises(sqlite3.DatabaseError):
            c.execute("UPDATE entry_plan SET stop_vnd=1")
        with self.assertRaises(sqlite3.DatabaseError):
            c.execute("DELETE FROM entry_plan")


class TestPersonalSizing(PlanCase):
    def equity(self, equity=1_000_000_000, cash=1_000_000_000, debt=0, as_of=D(2026, 11, 6)):
        return self.settings(equity_vnd=equity, cash_vnd=cash, debt_vnd=debt, as_of=as_of)

    def test_with_a_complete_account_the_size_is_a_lot_multiple_within_every_cap(self):
        p = self.build(settings=self.equity()).plans[0]
        pers = p["sizing"]["personal"]
        self.assertEqual(pers["status"], "OK", pers["reasons"])
        q = pers["q_allowed"]
        self.assertGreater(q, 0)
        self.assertEqual(q % 100, 0)
        self.assertLessEqual(q * p["entry_cap_vnd"], 0.10 * 1_000_000_000)                     # single-name cap
        self.assertLessEqual(q * (p["entry_cap_vnd"] - p["stop_vnd"]), 0.005 * 1_000_000_000)   # planned loss is at most 0.5% of equity
        self.assertTrue(pers["binding"])
        self.assertIn("up to", rp.render_plan(p))

    def test_account_without_a_date_is_stale_not_fresh(self):
        p = self.build(settings=self.equity(as_of=None)).plans[0]
        self.assertEqual(p["sizing"]["personal"]["status"], "CANNOT_ASSESS")
        self.assertIn("ACCOUNT_STALE", " ".join(p["sizing"]["personal"]["reasons"]))
        self.assertIn("older than 3 days", rp.render_plan(p))

    def test_unknown_debt_is_cannot_assess_not_zero_debt(self):
        p = self.build(settings=self.equity(debt=None)).plans[0]
        self.assertEqual(p["sizing"]["personal"]["status"], "CANNOT_ASSESS")
        self.assertIn("DEBT_UNKNOWN", " ".join(p["sizing"]["personal"]["reasons"]))

    def test_short_volume_history_cannot_be_assessed_and_is_not_a_zero(self):
        (self.dir / "market_daily.sqlite").unlink()
        self.make_crawl(n=25)
        p = self.build(settings=self.equity(), path=self.csv()).plans[0]
        self.assertEqual(p["sizing"]["personal"]["status"], "OK")                              # 25 bars still give 20 volumes
        (self.dir / "market_daily.sqlite").unlink()
        self.make_crawl(n=19)
        p = self.build(settings=self.equity()).plans[0]
        self.assertEqual(p["sizing"]["personal"]["status"], "CANNOT_ASSESS")
        self.assertIn("LIQUIDITY", " ".join(p["sizing"]["personal"]["reasons"]))

    def test_a_name_already_held_sizes_to_zero(self):
        hc.add_trade(self.app, ticker="AAA", side="buy", trade_date="2026-11-02", quantity=100, price_vnd=120_000, fee_vnd=0, now=self.NOW)
        hc.set_plan(self.app, ticker="AAA", stop_vnd=110_000)
        pers = self.build(settings=self.equity()).plans[0]["sizing"]["personal"]
        self.assertEqual(pers["status"], "ZERO")
        self.assertIn("HELD_NAME", pers["binding"])

    def test_earlier_plans_reserve_cash_for_later_ones(self):
        base = self.build(settings=self.equity()).plans
        first_cost = base[0]["sizing"]["personal"]["q_allowed"] * base[0]["entry_cap_vnd"]
        tight = self.equity(cash=first_cost + 1_000_000)                                        # enough for plan 1 only
        a, b = self.build(settings=tight).plans
        self.assertEqual(a["sizing"]["personal"]["status"], "OK")
        self.assertLess(b["sizing"]["personal"]["q_allowed"] or 0, base[1]["sizing"]["personal"]["q_allowed"])
        self.assertIn("CASH", b["sizing"]["personal"]["binding"])

    def test_costs_and_limits_are_stored_with_the_plan_for_reproduction(self):
        s = self.build(settings=self.equity()).plans[0]["sizing"]
        self.assertEqual(s["limits"]["fee_buy_rate"], 0.0015)
        self.assertEqual(s["account"]["equity_vnd"], 1_000_000_000)
        self.assertTrue(any("PLACEHOLDERS" in x for x in s["assumptions"]))
        self.assertTrue(any("Drawdown multiplier is fixed at 1" in x for x in s["assumptions"]))


# ------------------------------------------------------------------------------------------------ status and fills
def plan_row(**kw):
    p = {"plan_key": "AAA|2026-11-06|r0", "ticker": "AAA", "signal_session": "2026-11-06", "entry_session": "2026-11-09",
         "entry_cap_vnd": 127_500, "stop_vnd": 117_300, "time_exit_sessions": 10, "time_exit_session": "2026-11-23",
         "sizing": {"personal": {"status": "OK", "q_allowed": 300}}, "superseded": False}
    p.update(kw)
    return p


class TestStatus(unittest.TestCase):
    def test_derivation_and_precedence(self):
        p, t0, t1 = plan_row(), D(2026, 11, 6), D(2026, 11, 10)
        self.assertEqual(store.derive_status(p, {}, {}, t0), "ENTRY_SETUP")
        self.assertEqual(store.derive_status(p, {}, {}, D(2026, 11, 9)), "ENTRY_SETUP")          # the entry session itself is still open
        self.assertEqual(store.derive_status(p, {}, {}, t1), "EXPIRED")
        self.assertEqual(store.derive_status(p, {p["plan_key"]: "SKIPPED_GAP_UP"}, {}, t1), "SKIPPED_GAP_UP")
        self.assertEqual(store.derive_status(p, {p["plan_key"]: "CANCELLED"}, {}, t0), "CANCELLED")
        self.assertEqual(store.derive_status(p, {}, {p["plan_key"]: 1}, t1), "FILLED")           # a fill outranks expiry
        self.assertEqual(store.derive_status(plan_row(superseded=True), {}, {}, t0), "SUPERSEDED")


class FillCase(PlanCase):
    def setUp(self):
        super().setUp()
        self.plan = self.build().plans[0]
        self.key = self.plan["plan_key"]

    def fill(self, **kw):
        a = dict(ticker="AAA", trade_date="2026-11-09", quantity=100, price_vnd=127_000, fee_vnd=0, now=at(2026, 11, 9, 16))
        a.update(kw)
        return hc.record_fill(self.app, self.plan, status=a.pop("status", "ENTRY_SETUP"), **a)

    def live(self):
        return store.owner_records(self.app)


class TestRecordFill(FillCase):
    def test_clean_fill_links_seeds_the_stop_and_marks_the_plan_filled(self):
        r = self.fill()
        self.assertEqual([d["code"] for d in r.deviations], ["SIZE_NOT_ASSESSED"])               # no equity: no size limit was checked
        self.assertTrue(r.plan_seeded)
        self.assertEqual(self.app.execute("SELECT stop_vnd, time_exit_sessions, note FROM holding_plan").fetchall(),
                         [(self.plan["stop_vnd"], 10, f"seeded from {self.key}")])
        self.assertEqual(self.live()[1], {self.key: 1})
        self.assertEqual(store.derive_status(self.plan, *self.live(), D(2026, 11, 20)), "FILLED")

    def test_deviations_are_recorded_for_the_journal(self):
        r = self.fill(trade_date="2026-11-10", price_vnd=128_500, now=at(2026, 11, 10, 16))
        self.assertEqual({d["code"] for d in r.deviations}, {"DIFFERENT_SESSION", "PRICE_ABOVE_CAP", "SIZE_NOT_ASSESSED"})
        stored = json.loads(self.app.execute("SELECT deviations_json FROM trade_plan_link").fetchone()[0])
        self.assertEqual({d["code"] for d in stored}, {d["code"] for d in r.deviations})

    def test_over_size_is_flagged_only_when_a_size_was_assessed(self):
        plan = plan_row(sizing={"personal": {"status": "OK", "q_allowed": 300}})
        dev = hc.fill_deviations(plan, ticker="AAA", side="BUY", trade_date=D(2026, 11, 9), quantity=400, price_vnd=127_000)
        self.assertEqual([d["code"] for d in dev], ["OVER_SIZED"])
        dev = hc.fill_deviations(plan, ticker="AAA", side="BUY", trade_date=D(2026, 11, 9), quantity=300, price_vnd=127_000)
        self.assertEqual(dev, [])

    def test_filling_exactly_at_the_cap_is_not_a_deviation_but_one_tick_above_is(self):
        plan = plan_row(sizing={"personal": {"status": "OK", "q_allowed": 300}})
        args = dict(ticker="AAA", side="BUY", trade_date=D(2026, 11, 9), quantity=100)
        self.assertEqual(hc.fill_deviations(plan, price_vnd=127_500, **args), [])
        self.assertEqual([d["code"] for d in hc.fill_deviations(plan, price_vnd=127_600, **args)], ["PRICE_ABOVE_CAP"])

    def test_wrong_ticker_side_or_date_are_refused_and_leave_nothing(self):
        for kw, msg in ((dict(ticker="BBB"), "is for AAA"), (dict(trade_date="2026-11-06"), "not after the plan's signal session")):
            with self.assertRaisesRegex(hc.CommandError, msg):
                self.fill(**kw)
        with self.assertRaisesRegex(hc.CommandError, "only be linked to a BUY"):
            hc.fill_deviations(self.plan, ticker="AAA", side="SELL", trade_date=D(2026, 11, 9), quantity=1, price_vnd=1)
        self.assertEqual(self.app.execute("SELECT COUNT(*) FROM trade").fetchone()[0], 0)
        self.assertEqual(self.app.execute("SELECT COUNT(*) FROM trade_plan_link").fetchone()[0], 0)

    def test_a_failed_trade_leaves_no_link_row(self):
        with self.assertRaisesRegex(hc.CommandError, "future"):
            self.fill(trade_date="2026-11-09", now=at(2026, 11, 6, 16))                         # fill dated after "today"
        self.assertEqual(self.app.execute("SELECT COUNT(*) FROM trade_plan_link").fetchone()[0], 0)

    def test_cancelled_or_replaced_plans_cannot_take_a_fill(self):
        for st in ("CANCELLED", "SKIPPED_GAP_UP", "SKIPPED_OTHER", "SUPERSEDED"):
            with self.assertRaisesRegex(hc.CommandError, st if st != "SUPERSEDED" else "newer revision"):
                self.fill(status=st)

    def test_fill_at_or_below_the_stop_is_recorded_but_the_stop_is_not_seeded(self):
        r = self.fill(price_vnd=self.plan["stop_vnd"])
        self.assertFalse(r.plan_seeded)
        self.assertIn("average cost", r.seed_error)
        self.assertIn("FILLED_AT_OR_BELOW_STOP", [d["code"] for d in r.deviations])
        self.assertEqual(self.app.execute("SELECT COUNT(*) FROM trade").fetchone()[0], 1)

    def test_voiding_the_trade_reopens_the_plan(self):
        r = self.fill()
        hc.void_trade(self.app, r.trade_id, "typo")
        self.assertEqual(self.live()[1], {})
        self.assertEqual(store.derive_status(self.plan, *self.live(), D(2026, 11, 9)), "ENTRY_SETUP")


class TestPlanOutcome(FillCase):
    def test_cancel_and_skip_are_recorded_and_change_the_status(self):
        hc.record_plan_outcome(self.app, plan_key=self.key, outcome="SKIPPED_GAP_UP", reason="opened above the band")
        self.assertEqual(store.derive_status(self.plan, *self.live(), D(2026, 11, 9)), "SKIPPED_GAP_UP")
        self.assertEqual(self.app.execute("SELECT reason FROM plan_outcome").fetchone()[0], "opened above the band")

    def test_unknown_outcome_is_refused(self):
        with self.assertRaisesRegex(hc.CommandError, "outcome must be one of"):
            hc.record_plan_outcome(self.app, plan_key=self.key, outcome="DONE")

    def test_a_filled_plan_cannot_be_cancelled(self):
        self.fill()
        with self.assertRaisesRegex(hc.CommandError, "already has a recorded fill"):
            hc.record_plan_outcome(self.app, plan_key=self.key, outcome="CANCELLED")

    def test_records_are_append_only(self):
        hc.record_plan_outcome(self.app, plan_key=self.key, outcome="CANCELLED")
        for sql in ("UPDATE plan_outcome SET outcome='SKIPPED_OTHER'", "DELETE FROM plan_outcome"):
            with self.assertRaises(sqlite3.DatabaseError):
                self.app.execute(sql)


# ------------------------------------------------------------------------------------------------ digest and CLI
class TestDigestWiring(PlanCase):
    def run_scan(self, now=None):
        return rn.run_scan(self.s, now=now or self.NOW)

    def test_saved_setups_appear_in_the_digest_and_start_a_new_vintage(self):
        r0 = self.run_scan()
        self.assertIn("No open setup", r0.digest_text)
        self.build()
        r1 = self.run_scan()
        self.assertEqual((r0.vintage, r1.vintage, r1.status), (0, 1, "completed"))             # a new plan is new input, not a replay
        self.assertIn("AAA", r1.digest_text)
        self.assertIn("buy only at or below 127,500 on 2026-11-09", r1.digest_text)
        self.assertEqual(self.run_scan().status, "replay")

    def test_digest_wording_stays_neutral(self):
        self.build()
        text = (self.run_scan().digest_text + rp.render_build(self.build())).lower()
        for word in ("top pick", "guarantee", "will rise", "buy now", "must buy", "expected gain", "recommend"):
            self.assertNotIn(word, text)
        for needle in ("not orders", "do not chase", "not an order and not advice", "reasons not to act"):
            self.assertIn(needle, text)

    def test_cancelled_and_expired_plans_leave_the_digest(self):
        self.build()
        key = store.latest_plans(self.scanner())[0]["plan_key"]
        hc.record_plan_outcome(self.app, plan_key=key, outcome="CANCELLED")
        text = self.run_scan().digest_text
        self.assertNotIn(key, text)
        self.assertIn("BBB", text)
        self.assertEqual(store.active_setups(self.s.scanner_db, self.s.app_state_db, "2026-11-09"), [])      # entry session over


class TestCli(PlanCase):
    def cfg(self):
        p = self.dir / "cfg.yaml"
        p.write_text(f"data_dir: {json.dumps(str(self.dir))}\n", encoding="utf-8")
        return str(p)

    def call(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), mock.patch.object(cli, "_now", return_value=self.NOW):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_scan_list_fill_and_cancel_through_the_command_line(self):
        f = str(self.csv())
        code, out, _ = self.call("buy", "--config", self.cfg(), "scan", "--file", f)
        self.assertEqual(code, 0)
        self.assertIn("AAA|2026-11-06|r0", out)
        self.assertIn("Conditional setup for review", out)
        code, out, _ = self.call("buy", "--config", self.cfg(), "list")
        self.assertIn("ENTRY_SETUP", out)
        code, out, err = self.call("trade", "--config", self.cfg(), "add", "--ticker", "AAA", "--side", "buy", "--date", "2026-11-09",
                                   "--qty", "100", "--price", "127000", "--fee", "0", "--plan", "AAA|2026-11-06|r0", "--allow-unknown")
        self.assertEqual(code, 0, err)
        self.assertIn("recorded trade 1 against plan AAA|2026-11-06|r0", out)
        self.assertIn("stop and time exit saved", out)
        code, out, _ = self.call("buy", "--config", self.cfg(), "list")
        self.assertIn("FILLED", out)
        code, _, err = self.call("buy", "--config", self.cfg(), "cancel", "AAA|2026-11-06|r0")
        self.assertEqual(code, 2)
        self.assertIn("already has a recorded fill", err)
        code, out, _ = self.call("buy", "--config", self.cfg(), "skip", "BBB|2026-11-06|r0", "--gap-up", "--reason", "gap")
        self.assertEqual(code, 0)
        self.assertIn("SKIPPED_GAP_UP", out)

    def test_unknown_plan_and_empty_state_are_plain_errors(self):
        code, out, _ = self.call("buy", "--config", self.cfg(), "list")
        self.assertEqual((code, out.strip()), (0, "No buy plans saved."))
        code, _, err = self.call("buy", "--config", self.cfg(), "show", "ZZZ|2026-11-06|r0")
        self.assertEqual(code, 2)
        self.assertIn("no buy plans have been saved yet", err)
        self.build()
        code, _, err = self.call("buy", "--config", self.cfg(), "show", "ZZZ|2026-11-06|r0")
        self.assertIn("no plan", err)

    def test_preview_saves_nothing(self):
        code, out, _ = self.call("buy", "--config", self.cfg(), "scan", "--file", str(self.csv()), "--preview")
        self.assertEqual(code, 0)
        self.assertIn("(preview, not saved)", out)
        self.assertFalse(self.s.scanner_db.exists())


if __name__ == "__main__":
    unittest.main()
