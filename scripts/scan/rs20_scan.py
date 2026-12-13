"""Research baseline scan: conditional buy plans from R06 `R06-RS20-SMA20-v1` (research-only).

Reads data/market_daily.sqlite (read-only) and, for the latest completed session t:
  1. keeps eligible names (21 coherent sessions, liquidity gate, traded on t),
  2. ranks them by 20-session return minus VNINDEX return (percentile rule of R06 4.5),
  3. keeps percentile >= 90 AND close > SMA20 (variant "breakout": close > prior 20-session high),
  4. prints at most 5 conditional plans: next-session limit cap, ceiling/floor, tick, 10-session time exit.

NOT a recommendation and NOT an executable order: prices are adjusted-only (thousand VND), turnover is an
adjusted-close x volume proxy, the exchange calendar is not verified, and the baseline has no stop or target
(R10 owns sizing and invalidation). Run with the vnstock venv:
  & "$HOME\\.venv\\Scripts\\python.exe" scripts\\scan\\rs20_scan.py [--variant sma20|breakout] [--asof YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import datetime as dt
import math
import re
import sqlite3
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DAILY_DB = ROOT / "data" / "market_daily.sqlite"
OUT_DIR = ROOT / "data" / "scans"

BASELINE_IDS = {"sma20": "R06-RS20-SMA20-v1",
                "breakout": "R06-RS20-BRK20-v1 (runner-up, separate registration)"}
CORE_SESSIONS = 21                 # closes needed for r20; SMA20 uses the last 20
MIN_TURNOVER_VND = 10_000_000_000  # median of the last 20 sessions
MIN_ELIGIBLE = 10
PERCENTILE_MIN = 90.0
MAX_CANDIDATES = 5
ENTRY_CAP = 1.02                   # x signal-session close
HOLD_SESSIONS = 10                 # time exit: opening event 10 sessions after entry
BAND = {"HOSE": 0.07, "HNX": 0.10, "UPCOM": 0.15}
JUMP_TOLERANCE = 0.02              # data-integrity gate (not in R06): |1-day move| > band + this => exclude
STALE_AFTER_DAYS = 4
ORDINARY_TICKER = re.compile(r"^[A-Z0-9]{3}$")  # Inferred heuristic: excludes ETF/CW/fund codes


# ---------------------------------------------------------------- price rules (VND, raw-price units)
def tick_size(exchange: str, price: float) -> int:
    """Matched-trade equity tick (R03 4.9, broker-documented): HOSE 10/50/100 by tier, HNX/UPCoM 100."""
    if exchange == "HOSE":
        return 10 if price < 10_000 else 50 if price < 50_000 else 100
    return 100


def floor_to_tick(price: float, tick: int) -> float:
    return math.floor(price / tick + 1e-9) * tick


def ceil_to_tick(price: float, tick: int) -> float:
    return math.ceil(price / tick - 1e-9) * tick


def entry_plan(exchange: str, signal_close_vnd: float) -> dict:
    """Buy limit cap for the next session: 1.02 x signal close, clamped to the ceiling, rounded DOWN to a tick."""
    band = BAND[exchange]
    up, down = signal_close_vnd * (1 + band), signal_close_vnd * (1 - band)
    ceiling = floor_to_tick(up, tick_size(exchange, up))
    floor_ = ceil_to_tick(down, tick_size(exchange, down))
    cap_raw = min(ENTRY_CAP * signal_close_vnd, ceiling)
    cap = floor_to_tick(cap_raw, tick_size(exchange, cap_raw))
    return {"entry_limit_cap": cap, "ceiling": ceiling, "floor": floor_,
            "tick": tick_size(exchange, cap_raw), "cancel": cap < floor_}


def percentile(scores: pd.Series) -> pd.Series:
    """R06: 100 * (n_less + 0.5 * n_equal) / N, equality counted on stored values (ties get their average)."""
    return 100.0 * (scores.rank(method="average") - 0.5) / len(scores)


def next_weekday(d: dt.date) -> dt.date:
    d += dt.timedelta(days=1)
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d


# ---------------------------------------------------------------- eligibility and features
def assess(sub: pd.DataFrame, dates: list[str], exchange: str) -> tuple[str | None, dict]:
    """Return (ineligible reason or None, metrics) for one symbol over the 21-session window."""
    if len(sub) != len(dates) or set(sub["d"]) != set(dates):
        return "MISSING_SESSIONS", {}
    sub = sub.sort_values("d")
    o, h, l, c, v = (sub[k].to_numpy(float) for k in ("open", "high", "low", "close", "volume"))
    if not (np.isfinite([o, h, l, c, v]).all() and (np.minimum.reduce([o, h, l, c]) > 0).all()
            and (h >= np.maximum.reduce([o, l, c])).all() and (l <= np.minimum.reduce([o, h, c])).all()
            and (v >= 0).all()):
        return "INCOHERENT_OHLC", {}
    if np.abs(c[1:] / c[:-1] - 1).max() > BAND[exchange] + JUMP_TOLERANCE:
        return "JUMP_BEYOND_BAND", {}
    if v[-1] <= 0:
        return "NO_TRADE_ON_ASOF", {}
    turnover = float(np.median(c[1:] * v[1:] * 1000))  # thousand VND -> VND; proxy, not matched turnover
    if turnover < MIN_TURNOVER_VND:
        return "BELOW_LIQUIDITY_GATE", {}
    prev_c = c[:-1]
    tr = np.maximum.reduce([h[1:] - l[1:], np.abs(h[1:] - prev_c), np.abs(l[1:] - prev_c)])
    return None, {
        "close": float(c[-1]), "r20": float(c[-1] / c[0] - 1), "sma20": float(c[1:].mean()),
        "prior_high20": float(h[:-1].max()), "natr14": float(tr[-14:].mean() / c[-1]),
        "turnover_median_vnd": turnover,
    }


def load_inputs(conn: sqlite3.Connection, asof: str | None):
    batch = conn.execute("select value from meta where key='daily_batch'").fetchone()[0]
    dates = [r[0] for r in conn.execute(
        "select d from daily_bars where batch=? and symbol='VNINDEX' and d<=? order by d desc limit ?",
        (batch, asof or "9999-12-31", CORE_SESSIONS))][::-1]
    if len(dates) < CORE_SESSIONS:
        return batch, dates, None, None
    marks = ",".join("?" * len(dates))
    bars = pd.read_sql_query(
        f"select symbol,d,open,high,low,close,volume from daily_bars where batch=? and d in ({marks})",
        conn, params=[batch, *dates])
    symbols = pd.read_sql_query(
        "select symbol,exchange from symbols where exchange in ('HOSE','HNX','UPCOM')", conn)
    return batch, dates, bars, symbols


def run_scan(conn: sqlite3.Connection, variant: str = "sma20", asof: str | None = None,
             today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    batch, dates, bars, symbols = load_inputs(conn, asof)
    result = {"baseline_id": BASELINE_IDS[variant], "variant": variant, "data_batch": batch,
              "price_basis": "adjusted, thousand VND (proxy for raw prices)",
              "execution": "EXECUTION_UNAVAILABLE", "candidates": [], "ranked": pd.DataFrame(),
              "reasons": Counter(), "n_universe": 0, "n_eligible": 0}
    if bars is None:
        return {**result, "state": "BASELINE_UNAVAILABLE", "asof": None, "stale": None,
                "note": "fewer than 21 VNINDEX sessions available"}
    asof_date = dt.date.fromisoformat(dates[-1])
    result.update(asof=asof_date.isoformat(), dates=dates,
                  stale_days=(today - asof_date).days, stale=(today - asof_date).days > STALE_AFTER_DAYS)

    bench = bars[bars.symbol == "VNINDEX"].sort_values("d")["close"].to_numpy(float)
    bench_r20 = bench[-1] / bench[0] - 1
    universe = symbols[symbols.symbol.map(lambda s: bool(ORDINARY_TICKER.match(s)))]
    result["n_universe"] = len(universe)
    groups = dict(tuple(bars.groupby("symbol")))
    rows = []
    for sym, exch in zip(universe.symbol, universe.exchange):
        if sym not in groups:
            result["reasons"]["MISSING_SESSIONS"] += 1
            continue
        reason, m = assess(groups[sym], dates, exch)
        if reason:
            result["reasons"][reason] += 1
        else:
            rows.append({"symbol": sym, "exchange": exch, **m})
    result["n_eligible"] = len(rows)
    if len(rows) < MIN_ELIGIBLE:
        return {**result, "state": "INSUFFICIENT_CROSS_SECTION"}

    df = pd.DataFrame(rows)
    df["score"] = df["r20"] - bench_r20
    df["percentile"] = percentile(df["score"])
    df["trend_ok"] = (df["close"] > df["sma20"]) if variant == "sma20" else (df["close"] > df["prior_high20"])
    df = df.sort_values(["score", "symbol"], ascending=[False, True]).reset_index(drop=True)
    result["ranked"] = df
    picked = df[(df.percentile >= PERCENTILE_MIN) & df.trend_ok].head(MAX_CANDIDATES)
    entry_day = next_weekday(asof_date)
    for rank, r in picked.iterrows():
        plan = entry_plan(r.exchange, r.close * 1000)
        result["candidates"].append({
            "rank": rank + 1, "symbol": r.symbol, "exchange": r.exchange,
            "score_vs_vnindex": round(r.score, 4), "percentile": round(r.percentile, 1),
            "signal_close": round(r.close * 1000), "sma20": round(r.sma20 * 1000),
            "prior_high20": round(r.prior_high20 * 1000), "natr14": round(r.natr14, 4),
            "turnover_median_bn_vnd": round(r.turnover_median_vnd / 1e9, 1),
            "entry_session": entry_day.isoformat() + " (calendar unverified)",
            **plan, "time_exit": f"opening event {HOLD_SESSIONS} sessions after entry",
            "stop_or_target": "none in baseline (R10 owns sizing and invalidation)"})
    result["state"] = "OK_RESEARCH_PROXY" if result["candidates"] else "NO_CANDIDATES"
    return result


# ---------------------------------------------------------------- output
def render(res: dict) -> str:
    out = [f"{res['baseline_id']}  |  state: {res['state']}  |  RESEARCH ONLY, not advice or an order",
           f"as-of session: {res.get('asof')}  |  data batch: {res['data_batch']}  |  prices: {res['price_basis']}",
           f"universe (3-char tickers, HOSE/HNX/UPCoM): {res['n_universe']}  eligible N: {res['n_eligible']}  "
           f"excluded: {dict(res['reasons'])}",
           f"execution: {res['execution']}"]
    if res.get("stale"):
        out.append(f"!! STALE_INPUT: data are {res['stale_days']} days old. The entry plans below describe the "
                   f"session after {res['asof']} and are NOT actionable. Refresh data first (scripts/backfill).")
    if res["state"] == "INSUFFICIENT_CROSS_SECTION":
        out.append(f"Fewer than {MIN_ELIGIBLE} eligible names: no ranking produced.")
    for c in res["candidates"]:
        out += ["",
                f"#{c['rank']} {c['symbol']} ({c['exchange']})  score vs VNINDEX {c['score_vs_vnindex']:+.1%}  "
                f"percentile {c['percentile']}",
                f"   signal close {c['signal_close']:,}  SMA20 {c['sma20']:,}  prior 20d high {c['prior_high20']:,}  "
                f"NATR14 {c['natr14']:.1%}  median turnover {c['turnover_median_bn_vnd']} bn VND (proxy)",
                f"   plan: next session {c['entry_session']}: buy only if the open is at or below "
                f"{c['entry_limit_cap']:,.0f} (limit cap, tick {c['tick']}; band floor {c['floor']:,.0f} / "
                f"ceiling {c['ceiling']:,.0f}); if not filled at the open the plan EXPIRES (do not chase)",
                f"   exit: {c['time_exit']}; stop/target: {c['stop_or_target']}"]
    if res["state"] == "NO_CANDIDATES":
        out.append("No names satisfy the frozen baseline today.")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(DAILY_DB))
    ap.add_argument("--variant", choices=list(BASELINE_IDS), default="sma20")
    ap.add_argument("--asof", default=None, help="YYYY-MM-DD; default = latest VNINDEX session in the data")
    ap.add_argument("--out-dir", default=str(OUT_DIR), help="CSV of the ranked eligible names (git-ignored)")
    args = ap.parse_args(argv)
    conn = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    try:
        res = run_scan(conn, args.variant, args.asof)
    finally:
        conn.close()
    print(render(res))
    if len(res["ranked"]):
        Path(args.out_dir).mkdir(parents=True, exist_ok=True)
        path = Path(args.out_dir) / f"rs20_{res['variant']}_{res['asof']}.csv"
        res["ranked"].to_csv(path, index=False)
        print(f"\nranked eligible names: {path}")


if __name__ == "__main__":
    main()
