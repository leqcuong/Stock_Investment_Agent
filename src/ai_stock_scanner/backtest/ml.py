"""The machine-learning trial (spec v6 F20): can a trained model rank names better than the live method?

`write_panel` gives scripts/research/train.py one row per eligible name and session: 13 inputs of R06 (F01-F08, F12, F14-F17),
the sector and the two financial percentiles of the live filter, and the label, the return from the open of t+1 to the open of
t+11 (it is ranked within the session, so the same costs for every name change nothing). `judge` then lets the scores of the
chosen model take the place of the live score and nothing else: exclusions, SMA20, percentile, market gate, fills and costs
stay the ones of the daily run. The model replaces the live score only if it meets spec v6 6.4 against it, with and without
the market gate, and orders the names better: 95% lower bound of the daily Rank IC difference above zero.
"""
from __future__ import annotations

import csv
import json
import math
import statistics
import subprocess
from bisect import bisect_right
from dataclasses import replace
from pathlib import Path

from ai_stock_scanner.analysis import factors
from ai_stock_scanner.analysis.features import RS_SESSIONS, percentiles, sma
from ai_stock_scanner.backtest import stats as st
from ai_stock_scanner.backtest.engine import LIVE_VARIANT, MAIN, Data, Result, run, session, trade
from ai_stock_scanner.config import ROOT

PYTHON = ROOT / ".venv-research" / "Scripts" / "python.exe"
TRAIN = ROOT / "scripts" / "research" / "train.py"
METRICS = ("ret_5", "ret_20", "ret_60", "dist_sma_20", "dist_sma_50", "atr14_pct", "rs20")                # F01-F05, F07, F12
BARS = ("vol20", "range20", "breakout20", "pullback20", "dist_high252")                                  # F06, F08, F14-F16
FILTER = ("n1", "f1", "f2")
HEAD = ("session", "symbol", "label", *METRICS, *BARS, "index_trend", *FILTER)
MIN_NAMES = 10
HIGH_SESSIONS = 252
VARIANTS = {"ml": factors.LIVE} | ({"ml-no-gate": replace(factors.LIVE, gate=False)} if factors.LIVE.gate else {})
BASELINES = {"ml": LIVE_VARIANT, "ml-no-gate": "live-no-gate"}


def bar_inputs(b: list) -> dict:
    """The inputs read from the last bars of one stock (oldest first, the last one is session t)."""
    c = [x.close for x in b]
    out = dict.fromkeys(BARS)
    if len(b) > 20 and all(x.high and x.low for x in b[-21:]):
        out["vol20"] = statistics.stdev(math.log(y / x) for x, y in zip(c[-21:], c[-20:])) * math.sqrt(252)
        out["range20"] = statistics.fmean((y.high - y.low) / x.close for x, y in zip(b[-21:], b[-20:]))
        out["breakout20"] = c[-1] / max(x.high for x in b[-21:-1]) - 1
        out["pullback20"] = c[-1] / max(c[-20:]) - 1
    if len(b) >= HIGH_SESSIONS and all(x.high for x in b[-HIGH_SESSIONS:]):
        out["dist_high252"] = c[-1] / max(x.high for x in b[-HIGH_SESSIONS:]) - 1
    return out


def write_panel(data: Data, folder: Path, *, breadth_min: float, min_ranked: int, progress=None) -> int:
    """panel.csv for the training, live.csv with the live score of the same rows. Returns the number of sessions."""
    folder.mkdir(parents=True, exist_ok=True)
    closes = [b.close for b in data.index]
    n = 0
    with open(folder / "panel.csv", "w", newline="", encoding="utf-8") as p, open(folder / "live.csv", "w", newline="", encoding="utf-8") as q:
        panel, live = csv.writer(p), csv.writer(q)
        panel.writerow(HEAD)
        live.writerow(("session", "symbol", "score"))
        for i in range(RS_SESSIONS - 1, len(data.dates)):
            ses = session(data, i, breadth_min=breadth_min, min_ranked=min_ranked)
            if not ses.groups:
                continue
            n += 1
            mean50 = sma(closes[:i + 1], 50)
            trend = closes[i] / mean50 - 1 if mean50 else None
            parts = factors.factor_percentiles(ses.eligible, {s: data.facts(s, ses.asof) for s in ses.eligible})
            ranked = factors.rank(ses.eligible, ses.groups)
            for s, m in sorted(ses.eligible.items()):
                px, days = data.stocks[s].px, data.stocks[s].px_d
                k = bisect_right(days, ses.asof)
                extra = bar_inputs(px[max(0, k - HIGH_SESSIONS):k])
                row = [trade(data, s, i)["gross"], *(m[x] for x in METRICS), *(extra[x] for x in BARS), trend, *(parts[x].get(s) for x in FILTER)]
                panel.writerow([ses.asof, s, *("" if x is None else f"{x:.8g}" for x in row)])
                live.writerow([ses.asof, s, ranked[s][0]])
            if progress and n % 100 == 0:
                progress(n, len(data.dates))
    return n


def train(folder: Path, first_test: str) -> dict:
    """Run the training program in its own environment; its choice and figures."""
    subprocess.run([str(PYTHON), "-X", "utf8", str(TRAIN), "--dir", str(folder), "--first-test", first_test, "--dev-end", st.DEV_END],
                   cwd=str(ROOT), check=True)
    return json.loads((folder / "training.json").read_text(encoding="utf-8"))


def _column(path: Path, name: str) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r[name]:
                out.setdefault(r["session"], {})[r["symbol"]] = float(r[name])
    return out


def rank_ic(score: dict[str, float], label: dict[str, float]) -> float | None:
    """Spearman correlation over the names with both values; None with fewer than MIN_NAMES or no spread."""
    names = sorted(set(score) & set(label))
    if len(names) < MIN_NAMES:
        return None
    a, b = (percentiles({s: x[s] for s in names}) for x in (score, label))
    a, b = [a[s] for s in names], [b[s] for s in names]
    return statistics.correlation(a, b) if len(set(a)) > 1 and len(set(b)) > 1 else None


def judge(data: Data, folder: Path, info: dict, fees, max_plans: int, *, breadth_min: float, min_ranked: int, progress=None) -> tuple[Result, dict]:
    """(result, conclusion): the chosen model against the live score, on the sessions the training scored."""
    score = _column(folder / "predictions.csv", info["chosen"])
    live, label = _column(folder / "live.csv", "score"), _column(folder / "panel.csv", "label")
    base = {BASELINES[v]: r for v, r in VARIANTS.items()}
    res = run(data, {"rs20": MAIN["rs20"]} | base | VARIANTS, first=info["first_test"], last=data.dates[-1], breadth_min=breadth_min, min_ranked=min_ranked,
              max_plans=max_plans, scores=dict.fromkeys(VARIANTS, score), progress=progress)
    days = [d for s in st.segments(res.dates) for d in s]
    pairs = [(a, b) for d in days if (a := rank_ic(score.get(d, {}), label.get(d, {}))) is not None
             and (b := rank_ic(live.get(d, {}), label.get(d, {}))) is not None]
    ic = {"model": st.newey_west([a for a, _ in pairs]), "live": st.newey_west([b for _, b in pairs]),
          "difference": st.newey_west([a - b for a, b in pairs])}
    v = st.verdict(res, fees, max_plans, tuple((m, BASELINES[m]) for m in VARIANTS))
    return res, {"chosen": info["chosen"], "training": info, "rank_ic": ic, "verdict": v,
                 "passed": v["passed"] and (ic["difference"]["lo"] or 0) > 0}
