"""Tests for scripts/scan/qlib_pipeline.py (synthetic data; no real database, no network).

Run: & "$HOME\\.venv\\Scripts\\python.exe" -m unittest discover -s tests -v
The Qlib round-trip test runs only where pyqlib is installed (the Python 3.10 environment).
"""
import importlib.util
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "scan"))
import qlib_pipeline as qp  # noqa: E402


def bars(symbol, closes, start="2026-01-05", volume=1000, dates=None):
    dates = dates if dates is not None else pd.bdate_range(start, periods=len(closes))
    c = np.asarray(closes, float)
    return pd.DataFrame({"symbol": symbol, "date": dates, "open": c, "high": c * 1.01, "low": c * 0.99,
                         "close": c, "volume": volume})


class Cleaning(unittest.TestCase):
    def test_incoherent_and_zero_volume_dropped_and_counted(self):
        good = bars("AAA", [10, 11, 12, 13])
        bad = good.copy()
        bad.loc[0, "high"] = 5          # high below close
        bad.loc[1, "close"] = -1        # non-positive price
        bad.loc[2, "volume"] = 0        # coherent but no trade
        kept, dropped = qp.clean_bars(bad)
        self.assertEqual(dropped, {"incoherent_ohlc": 2, "zero_volume": 1})
        self.assertEqual(len(kept), 1)


class LoadBars(unittest.TestCase):
    def test_reads_universe_index_and_exchange_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "m.sqlite"
            conn = sqlite3.connect(db)
            conn.executescript("""
                create table meta(key text primary key, value text);
                create table symbols(symbol text primary key, exchange text);
                create table daily_bars(symbol text, d text, batch text, open real, high real, low real,
                                        close real, volume integer, primary key(symbol,d,batch));
                insert into meta values ('daily_batch','b1');
                insert into symbols values ('FPT','HOSE'),('OLD','DELISTED'),('ETFX1234','HOSE'),('VNINDEX','INDEX');""")
            rows = [("FPT", "2026-11-04", "b1", 10, 11, 9, 10, 100), ("FPT", "2026-11-05", "b1", 10, 11, 9, 10, 0),
                    ("OLD", "2026-11-04", "b1", 5, 6, 4, 5, 50), ("ETFX1234", "2026-11-04", "b1", 5, 6, 4, 5, 50),
                    ("VNINDEX", "2026-11-04", "b1", 1700, 1710, 1690, 1700, 1), ("FPT", "2026-11-04", "old", 1, 1, 1, 1, 1)]
            conn.executemany("insert into daily_bars values (?,?,?,?,?,?,?,?)", rows)
            conn.commit()
            conn.close()
            out = qp.load_bars(db)
            self.assertEqual(sorted(out["stocks"].symbol.unique()), ["FPT", "OLD"])   # ETF-like code excluded
            self.assertEqual(len(out["index"]), 1)
            self.assertEqual(out["exchange"], {"FPT": "HOSE", "OLD": "DELISTED"})
            self.assertEqual(out["report"]["zero_volume"], 1)
            self.assertEqual(out["report"]["delisted_symbols"], 1)
            self.assertEqual(out["report"]["batch"], "b1")


class Folds(unittest.TestCase):
    def test_label_windows_never_reach_the_test_block(self):
        plan = qp.purged_folds(1700)
        self.assertEqual(len(plan["folds"]), 4)
        for f in [*plan["folds"], {"fold": "holdout", **plan["holdout"]}]:
            self.assertLess(f["train"][1] - 1 + qp.HORIZON, f["test"][0])

    def test_folds_are_ordered_disjoint_and_exclude_the_holdout(self):
        plan = qp.purged_folds(1700, test_len=126, n_folds=4, holdout_len=252)
        tests = [f["test"] for f in plan["folds"]]
        self.assertEqual(plan["holdout"]["test"], (1448, 1700))
        for (a0, a1), (b0, b1) in zip(tests, tests[1:]):
            self.assertEqual(a1, b0)                      # consecutive, no overlap
        self.assertEqual(tests[-1][1], plan["holdout"]["test"][0])
        self.assertTrue(all(f["test"][1] - f["test"][0] == 126 for f in plan["folds"]))

    def test_expanding_training_window(self):
        ends = [f["train"][1] for f in qp.purged_folds(1700)["folds"]]
        self.assertEqual(ends, sorted(ends))
        self.assertEqual(len(set(ends)), 4)

    def test_too_little_history_fails_loudly(self):
        with self.assertRaises(ValueError):
            qp.purged_folds(600)


class Targets(unittest.TestCase):
    def test_centered_midrank_per_date(self):
        df = pd.DataFrame({"d": ["a"] * 4 + ["b"] * 2, "x": [1.0, 2.0, 3.0, 4.0, 5.0, 5.0]})
        r = qp.centered_midrank(df["x"], df["d"])
        self.assertEqual(r[:4].round(3).tolist(), [-0.375, -0.125, 0.125, 0.375])
        self.assertEqual(r[4:].tolist(), [0.0, 0.0])        # ties share the average rank
        self.assertAlmostEqual(float(r[:4].mean()), 0.0)

    def test_newey_west_known_values(self):
        mean, t = qp.newey_west([1.0, 1.0, 1.0, 1.0], 3)
        self.assertEqual(mean, 1.0)
        self.assertTrue(np.isnan(t))                          # zero variance -> undefined
        mean, t = qp.newey_west([1.0, -1.0] * 20, 0)
        self.assertEqual(mean, 0.0)
        self.assertEqual(t, 0.0)


