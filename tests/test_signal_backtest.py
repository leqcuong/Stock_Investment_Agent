"""Tests for the measurement of the price signals (spec v7 S32): nothing is found in noise, a planted edge is found, and the words
on the screen follow the stored figures.

Acceptance A-F24-a, A-F24-b. No network, no real data.
Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_signal_backtest -v
"""
import datetime as dt
import json
import random
import sqlite3
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_backtest import FREE, bars, sessions  # noqa: E402

from ai_stock_scanner.analysis import signals as sg  # noqa: E402
from ai_stock_scanner.alerts import message as mg  # noqa: E402
from ai_stock_scanner.backtest import engine as bt  # noqa: E402
from ai_stock_scanner.backtest import signals as bs  # noqa: E402
from ai_stock_scanner.backtest import stats as st  # noqa: E402
from ai_stock_scanner.config import Sizing  # noqa: E402


def study(seed, push=0.0, fees=FREE, names=40, n=800):
    """Random walks; for ten sessions after a close crosses above its EMA20 the drift is `push` a day."""
    rnd, dates = random.Random(seed), sessions(n, dt.date(2025, 10, 30))
    stocks = {}
    for k in range(names):
        x, ema, left, closes = 20.0, 20.0, 0, []
        for _ in range(n):
            before, was = x, ema
            x *= 1 + max(-0.06, min(0.06, rnd.gauss(push if left else 0, 0.015)))
            ema += (x - ema) * 2 / 21
            left = 11 if before <= was and x > ema else max(0, left - 1)         # entry t+1 to exit t+11
            closes.append(x)
        stocks[f"R{k:02d}"] = bt.Series(bars(dates, closes), "HOSE")
    data = bt.Data(dates, bars(dates, [1000.0] * n), stocks)
    res = bt.Result(dates[30:], {}, {}, {}, {}, {})
    for i in range(30, n):
        gross = [g for s in stocks if (g := bt.trade(data, s, i)["gross"]) is not None]
        res.names[dates[i]] = list(stocks)
        res.benchmark[dates[i]] = {"HOSE": sum(gross) / len(gross)} if gross else {}
    return bs.measure(res, data, fees)


class Measure(unittest.TestCase):
    def test_noise_has_no_repeating_edge(self):                                      # A-F24-a
        found = Counter()
        for seed in range(4):
            s = study(seed)
            self.assertEqual(s["combinations"], 14)
            found.update((code, lv) for code, levels in s["zones"]["development"].items() for lv, r in levels.items() if r["label"] != "UNPROVEN")
        self.assertLessEqual(sum(found.values()), 6, found)                          # 56 labels, about 5 in 100 by luck
        self.assertLess(max(found.values(), default=0), 3, found)

    def test_a_planted_edge_is_found_in_both_directions(self):                       # A-F24-b
        good, bad = (study(5, push)["zones"]["development"]["S_UP"]["L"] for push in (0.004, -0.004))
        self.assertEqual((good["label"], bad["label"]), ("EDGE", "WORSE"))
        self.assertGreater(good["gross"]["mean"], 0.02)
        self.assertEqual(len(good["segments"]), st.SEGMENTS)

    def test_costs_alone_do_not_make_a_signal_worse_than_average(self):
        r = study(5, 0.0, Sizing())["zones"]["development"]["S_UP"]["L"]
        self.assertLess(r["net"]["hi"], 0)
        self.assertEqual(r["label"], "UNPROVEN")

    def test_label_rules(self):
        good, flat, bad = {"n": 200, "lo": 0.01, "hi": 0.02}, {"n": 200, "lo": -0.01, "hi": 0.01}, {"n": 200, "lo": -0.02, "hi": -0.01}
        self.assertEqual(bs.label(good, good, [1, 1, 1, 1, -1, None]), "EDGE")
        self.assertEqual(bs.label(good, good, [1, 1, 1, -1, -1, None]), "UNPROVEN")
        self.assertEqual(bs.label(bad, bad, [-1] * 6), "WORSE")
        self.assertEqual(bs.label(flat, bad, [-1] * 6), "UNPROVEN")
        self.assertEqual(bs.label(bad | {"n": 99}, bad | {"n": 99}, [-1] * 6), "UNPROVEN")


class Words(unittest.TestCase):
    R = {"trades": 3489, "gross": {"n": 700, "mean": -0.0112, "t": -4.3, "lo": -0.016, "hi": -0.006}, "net": {"n": 700, "mean": -0.02, "t": -7, "lo": -0.03, "hi": -0.01},
         "segments": [-0.01] * 6, "label": "WORSE"}

    def test_sentence_and_report(self):
        self.assertEqual(bs.past(self.R), "Quá khứ kém trung bình: 10 phiên sau đó kém trung bình 1,1% trước chi phí (3.489 lần).")
        self.assertIn("chưa phân biệt được với may rủi", bs.past(self.R | {"label": "UNPROVEN"}))
        self.assertIn("Chưa đo", bs.past(None))
        text = "\n".join(bs.render({"version": sg.VERSION, "combinations": 14, "zones": {"development": {"S_LOW": {"L": self.R}}}}))
        self.assertIn("Đo 14 tổ hợp", text)
        self.assertRegex(text, r"Bật từ đáy / Lỏng .*-1,12%.*Kém trung bình")

    def test_the_newest_measured_run_is_read(self):
        c = sqlite3.connect(":memory:")
        self.assertEqual(bs.latest(c), {})
        c.execute("CREATE TABLE backtest_run(backtest_id INTEGER, summary_json TEXT)")
        c.executemany("INSERT INTO backtest_run VALUES(?,?)", [
            (1, json.dumps({"signals": {"version": sg.VERSION, "zones": {"development": {"S_LOW": {"L": self.R}}}}})),
            (2, json.dumps({"signals": {"version": "OLD", "zones": {}}})), (3, json.dumps({"status": None}))])
        self.assertEqual(bs.latest(c)["S_LOW"]["trades"], 3489)

    def test_the_phone_says_it_too(self):
        rows = [{"symbol": "BID", "groups": ["signal"], "metrics": {"signals": [{"code": "S_LOW"}], "value_vnd": 1e11, "turnover20_mean_vnd": 1e11}}]
        b = {"stale": False, "signals": mg.signals_today(rows, set(), {"S_LOW": self.R})}
        self.assertEqual(mg._signals(b)[-1], "• Bật từ đáy (1): BID. Quá khứ: kém trung bình (-1,1% sau 10 phiên)")
        b["signals"] = mg.signals_today(rows, set(), {})
        self.assertEqual(mg._signals(b)[-1], "• Bật từ đáy (1): BID")


if __name__ == "__main__":
    unittest.main()
