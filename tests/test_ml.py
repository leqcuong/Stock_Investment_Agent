"""Tests for scripts/research/train.py (spec v6 S28): the walk-forward split and, where the research environment exists, a
run on synthetic panels. No network, no real data.

Run with the app environment:  & ".venv\\Scripts\\python.exe" -m unittest tests.test_ml -v
"""
import csv
import importlib.util
import json
import random
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
from test_backtest import FREE, market, sessions  # noqa: E402

from ai_stock_scanner.analysis.features import Day  # noqa: E402
from ai_stock_scanner.backtest import engine as bt  # noqa: E402
from ai_stock_scanner.backtest import ml  # noqa: E402
from ai_stock_scanner.backtest import report as rp  # noqa: E402

SCRIPT = ROOT / "scripts" / "research" / "train.py"
PYTHON = ROOT / ".venv-research" / "Scripts" / "python.exe"
_spec = importlib.util.spec_from_file_location("ml_train", SCRIPT)
tr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tr)


class Split(unittest.TestCase):
    def test_no_training_label_reaches_a_scored_session(self):                 # A-F20-a
        cut = tr.blocks(900, 600)
        self.assertEqual((cut[0], cut[-1][2]), ((589, 600, 663), 900))
        for train_end, start, end in cut:
            tr.check_no_overlap(train_end, start)
        self.assertEqual([k for _, s, e in cut for k in range(s, e)], list(range(600, 900)))      # each session once

    def test_an_overlap_stops_the_program(self):                               # A-F20-a
        with self.assertRaises(tr.Overlap):
            tr.check_no_overlap(590, 600)

    def test_seven_registered_configurations(self):
        self.assertEqual(sorted(tr.CONFIGS), ["lgbm-a100", "lgbm-a200", "lgbm-b100", "lgbm-b200", "ridge-0.1", "ridge-1", "ridge-10"])


