"""Helpers for notebooks/qlib_local_scanner.ipynb: local SQLite -> Qlib -> purged walk-forward evaluation.

Research-only. Prices are provider-adjusted (thousand VND) and unverified; nothing here is advice or an order.
Qlib itself is imported only inside the notebook / `write_qlib_bin` (needs Python 3.8-3.12 and pyqlib==0.9.7).
This module needs only numpy, pandas and the standard library, so its tests also run on Python 3.13.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

ORDINARY_TICKER = re.compile(r"^[A-Z0-9]{3}$")   # Inferred heuristic: excludes ETF/CW/fund codes
STOCK_EXCHANGES = ("HOSE", "HNX", "UPCOM", "DELISTED")
INDEX_SYMBOL = "VNINDEX"
BAR_FIELDS = ["open", "high", "low", "close", "volume"]
WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL"}   # 3-character names Windows cannot use as folder names

# R08 label v1: decision after session t, buy at open t+1, exit at the open 10 sessions later (t+11).
ENTRY_OFFSET = 1
HORIZON = 11            # label window = sessions t+1 .. t+11; a training row's label ends at index t+11

# Qlib expressions: every feature uses information available by the close of session t.
FEATURES = {
    "ret_1": "$close / Ref($close, 1) - 1",
    "ret_5": "$close / Ref($close, 5) - 1",
    "ret_10": "$close / Ref($close, 10) - 1",
    "ret_20": "$close / Ref($close, 20) - 1",
    "ret_60": "$close / Ref($close, 60) - 1",
    "ma_5_gap": "$close / Mean($close, 5) - 1",
    "ma_20_gap": "$close / Mean($close, 20) - 1",
    "ma_60_gap": "$close / Mean($close, 60) - 1",
    "ma_cross": "Mean($close, 5) / Mean($close, 20) - 1",
    "vol_20": "Std($close / Ref($close, 1) - 1, 20)",
    "natr_14": "Mean(Greater(Greater($high - $low, Abs($high - Ref($close, 1))), Abs($low - Ref($close, 1))), 14) / $close",
    "vol_ratio_20": "$volume / (Mean($volume, 20) + 1) - 1",
    "gap_1": "$open / Ref($close, 1) - 1",
    "intraday_1": "$close / $open - 1",
    "gap_mean_5": "Mean($open / Ref($close, 1) - 1, 5)",
    "intraday_mean_5": "Mean($close / $open - 1, 5)",
    "day_range": "($high - $low) / $close",
    "breakout_20": "$close / Max(Ref($high, 1), 20) - 1",
    "pullback_high_20": "$close / Max($close, 20) - 1",
    "range_pos_20": "($close - Min($low, 20)) / (Max($high, 20) - Min($low, 20) + 1e-6)",
    "log_turnover_20": "Log(Med($close * $volume, 20) + 1)",
}
# Gate column (not a model feature): median 20-session turnover in thousand VND x shares. 1e7 == 10 bn VND.
GATE_EXPRESSION = "Med($close * $volume, 20)"
LABEL_EXPRESSION = f"Ref($open, -{HORIZON}) / Ref($open, -{ENTRY_OFFSET}) - 1"


# ------------------------------------------------------------------ database
def clean_bars(bars: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Drop incoherent and zero-volume bars; return (kept, counts of dropped rows by reason)."""
    px = bars[["open", "high", "low", "close"]]
    coherent = (
        bars[BAR_FIELDS].notna().all(axis=1) & (px > 0).all(axis=1)
        & (bars["high"] >= px.max(axis=1)) & (bars["low"] <= px.min(axis=1)) & (bars["volume"] >= 0))
    zero_volume = coherent & (bars["volume"] == 0)
    kept = bars[coherent & ~zero_volume].copy()
    return kept, {"incoherent_ohlc": int((~coherent).sum()), "zero_volume": int(zero_volume.sum())}


