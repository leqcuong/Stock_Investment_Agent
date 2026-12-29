"""Walk-forward training of the seven registered models (spec v6 F20, R08 4.5). Runs in .venv-research (numpy, lightgbm).

`ai-scanner backtest ml` does the three steps: it writes data/research/panel.csv, runs this program, which writes predictions.csv
and training.json next to it, and judges the chosen model with the rules of spec v6 6.4 (src/ai_stock_scanner/backtest/ml.py).

Every session from FIRST_TEST on is scored by a model that never saw a label reaching into it: training uses the sessions whose
label window (open t+1 to open t+11) ended before the block of 63 sessions being scored. The configurations are the seven
registered ones; nothing is tuned here. The choice uses the development sessions only: the ridge with the best mean daily
Rank IC, or a LightGBM only when it beats that ridge with a 95% lower bound above zero.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

HORIZON = 11                   # the label of session t is known at the open of t + 11
REFIT = 63
MIN_TRAIN = 504                # sessions (ADR-007)
MIN_NAMES = 10                 # a day with fewer resolved labels is not used
SEED = 20261228
KEYS = ("session", "symbol", "label")
LGB = {"objective": "regression", "learning_rate": 0.03, "lambda_l2": 10.0, "max_bin": 63, "feature_fraction": 1.0,
       "bagging_fraction": 1.0, "bagging_freq": 0, "use_missing": True, "zero_as_missing": False, "deterministic": True,
       "force_row_wise": True, "num_threads": 4, "seed": SEED, "verbosity": -1}
CONFIGS = {**{f"ridge-{x:g}": {"kind": "ridge", "lambda": x} for x in (0.1, 1.0, 10.0)},
           **{f"lgbm-{p}{n}": {"kind": "lgbm", "rounds": n, "num_leaves": leaves, "max_depth": depth, "min_data_in_leaf": least}
              for p, leaves, depth, least in (("a", 7, 3, 1000), ("b", 15, 4, 2000)) for n in (100, 200)}}


class Overlap(RuntimeError):
    pass


def blocks(n_sessions: int, first_test: int, refit: int = REFIT, horizon: int = HORIZON) -> list[tuple[int, int, int]]:
    """(train_end, test_start, test_end) by session index: train on [0, train_end), score [test_start, test_end)."""
    return [(s - horizon, s, min(s + refit, n_sessions)) for s in range(first_test, n_sessions, refit)]


def check_no_overlap(train_end: int, test_start: int, horizon: int = HORIZON) -> None:
    """The last training label must be known before the first scored session (A-F20-a)."""
    if train_end - 1 + horizon >= test_start:
        raise Overlap(f"training label of session {train_end - 1} ends at {train_end - 1 + horizon}, inside the block from {test_start}")


def read_panel(path: Path):
    import numpy as np
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.reader(fh)
        head = next(rd)
        if tuple(head[:3]) != KEYS:
            raise SystemExit(f"{path}: the first columns must be {KEYS}")
        rows = list(rd)
    day = [r[0] for r in rows]
    if day != sorted(day):
        raise SystemExit(f"{path}: rows must be sorted by session")
    x = np.array([[float(v) if v else math.nan for v in r[3:]] for r in rows])
    y = np.array([float(r[2]) if r[2] else math.nan for r in rows])
    return head[3:], day, [r[1] for r in rows], x, y


def midrank(v):
    """Average rank scaled to (-1, 1): 2 (rank - 0.5) / m - 1."""
    import numpy as np
    _, inv, cnt = np.unique(v, return_inverse=True, return_counts=True)
    upto = np.cumsum(cnt)
    return 2 * ((upto - cnt / 2)[inv]) / len(v) - 1


def newey_west(xs, lags: int = HORIZON - 1) -> tuple[float, float]:
    """(mean, standard error)."""
    import numpy as np
    e = xs - xs.mean()
    var = e @ e / len(e)
    for k in range(1, min(lags, len(e) - 1) + 1):
        var += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / len(e)
    return float(xs.mean()), math.sqrt(max(var, 0.0) / len(e))


def fit_ridge(x, z, w, lam):
    """Minimises weighted mean squared error + lambda |b|^2 on standardised inputs; the intercept is not penalised."""
    import numpy as np
    seen = ~np.isnan(x).all(axis=0)
    med = np.zeros(x.shape[1])
    med[seen] = np.nanmedian(x[:, seen], axis=0)
    xi = np.where(np.isnan(x), med, x)
    mu, sd = xi.mean(axis=0), xi.std(axis=0)
    on = seen & (sd > 0)
    q = (xi[:, on] - mu[on]) / sd[on]
    p = w / w.sum()
    qm, zm = p @ q, p @ z
    b = np.linalg.solve((q - qm).T @ ((q - qm) * p[:, None]) + lam * np.eye(on.sum()), (q - qm).T @ (p * (z - zm)))
    return lambda new: (np.where(np.isnan(new), med, new)[:, on] - mu[on]) / sd[on] @ b


def fit_lgbm(x, z, w, cfg):
    import lightgbm
    params = LGB | {k: cfg[k] for k in ("num_leaves", "max_depth", "min_data_in_leaf")}
    model = lightgbm.train(params, lightgbm.Dataset(x, z, weight=w), num_boost_round=cfg["rounds"])
    return model.predict


def main(argv=None) -> int:
    import numpy as np
    root = Path(__file__).resolve().parents[2] / "data" / "research"
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", type=Path, default=root)
    ap.add_argument("--first-test", required=True, help="first scored session (YYYY-MM-DD)")
    ap.add_argument("--dev-end", required=True, help="last session the choice may use")
    args = ap.parse_args(argv)
    names, day, symbol, x, y = read_panel(args.dir / "panel.csv")
    sessions = sorted(set(day))
    index = {d: k for k, d in enumerate(sessions)}
    at = np.array([index[d] for d in day])
    z, w = np.full(len(y), math.nan), np.zeros(len(y))
    for k in range(len(sessions)):
        rows = np.flatnonzero((at == k) & ~np.isnan(y))
        if len(rows) >= MIN_NAMES:
            z[rows], w[rows] = midrank(y[rows]), 1 / len(rows)
    first = next((k for k, d in enumerate(sessions) if d >= args.first_test), len(sessions))
    if first - HORIZON < MIN_TRAIN:
        raise SystemExit(f"only {first - HORIZON} training sessions before {args.first_test}; {MIN_TRAIN} are needed")
    pred = {c: np.full(len(y), math.nan) for c in CONFIGS}
    for train_end, start, end in blocks(len(sessions), first):
        check_no_overlap(train_end, start)
        tr, te = np.flatnonzero((at < train_end) & ~np.isnan(z)), np.flatnonzero((at >= start) & (at < end))
        wt = w[tr] / w[tr].mean()
        for c, cfg in CONFIGS.items():
            f = fit_ridge(x[tr], z[tr], wt, cfg["lambda"]) if cfg["kind"] == "ridge" else fit_lgbm(x[tr], z[tr], wt, cfg)
            pred[c][te] = f(x[te])
        print(f"  scored {sessions[start]}..{sessions[end - 1]} with {train_end} training sessions", file=sys.stderr)

    # Rank IC per development session; the label window must end inside the development period too
    dev_last = max((k for k, d in enumerate(sessions) if d <= args.dev_end), default=-1) - HORIZON
    ic: dict[str, list[float]] = {c: [] for c in CONFIGS}
    for k in range(first, dev_last + 1):
        rows = np.flatnonzero((at == k) & ~np.isnan(z))
        if len(rows) >= MIN_NAMES:
            for c in CONFIGS:
                p = midrank(pred[c][rows])
                ic[c].append(float(np.corrcoef(p, z[rows])[0, 1]) if p.std() > 0 else 0.0)
    ic = {c: np.array(v) for c, v in ic.items()}
    ridge = max((c for c in CONFIGS if CONFIGS[c]["kind"] == "ridge"), key=lambda c: ic[c].mean())
    tree = max((c for c in CONFIGS if CONFIGS[c]["kind"] == "lgbm"), key=lambda c: ic[c].mean())
    gain, se = newey_west(ic[tree] - ic[ridge])
    chosen = tree if gain - 1.96 * se > 0 else ridge
    with open(args.dir / "predictions.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["session", "symbol", *CONFIGS])
        for i in np.flatnonzero(at >= first):
            wr.writerow([day[i], symbol[i], *(f"{pred[c][i]:.8f}" for c in CONFIGS)])
    out = {"chosen": chosen, "features": names, "configs": CONFIGS, "first_test": sessions[first], "dev_end": args.dev_end, "seed": SEED,
           "lgbm_minus_ridge": {"pair": [tree, ridge], "mean": gain, "lo": gain - 1.96 * se, "hi": gain + 1.96 * se},
           "dev_rank_ic": {c: dict(zip(("mean", "se"), newey_west(v))) | {"sessions": len(v)} for c, v in ic.items()}}
    (args.dir / "training.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({"chosen": chosen, "sessions": len(sessions) - first}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