@unittest.skipUnless(PYTHON.exists(), "the research environment is not installed")
class Synthetic(unittest.TestCase):
    def train(self, signal):
        """640 sessions of 20 names; the label is `signal` x feature a + noise; feature b is empty for half of the rows."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            rnd, day = random.Random(5), date(2024, 1, 1)
            with open(Path(tmp) / "panel.csv", "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["session", "symbol", "label", "a", "b"])
                for k in range(640):
                    for s in range(20):
                        a = rnd.gauss(0, 1)
                        w.writerow([(day + timedelta(days=k)).isoformat(), f"S{s:02d}", signal * a + rnd.gauss(0, 1), a,
                                    rnd.gauss(0, 1) if s % 2 else ""])
            first = (day + timedelta(days=530)).isoformat()
            r = subprocess.run([str(PYTHON), str(SCRIPT), "--dir", tmp, "--first-test", first,
                                "--dev-end", (day + timedelta(days=639)).isoformat()], capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 0, r.stderr[-800:])
            with open(Path(tmp) / "predictions.csv", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual((len(rows), rows[0]["session"]), (110 * 20, first))
            return json.loads((Path(tmp) / "training.json").read_text(encoding="utf-8"))

    def test_a_planted_signal_is_found_and_the_simple_model_is_kept(self):
        out = self.train(0.5)
        self.assertGreater(out["dev_rank_ic"]["ridge-1"]["mean"], 0.3)
        self.assertTrue(out["chosen"].startswith("ridge"))                    # the signal is linear: trees add nothing

    def test_noise_gives_no_skill(self):
        ic = self.train(0.0)["dev_rank_ic"]
        self.assertTrue(all(abs(v["mean"]) < 4 * v["se"] for v in ic.values()), ic)


class Panel(unittest.TestCase):
    def test_bar_inputs_by_hand(self):                                         # R06 F06, F08, F14, F15, F16
        b = [Day(d, 10.0, 11.0, 9.0, 10.0, 1e6) for d in sessions(252)]
        self.assertEqual(ml.bar_inputs(b[:20]), dict.fromkeys(ml.BARS))
        got = ml.bar_inputs(b[-21:-1] + [Day(b[-1].d, 10.0, 13.0, 10.0, 12.0, 1e6)])
        self.assertAlmostEqual(got["range20"], (19 * 0.2 + 0.3) / 20)
        self.assertAlmostEqual(got["breakout20"], 12 / 11 - 1)                 # today's own high is not the reference
        self.assertEqual((got["pullback20"], got["dist_high252"]), (0.0, None))
        self.assertAlmostEqual(ml.bar_inputs(b)["dist_high252"], 10 / 11 - 1)
        self.assertEqual(ml.bar_inputs(b)["vol20"], 0.0)

    def test_the_panel_knows_nothing_after_the_session(self):
        data = market(n_names=35, n=140, fin=True)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            full, short = Path(tmp) / "full", Path(tmp) / "short"
            n = ml.write_panel(data, full, breadth_min=0.5, min_ranked=30)
            k = 110
            stocks = {s: bt.Series([b for b in x.raw if b.d <= data.dates[k]], x.exchange, x.icb) for s, x in data.stocks.items()}
            ml.write_panel(bt.Data(data.dates[:k + 1], data.index[:k + 1], stocks, data.statements), short, breadth_min=0.5, min_ranked=30)
            rows = {}
            for f in (full, short):
                with open(f / "panel.csv", encoding="utf-8") as fh:
                    rows[f] = [r for r in csv.DictReader(fh) if r["session"] <= data.dates[k]]
            self.assertEqual((n, tuple(rows[full][0])), (120, ml.HEAD))
            self.assertTrue(all(r["label"] == "" for r in rows[short] if r["session"] > data.dates[k - 11]))    # not known yet
            drop = [{a: b for a, b in r.items() if a != "label"} for f in (full, short) for r in rows[f]]
            self.assertEqual(drop[:len(drop) // 2], drop[len(drop) // 2:])
            with open(full / "live.csv", encoding="utf-8") as fh:
                last = [r for r in csv.DictReader(fh) if r["session"] == data.dates[k]]
            ses = bt.session(data, k, breadth_min=0.5, min_ranked=30)
            want = ml.factors.rank(ses.eligible, ses.groups)
            self.assertEqual({r["symbol"]: float(r["score"]) for r in last}, {s: v[0] for s, v in want.items()})


class Judge(unittest.TestCase):
    def test_rank_ic(self):
        up = {f"S{k}": float(k) for k in range(12)}
        self.assertAlmostEqual(ml.rank_ic(up, up), 1.0)
        self.assertAlmostEqual(ml.rank_ic(up, {s: -v for s, v in up.items()}), -1.0)
        self.assertIsNone(ml.rank_ic(up, dict.fromkeys(up, 1.0)))
        self.assertIsNone(ml.rank_ic(up, {"S1": 1.0}))

    def test_a_perfect_model_passes_and_the_report_says_so(self):              # spec v6 6.4 and F20.2
        dates = sessions(840, end=date(2025, 11, 14))
        base = market(n_names=35, n=840)
        shift = dict(zip(base.dates, dates))
        move = lambda bars: [b._replace(d=shift[b.d]) for b in bars]           # noqa: E731
        data = bt.Data(dates, move(base.index), {s: bt.Series(move(x.raw), "HOSE", x.icb) for s, x in base.stocks.items()})
        first = [d for d in dates if d <= "2025-10-30"][-756]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            folder = Path(tmp)
            ml.write_panel(data, folder, breadth_min=0.5, min_ranked=30)
            with open(folder / "panel.csv", encoding="utf-8") as fh, open(folder / "predictions.csv", "w", newline="", encoding="utf-8") as out:
                w = csv.writer(out)
                w.writerow(["session", "symbol", "good", "bad"])
                for r in csv.DictReader(fh):
                    if r["session"] >= first and r["label"]:
                        w.writerow([r["session"], r["symbol"], r["label"], -float(r["label"])])
            got = {}
            for c in ("good", "bad"):
                res, got[c] = ml.judge(data, folder, {"chosen": c, "first_test": first}, FREE, 5, breadth_min=0.5, min_ranked=30)
        self.assertTrue(got["good"]["passed"], got["good"]["verdict"])
        self.assertFalse(got["bad"]["passed"])
        self.assertGreater(got["good"]["rank_ic"]["model"]["mean"], 0.99)
        self.assertIn("KHÔNG ĐẠT, giữ điểm đang dùng", rp.render(rp.build(res, data, FREE, 5, None, got["bad"])))


if __name__ == "__main__":
    unittest.main()