def load_bars(db_path: Path) -> dict:
    """Read the daily database read-only. Returns stocks, index bars, exchange map and a cleaning report."""
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        batch = conn.execute("select value from meta where key='daily_batch'").fetchone()[0]
        symbols = pd.read_sql_query("select symbol, exchange from symbols", conn)
        raw = pd.read_sql_query(
            "select symbol, d as date, open, high, low, close, volume from daily_bars where batch=?",
            conn, params=[batch])
    finally:
        conn.close()
    universe = symbols[symbols.exchange.isin(STOCK_EXCHANGES) & symbols.symbol.map(lambda s: bool(ORDINARY_TICKER.match(s)))]
    stocks_raw = raw[raw.symbol.isin(universe.symbol)]
    stocks, dropped = clean_bars(stocks_raw)
    index_bars = raw[raw.symbol == INDEX_SYMBOL].copy()
    for frame in (stocks, index_bars):
        frame["date"] = pd.to_datetime(frame["date"])
    stocks = stocks.sort_values(["symbol", "date"]).reset_index(drop=True)
    index_bars = index_bars.sort_values("date").reset_index(drop=True)
    report = {"batch": batch, "symbols_in_universe": len(universe), "rows_in": len(stocks_raw),
              "rows_kept": len(stocks), "symbols_kept": stocks.symbol.nunique(), **dropped,
              "date_min": str(stocks.date.min().date()), "date_max": str(stocks.date.max().date()),
              "delisted_symbols": int((universe.exchange == "DELISTED").sum())}
    return {"stocks": stocks, "index": index_bars, "exchange": dict(zip(universe.symbol, universe.exchange)),
            "report": report}


# ------------------------------------------------------------------ Qlib data layout
def _fname(symbol: str) -> str:
    try:
        from qlib.utils import code_to_fname
        return code_to_fname(symbol).lower()
    except ImportError:
        return ("_qlib_" + symbol if symbol.upper() in WINDOWS_RESERVED else symbol).lower()


def write_qlib_bin(frames: list[pd.DataFrame], calendar: pd.DatetimeIndex, qlib_dir: Path) -> dict:
    """Write Qlib's day-frequency layout: calendars/day.txt, instruments/all.txt, features/<sym>/<field>.day.bin.

    Each .bin is float32: first value = calendar position of the symbol's first bar, then one value per
    session up to its last bar (NaN where a session has no bar). Bars outside `calendar` are ignored.
    """
    (qlib_dir / "calendars").mkdir(parents=True, exist_ok=True)
    (qlib_dir / "instruments").mkdir(parents=True, exist_ok=True)
    (qlib_dir / "calendars" / "day.txt").write_text("\n".join(d.strftime("%Y-%m-%d") for d in calendar) + "\n")
    lines, n = [], 0
    for frame in frames:
        for symbol, g in frame.groupby("symbol"):
            pos = calendar.get_indexer(g["date"])
            keep = pos >= 0
            if not keep.any():
                continue
            g, pos = g[keep], pos[keep]
            first, last = int(pos.min()), int(pos.max())
            folder = qlib_dir / "features" / _fname(symbol)
            folder.mkdir(parents=True, exist_ok=True)
            for field in BAR_FIELDS:
                values = np.full(last - first + 1, np.nan, dtype="<f")
                values[pos - first] = g[field].to_numpy(dtype="<f")
                np.hstack([np.array([first], dtype="<f"), values]).astype("<f").tofile(folder / f"{field}.day.bin")
            lines.append(f"{symbol}\t{calendar[first].strftime('%Y-%m-%d')}\t{calendar[last].strftime('%Y-%m-%d')}")
            n += 1
    (qlib_dir / "instruments" / "all.txt").write_text("\n".join(sorted(lines)) + "\n")
    return {"instruments": n, "sessions": len(calendar)}