class Comparison(unittest.TestCase):
    def frame(self, n_dates=6, n_names=30):
        rng = np.random.default_rng(1)
        rows = []
        for d in pd.bdate_range("2026-01-05", periods=n_dates):
            for i in range(n_names):
                ret20 = i / 100.0
                rows.append({"datetime": d, "instrument": f"S{i:02d}", "ret_20": ret20, "ma_20_gap": 0.01 if i != 29 else -0.05,
                             "score": i + rng.normal(0, 0.01), "label": i / 1000.0})
        return pd.DataFrame(rows)

    def test_perfect_score_has_unit_rank_ic_and_beats_universe(self):
        daily = qp.daily_comparison(self.frame(), "score", "label", top_k=5)
        self.assertEqual(len(daily), 6)
        self.assertTrue((daily.model_rank_ic > 0.99).all())
        self.assertTrue((daily.model_topk > daily.universe_mean).all())
        # rule: percentile >= 90 -> top 3 of 30, but S29 fails the trend condition -> 2 names (S28, S27)
        self.assertTrue((daily.rule_names == 3).all() or (daily.rule_names == 2).all())
        self.assertTrue((daily.rule_names == 2).all())

    def test_small_universe_days_are_skipped(self):
        self.assertEqual(len(qp.daily_comparison(self.frame(n_names=5), "score", "label", min_names=10)), 0)

    def test_cost_lowers_picks_only(self):
        daily = qp.daily_comparison(self.frame(), "score", "label", top_k=5)
        free = qp.summarize_comparison(daily, lags=2).set_index("strategy")
        paid = qp.summarize_comparison(daily, lags=2, cost=0.01).set_index("strategy")
        self.assertAlmostEqual(free.loc["model_topk", "mean_label"] - paid.loc["model_topk", "mean_label"], 0.01)
        self.assertEqual(free.loc["model_topk", "universe_mean"], paid.loc["model_topk", "universe_mean"])


class QlibBin(unittest.TestCase):
    def test_bin_layout(self):
        cal = pd.bdate_range("2026-01-05", periods=6)
        a = bars("AAA", [10, 11, 12], dates=cal[1:4])                       # starts at calendar position 1
        b = bars("BBB", [20, 21], dates=pd.DatetimeIndex([cal[0], cal[3]]))  # gap in the middle
        with tempfile.TemporaryDirectory() as tmp:
            q = Path(tmp)
            info = qp.write_qlib_bin([a, b], cal, q)
            self.assertEqual(info, {"instruments": 2, "sessions": 6})
            self.assertEqual((q / "calendars" / "day.txt").read_text().split(), [d.strftime("%Y-%m-%d") for d in cal])
            self.assertEqual((q / "instruments" / "all.txt").read_text().splitlines(),
                             [f"AAA\t{cal[1]:%Y-%m-%d}\t{cal[3]:%Y-%m-%d}", f"BBB\t{cal[0]:%Y-%m-%d}\t{cal[3]:%Y-%m-%d}"])
            arr = np.fromfile(q / "features" / "aaa" / "close.day.bin", dtype="<f")
            self.assertEqual(arr.tolist(), [1.0, 10.0, 11.0, 12.0])         # start index then values
            gap = np.fromfile(q / "features" / "bbb" / "close.day.bin", dtype="<f")
            self.assertEqual(gap[0], 0.0)
            self.assertEqual(gap[1], 20.0)
            self.assertTrue(np.isnan(gap[2:4]).all())
            self.assertEqual(gap[4], 21.0)

    def test_windows_reserved_name_is_prefixed(self):
        cal = pd.bdate_range("2026-01-05", periods=3)
        with tempfile.TemporaryDirectory() as tmp:
            qp.write_qlib_bin([bars("CON", [10, 11, 12], dates=cal)], cal, Path(tmp))
            self.assertTrue((Path(tmp) / "features" / "_qlib_con" / "close.day.bin").is_file())

    @unittest.skipUnless(importlib.util.find_spec("qlib"), "pyqlib not installed in this environment")
    def test_qlib_reads_back_what_we_wrote(self):
        import qlib
        from qlib.data import D
        cal = pd.bdate_range("2026-01-05", periods=30)
        closes = list(np.linspace(10, 20, 30))
        with tempfile.TemporaryDirectory() as tmp:
            qp.write_qlib_bin([bars("AAA", closes, dates=cal), bars("CON", closes, dates=cal)], cal, Path(tmp))
            qlib.init(provider_uri=tmp, region="us", kernels=1)
            df = D.features(["AAA", "CON"], ["$close", "Ref($close, 1)", qp.LABEL_EXPRESSION, qp.FEATURES["ret_5"]],
                            start_time="2026-01-05", end_time=str(cal[-1].date()), freq="day", disk_cache=0)
            aaa = df.xs("AAA", level="instrument")
            np.testing.assert_allclose(aaa.iloc[:, 0].to_numpy(), closes, rtol=1e-5)
            self.assertTrue(np.isnan(aaa.iloc[0, 1]))
            # label for first date = open[t+11] / open[t+1] - 1 using the written bars
            self.assertAlmostEqual(aaa.iloc[0, 2], closes[11] / closes[1] - 1, places=5)
            self.assertAlmostEqual(aaa.iloc[10, 3], closes[10] / closes[5] - 1, places=5)
            self.assertEqual(len(df.xs("CON", level="instrument")), 30)   # reserved name read back correctly


if __name__ == "__main__":
    unittest.main()
