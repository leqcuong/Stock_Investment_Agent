"""Tests for analysis/features.py and analysis/market.py: values checked against hand computations (S6).

Synthetic data only. Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_features -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_stock_scanner.analysis import features as f  # noqa: E402
from ai_stock_scanner.analysis import market as mk  # noqa: E402
from ai_stock_scanner.holdings import monitor as mon  # noqa: E402

DATES = [f"2026-11-{d:02d}" for d in range(1, 22)]            # 21 labels; weekdays do not matter here


def day(d, c, v=1_000_000, o=None, h=None, lo=None):
    o = c if o is None else o
    return f.Day(d, o, max(o, c) * 1.01 if h is None else h, min(o, c) * 0.99 if lo is None else lo, c, v)


def days(closes, v=1_000_000, start=0):
    return [day(f"2026-{1 + (i + start) // 28:02d}-{1 + (i + start) % 28:02d}", c, v) for i, c in enumerate(closes)]


class Series(unittest.TestCase):
    def test_sma_and_change(self):
        self.assertEqual(f.sma([1, 2, 3, 4], 2), 3.5)
        self.assertIsNone(f.sma([1, 2], 3))
        self.assertAlmostEqual(f.change([10, 11, 12], 2), 0.2)
        self.assertIsNone(f.change([10, 11], 2))
        self.assertEqual(f.sma_series([1, 2, 3, 4], 2), [None, 1.5, 2.5, 3.5])

    def test_ema_is_seeded_with_the_sma(self):
        e = f.ema_series([1, 2, 3, 4, 5], 3)
        self.assertEqual(e[:2], [None, None])
        self.assertAlmostEqual(e[2], 2.0)                     # SMA of 1, 2, 3
        self.assertAlmostEqual(e[3], 4 * 0.5 + 2.0 * 0.5)     # k = 2 / (3 + 1)
        self.assertEqual(f.ema_series([None, None, 1, 1, 1], 3), [None, None, None, None, 1.0])

    def test_wilder_rsi_by_hand(self):
        r = f.rsi_series([1, 2, 1, 2], 2)
        self.assertEqual(r[:2], [None, None])
        self.assertAlmostEqual(r[2], 50.0)                    # avg up 0.5, avg down 0.5
        self.assertAlmostEqual(r[3], 75.0)                    # up (0.5+1)/2 = 0.75, down 0.25 -> RS 3
        self.assertEqual(f.rsi_series(list(range(1, 20)), 14)[-1], 100.0)
        self.assertEqual(f.rsi_series(list(range(20, 1, -1)), 14)[-1], 0.0)

    def test_macd_needs_slow_plus_signal_minus_one_closes(self):
        line, sig, hist = f.macd_series([10.0] * 33)
        self.assertIsNone(hist[-1])
        line, sig, hist = f.macd_series([10.0] * 34)
        self.assertEqual((line[-1], sig[-1], hist[-1]), (0.0, 0.0, 0.0))
        line, sig, hist = f.macd_series([10 + i * 0.1 for i in range(60)])
        self.assertGreater(line[-1], 0)                       # rising prices: fast EMA above slow EMA

    def test_one_atr_for_the_whole_app(self):
        self.assertIs(mon.atr, f.atr)
        bars = days([10.0] * 15)                              # high-low = 10 x 0.02 each day, no gaps
        self.assertAlmostEqual(f.atr(bars, 14), 0.2)
        self.assertIsNone(f.atr(bars[:14], 14))

    def test_percentile_midrank_with_ties(self):
        p = f.percentiles({"a": 1.0, "b": 2.0, "c": 2.0, "d": 3.0})
        self.assertEqual(p, {"a": 12.5, "b": 50.0, "c": 50.0, "d": 87.5})


class Eligibility(unittest.TestCase):
    def setUp(self):
        self.ok = [day(d, 100 + i) for i, d in enumerate(DATES)]

    def test_eligible_returns_the_20_session_return(self):
        reason, r20 = f.rs_eligibility(self.ok, DATES, "HOSE")
        self.assertIsNone(reason)
        self.assertAlmostEqual(r20, 120 / 100 - 1)

    def test_reasons_in_the_order_of_the_baseline_scan(self):
        self.assertEqual(f.rs_eligibility(self.ok[1:], DATES, "HOSE")[0], "MISSING_SESSIONS")
        bad = list(self.ok)
        bad[5] = day(DATES[5], 105, h=100)                     # high below the close
        self.assertEqual(f.rs_eligibility(bad, DATES, "HOSE")[0], "INCOHERENT_OHLC")
        jump = list(self.ok)
        jump[10] = day(DATES[10], 130)                         # +18% on HOSE (band 7% + 2%)
        self.assertEqual(f.rs_eligibility(jump, DATES, "HOSE")[0], "JUMP_BEYOND_BAND")
        self.assertIsNone(f.rs_eligibility(jump[:10] + [day(DATES[10], 118)] + [day(d, 118 + i) for i, d in enumerate(DATES[11:])],
                                           DATES, "UPCOM")[0])          # the same +18% is inside the UPCoM band
        idle = self.ok[:-1] + [day(DATES[-1], 120, v=0)]
        self.assertEqual(f.rs_eligibility(idle, DATES, "HOSE")[0], "NO_TRADE_ON_ASOF")
        thin = [day(d, 100 + i, v=1000) for i, d in enumerate(DATES)]
        self.assertEqual(f.rs_eligibility(thin, DATES, "HOSE")[0], "BELOW_LIQUIDITY_GATE")

    def test_extra_days_outside_the_index_sessions_are_ignored(self):
        extra = self.ok[:3] + [day("2026-11-01x", 50)] + self.ok[3:]
        self.assertIsNone(f.rs_eligibility(extra, DATES, "HOSE")[0])


class StockFeatures(unittest.TestCase):
    def test_full_history(self):
        closes = [20 + 0.05 * i for i in range(250)]
        m, missing = f.stock_features(days(closes), "HOSE")
        self.assertEqual(missing, {})
        self.assertAlmostEqual(m["sma_20"], round(sum(closes[-20:]) / 20, 4))
        self.assertAlmostEqual(m["ret_5"], round(closes[-1] / closes[-6] - 1, 6))
        self.assertAlmostEqual(m["dist_sma_20"], round(closes[-1] / (sum(closes[-20:]) / 20) - 1, 6))
        self.assertEqual(m["turnover20_vnd"], round((closes[-11] + closes[-10]) / 2 * 1_000_000 * 1000))   # median of 20
        self.assertEqual(m["vol_ratio"], 1.0)
        self.assertEqual(m["rsi14"], 100.0)
        self.assertGreater(m["macd"], 0)
        close_vnd = closes[-1] * 1000                           # 32,450 VND on HOSE: 7% band, tick 50
        self.assertEqual((m["floor_vnd"], m["ceiling_vnd"]), (30_200, 34_700))
        self.assertLess(m["floor_vnd"], close_vnd)
        self.assertFalse(m["at_ceiling"])

    def test_short_history_says_why(self):
        m, missing = f.stock_features(days([10.0] * 30), "HNX")
        self.assertIsNone(m["sma_200"])
        self.assertEqual(missing["sma_200"], "INSUFFICIENT_HISTORY")
        self.assertEqual(missing["ret_60"], "INSUFFICIENT_HISTORY")
        self.assertNotIn("sma_20", missing)
        m, missing = f.stock_features([], "HOSE")
        self.assertEqual(missing, {"close": "NO_BARS"})

    def test_close_at_the_ceiling(self):
        m, _ = f.stock_features(days([10.0, 10.7]), "HOSE")
        self.assertTrue(m["at_ceiling"])
        self.assertFalse(m["at_floor"])


class Market(unittest.TestCase):
    def vn(self, closes):
        return days(closes)

    def test_state(self):
        up = self.vn([100 + i for i in range(60)])
        down = self.vn([200 - i for i in range(60)])
        wide = [{"close": 11, "sma_20": 10}] * 6 + [{"close": 9, "sma_20": 10}] * 4
        narrow = [{"close": 11, "sma_20": 10}] * 4 + [{"close": 9, "sma_20": 10}] * 6
        self.assertEqual(mk.market_state(up, wide, 0.5)["state"], "STRONGER")
        self.assertEqual(mk.market_state(down, narrow, 0.5)["state"], "WEAKER")
        self.assertEqual(mk.market_state(up, narrow, 0.5)["state"], "MIXED")
        self.assertEqual(mk.market_state(up[:49], wide, 0.5)["state"], "UNKNOWN")      # no SMA50 yet
        s = mk.market_state(up, wide, 0.5)
        self.assertEqual((s["breadth"], s["breadth_names"], s["vnindex_above_sma50"]), (0.6, 10, True))

    def test_sectors(self):
        names = [{"icb": "8300", "rs20": i / 100} for i in range(5)] + [{"icb": "2700", "rs20": 0.5}] * 4 + [{"icb": None, "rs20": 0.1}] * 2
        out = {r["icb"]: r for r in mk.sectors(names, 5)}
        self.assertEqual(out["8300"]["median_rs20"], 0.02)
        self.assertEqual((out["2700"]["status"], out["2700"]["median_rs20"]), ("TOO_FEW_NAMES", None))      # A-F4-a
        self.assertEqual(out[mk.UNCLASSIFIED]["status"], "UNCLASSIFIED")
        self.assertEqual(sum(r["names"] for r in out.values()), len(names))                             # A-F4-b

    def test_index_strip(self):
        strip = mk.index_strip({"VNINDEX": self.vn([100, 101])})
        self.assertEqual([x["symbol"] for x in strip], list(mk.INDEX_STRIP))
        self.assertEqual((strip[0]["close"], strip[0]["chg_1d"]), (101, 0.01))
        self.assertIsNone(strip[1]["close"])


if __name__ == "__main__":
    unittest.main()