# ------------------------------------------------------------------ purged walk-forward folds
def purged_folds(n_dates: int, horizon: int = HORIZON, test_len: int = 126, n_folds: int = 4,
                 holdout_len: int = 252, min_train: int = 250) -> dict:
    """Whole-date walk-forward folds with purging by label end (ADR-002).

    Decision-session index i has its label window end at i + horizon. A fold trains on sessions
    [0, train_end) with train_end = test_start - horizon, so max(label_end[train]) < test_start.
    The sealed holdout is the last `holdout_len` sessions and is excluded from every dev fold.
    """
    holdout_start = n_dates - holdout_len
    folds = []
    for k in range(n_folds):
        test_end = holdout_start - (n_folds - 1 - k) * test_len
        test_start = test_end - test_len
        train_end = test_start - horizon
        if train_end < min_train:
            raise ValueError(f"fold {k}: only {train_end} training sessions; reduce n_folds/test_len/holdout_len")
        folds.append({"fold": k + 1, "train": (0, train_end), "test": (test_start, test_end)})
    holdout = {"train": (0, holdout_start - horizon), "test": (holdout_start, n_dates)}
    for f in [*folds, {"fold": "holdout", **holdout}]:
        assert (f["train"][1] - 1) + horizon < f["test"][0], "label window of a training row overlaps the test block"
    return {"folds": folds, "holdout": holdout}


# ------------------------------------------------------------------ targets and metrics
def centered_midrank(values: pd.Series, groups: pd.Series) -> pd.Series:
    """Per-group average rank scaled to (-0.5, 0.5): (rank - 0.5) / n - 0.5, ties share their average."""
    rank = values.groupby(groups).rank(method="average")
    size = values.groupby(groups).transform("count")
    return (rank - 0.5) / size - 0.5


def newey_west(x, lags: int) -> tuple[float, float]:
    """Mean and Newey-West t-statistic of a (daily) series; overlapping labels make a plain t-test too generous."""
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 3:
        return float("nan"), float("nan")
    mean = x.mean()
    e = x - mean
    var = e @ e / n
    for k in range(1, lags + 1):
        var += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    return float(mean), float(mean / np.sqrt(var / n)) if var > 0 else float("nan")


def _spearman(a: pd.Series, b: pd.Series) -> float:
    """Spearman correlation as Pearson on average ranks (no scipy needed)."""
    return float(a.rank(method="average").corr(b.rank(method="average")))


def daily_comparison(frame: pd.DataFrame, score_col: str, label_col: str = "label", top_k: int = 5,
                     min_names: int = 10) -> pd.DataFrame:
    """Per decision date: Rank IC and top-K mean label for the model, momentum-only and the RS20+SMA20 rule.

    `frame` needs columns datetime, label_col, score_col, ret_20 and ma_20_gap. Rule = percentile >= 90 on
    ret_20 and close above SMA20 (ma_20_gap > 0), at most top_k names (R06-RS20-SMA20-v1 selection).
    """
    rows = []
    for date, day in frame.groupby("datetime", sort=True):
        if len(day) < min_names:
            continue
        k = min(top_k, len(day))
        pct = (day["ret_20"].rank(method="average") - 0.5) * 100.0 / len(day)
        rule = day[(pct >= 90) & (day["ma_20_gap"] > 0)].nlargest(k, "ret_20")
        rows.append({
            "datetime": date, "names": len(day), "universe_mean": day[label_col].mean(),
            "model_topk": day.nlargest(k, score_col)[label_col].mean(),
            "momentum_topk": day.nlargest(k, "ret_20")[label_col].mean(),
            "rule_topk": rule[label_col].mean() if len(rule) else np.nan, "rule_names": len(rule),
            "model_rank_ic": _spearman(day[score_col], day[label_col]),
            "momentum_rank_ic": _spearman(day["ret_20"], day[label_col])})
    return pd.DataFrame(rows)


def summarize_comparison(daily: pd.DataFrame, lags: int = HORIZON - ENTRY_OFFSET, cost: float = 0.0) -> pd.DataFrame:
    """Mean label per strategy, excess over the equal-weight universe and its Newey-West t-statistic.

    `cost` is a round-trip cost proxy subtracted from every strategy pick (not from the universe mean)."""
    out = []
    for name in ["model_topk", "momentum_topk", "rule_topk"]:
        picks = daily[name] - cost
        mean_excess, t_stat = newey_west(picks - daily["universe_mean"], lags)
        out.append({"strategy": name, "days_with_picks": int(daily[name].notna().sum()),
                    "mean_label": picks.mean(), "universe_mean": daily["universe_mean"].mean(),
                    "mean_excess": mean_excess, "nw_t": t_stat})
    return pd.DataFrame(out)
