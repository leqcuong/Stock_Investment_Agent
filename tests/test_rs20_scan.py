"""Tests for scripts/scan/rs20_scan.py on a synthetic database (no network, no real data).

Run: & "$HOME\\.venv\\Scripts\\python.exe" -m unittest discover -s tests -v
"""
import datetime as dt
from collections import Counter
import sqlite3
import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "scan"))
import rs20_scan as rs  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_stock_scanner.analysis import snapshot as sn  # noqa: E402  (standard library only: importable here)

DATES = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2026-10-05", periods=21)]  # 21 sessions
ASOF = dt.date.fromisoformat(DATES[-1])


def bars_from_closes(closes, volume=1_000_000):
    rows = []
    for d, c in zip(DATES, closes):
        rows.append((d, c, c * 1.01, c * 0.99, c, volume))
    return rows


def make_db(stocks, bench=None):
    """stocks: {symbol: (exchange, rows)}; rows = list of (d, o, h, l, c, v)."""
    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        create table meta(key text primary key, value text);
        create table symbols(symbol text primary key, exchange text);
        create table daily_bars(symbol text, d text, batch text, open real, high real, low real,
                                close real, volume integer, primary key(symbol,d,batch));
        insert into meta values ('daily_batch','b1');""")
    bench = bench or [1000.0] * 21
    stocks = {**stocks, "VNINDEX": ("INDEX", [(d, c, c, c, c, 1) for d, c in zip(DATES, bench)])}
    for sym, (exch, rows) in stocks.items():
        conn.execute("insert into symbols values (?,?)", (sym, exch))
        conn.executemany("insert into daily_bars values (?,?,?,?,?,?,?,?)",
                         [(sym, d, "b1", o, h, l, c, v) for d, o, h, l, c, v in rows])
    return conn


def trending(n=30):
    """n stocks, stock i rises 0.02%*(i+1) per session -> r20 increases with i (max about +13%)."""
    out = {}
    for i in range(n):
        closes = [100 * (1 + 0.0002 * (i + 1)) ** k for k in range(21)]
        out[f"S{i:02d}"] = ("HOSE", bars_from_closes(closes))
    return out


class PriceRules(unittest.TestCase):
    def test_tick_tiers_hose(self):
        self.assertEqual([rs.tick_size("HOSE", p) for p in (9_990, 10_000, 49_950, 50_000)], [10, 50, 50, 100])
        self.assertEqual(rs.tick_size("HNX", 5_000), 100)
        self.assertEqual(rs.tick_size("UPCOM", 80_000), 100)

    def test_entry_cap_rounds_down_to_tick(self):
        self.assertEqual(rs.entry_plan("HOSE", 100_000)["entry_limit_cap"], 102_000)
        self.assertEqual(rs.entry_plan("HOSE", 9_990)["entry_limit_cap"], 10_150)   # 10,189.8 -> tick 50
        self.assertEqual(rs.entry_plan("HOSE", 50_000)["entry_limit_cap"], 51_000)
        self.assertEqual(rs.entry_plan("HNX", 25_050)["entry_limit_cap"], 25_500)   # 25,551 -> tick 100

    def test_cap_never_above_ceiling_and_not_cancelled(self):
        for exch, px in (("HOSE", 100_000), ("HOSE", 9_990), ("HNX", 25_050), ("UPCOM", 3_000)):
            p = rs.entry_plan(exch, px)
            self.assertLessEqual(p["entry_limit_cap"], p["ceiling"])
            self.assertFalse(p["cancel"])
            self.assertGreater(p["ceiling"], px)
            self.assertLess(p["floor"], px)

    def test_percentile_ties(self):
        self.assertEqual(rs.percentile(pd.Series([5.0] * 10)).tolist(), [50.0] * 10)  # all equal -> 50
        p = rs.percentile(pd.Series([1.0, 2.0, 3.0, 4.0]))
        self.assertEqual(p.tolist(), [12.5, 37.5, 62.5, 87.5])


class Scan(unittest.TestCase):
    def db(self, *args, **kwargs):
        conn = make_db(*args, **kwargs)
        self.addCleanup(conn.close)
        return conn

    def test_top_decile_with_trend_selected_in_order(self):
        res = rs.run_scan(self.db(trending(30)), today=ASOF)
        self.assertEqual(res["state"], "OK_RESEARCH_PROXY")
        self.assertEqual(res["n_eligible"], 30)
        # N=30: p>=90 needs rank >= 28 -> the three fastest risers, best first
        self.assertEqual([c["symbol"] for c in res["candidates"]], ["S29", "S28", "S27"])
        c = res["candidates"][0]
        self.assertGreaterEqual(c["percentile"], 90)
        self.assertLessEqual(c["entry_limit_cap"], c["ceiling"])
        self.assertEqual(c["entry_session"][:10], rs.next_weekday(ASOF).isoformat())
        self.assertFalse(res["stale"])
        self.assertEqual(res["execution"], "EXECUTION_UNAVAILABLE")

    def test_top_ranked_but_below_sma20_is_not_a_candidate(self):
        stocks = trending(30)
        up = [100 * 1.06 ** k for k in range(11)]               # +6%/session, within the HOSE band
        down = [up[-1] * 0.97 ** k for k in range(1, 11)]       # then -3%/session
        stocks["SPK"] = ("HOSE", bars_from_closes(up + down))
        res = rs.run_scan(self.db(stocks), today=ASOF)
        spike = res["ranked"][res["ranked"].symbol == "SPK"].iloc[0]
        self.assertGreaterEqual(spike.percentile, 90)
        self.assertFalse(spike.trend_ok)
        self.assertNotIn("SPK", [c["symbol"] for c in res["candidates"]])

    def test_breakout_variant_uses_prior_high(self):
        stocks = trending(30)
        closes = [100 * 1.006 ** k for k in range(20)]
        closes.append(closes[-1] * 1.06)                    # last session closes above every prior high
        stocks["S29"] = ("HOSE", bars_from_closes(closes))
        res = rs.run_scan(self.db(stocks), variant="breakout", today=ASOF)
        self.assertIn("runner-up", res["baseline_id"])
        # S28 and S27 are in the top decile but slow risers: close does not exceed the prior 20-session high
        self.assertEqual([c["symbol"] for c in res["candidates"]], ["S29"])
        self.assertGreater(res["candidates"][0]["signal_close"], res["candidates"][0]["prior_high20"])
        sma = rs.run_scan(self.db(stocks), variant="sma20", today=ASOF)
        self.assertEqual([c["symbol"] for c in sma["candidates"]], ["S29", "S28", "S27"])

    def test_insufficient_cross_section(self):
        res = rs.run_scan(self.db(trending(5)), today=ASOF)
        self.assertEqual(res["state"], "INSUFFICIENT_CROSS_SECTION")
        self.assertEqual(res["candidates"], [])

    def test_exclusions_are_counted_by_reason(self):
        stocks = trending(12)
        stocks["LOW"] = ("HOSE", bars_from_closes([100.0] * 21, volume=1_000))             # turnover 1e8 VND
        stocks["GAP"] = ("HOSE", bars_from_closes([100.0] * 21)[:10] + bars_from_closes([100.0] * 21)[11:])
        stocks["JMP"] = ("HOSE", bars_from_closes([100.0] * 10 + [130.0] * 11))            # +30% in one session
        stocks["IDL"] = ("HOSE", bars_from_closes([100.0] * 21)[:-1] + [(DATES[-1], 100, 101, 99, 100, 0)])
        stocks["BAD"] = ("HOSE", bars_from_closes([100.0] * 21)[:-1] + [(DATES[-1], 100, 99, 98, 100, 5)])
        stocks["ETFX1234"] = ("HOSE", bars_from_closes([100.0] * 21))                      # not a 3-char ticker
        res = rs.run_scan(self.db(stocks), today=ASOF)
        self.assertEqual(res["n_eligible"], 12)
        self.assertEqual(dict(res["reasons"]), {"BELOW_LIQUIDITY_GATE": 1, "MISSING_SESSIONS": 1,
                                                "JUMP_BEYOND_BAND": 1, "NO_TRADE_ON_ASOF": 1,
                                                "INCOHERENT_OHLC": 1})
        self.assertEqual(res["n_universe"], 17)  # 12 + 5 three-char tickers; ETFX1234 excluded

    def test_stale_input_flagged(self):
        res = rs.run_scan(self.db(trending(30)), today=ASOF + dt.timedelta(days=15))
        self.assertTrue(res["stale"])
        self.assertIn("STALE_INPUT", rs.render(res))

    def test_too_little_history(self):
        conn = self.db(trending(12))
        conn.execute("delete from daily_bars where d=?", (DATES[0],))
        self.assertEqual(rs.run_scan(conn, today=ASOF)["state"], "BASELINE_UNAVAILABLE")

    def test_asof_filter_excludes_later_sessions(self):
        conn = self.db(trending(30))
        res = rs.run_scan(conn, asof=DATES[-1], today=ASOF)
        self.assertEqual(res["asof"], DATES[-1])


class AgreesWithTheBoard(unittest.TestCase):
    """The board's eligibility and RS20 column (analysis/) must agree with this frozen baseline."""

    def test_same_eligibility_percentiles_and_candidates(self):
        stocks = trending(30)
        jump = [100.0] * 10 + [116.0] * 11                   # +16%: beyond HOSE 7%+2%, inside UPCoM 15%+2%
        stocks.update({"THN": ("HOSE", bars_from_closes([100.0] * 21, volume=10)),
                       "JMP": ("HOSE", bars_from_closes(jump)),
                       "UPC": ("UPCOM", bars_from_closes(jump)),                 # the same move is inside the UPCoM band
                       "GAP": ("HNX", bars_from_closes([100.0] * 21)[1:]),
                       "DWN": ("HNX", bars_from_closes([100 * 0.995 ** k for k in range(21)]))})
        conn = make_db(stocks)
        res = rs.run_scan(conn, "sma20", today=ASOF)
        t = {"near_stop_pct": 0.03, "atr_lo": 0.03, "atr_hi": 0.12, "min_turnover_vnd": rs.MIN_TURNOVER_VND,
             "min_ranked": 30, "pct_min": rs.PERCENTILE_MIN, "breadth_min": 0.5, "sector_min_names": 5, "coverage_min": 0.8, "near_pct_band": 10,
             "max_candidates": 5}
        board = {r["symbol"]: r for r in sn.build(conn, session=DATES[-1], t=t).rows}
        scan = dict(zip(res["ranked"].symbol, res["ranked"].percentile))
        ranked = {s: r["metrics"]["rs20_pct"] for s, r in board.items() if r["metrics"]["rs20_pct"] is not None}
        self.assertEqual(set(ranked), set(scan))
        for s, p in scan.items():
            self.assertAlmostEqual(ranked[s], round(p, 2), places=6, msg=s)
        reasons = Counter(r["metrics"]["rs_reason"] for r in board.values() if r["metrics"]["rs_reason"])
        self.assertEqual(reasons, res["reasons"])
        ok = {s for s, r in board.items() if (r["metrics"]["rs20_pct"] or 0) >= rs.PERCENTILE_MIN and r["criteria"][0]["ok"]}
        picked = {c["symbol"] for c in res["candidates"]}
        self.assertTrue(picked <= ok)
        self.assertEqual(len(picked), min(len(ok), rs.MAX_CANDIDATES))


if __name__ == "__main__":
    unittest.main()
