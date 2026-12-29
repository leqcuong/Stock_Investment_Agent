"""What a backtest result says, and how sure it is (spec v6 F19.4-F19.7, 6.4). Pure Python.

Excess of a session = mean net return of the filled plans minus the mean gross return of every eligible name of the same
venue: the plans pay fees, tax and slippage, the average they are compared with does not. Ten-session returns of neighbouring
sessions overlap, so the t-statistic and the 95% interval use Newey-West with 10 lags.

The past is cut in three, and never mixed: `development` (up to DEV_END; rules are judged here), `seen` (research already
looked at it: not new evidence) and `fresh` (after SEEN_END: the only new evidence).
"""
from __future__ import annotations

import math
import statistics

from ai_stock_scanner.backtest.engine import HOLD_SESSIONS, Result
from ai_stock_scanner.plans.results import net_return

DEV_END, SEEN_END = "2025-10-30", "2026-11-05"
SEGMENTS, SEGMENT_SESSIONS = 6, 126
SLIPPAGES = (0.0, 0.0010, 0.0025, 0.0050)
BASE_SLIPPAGE = 0.0025
YEAR = 252
BOUGHT = ("FILLED", "DELISTED")


def zone(day: str) -> str:
    return "development" if day <= DEV_END else "seen" if day <= SEEN_END else "fresh"


def newey_west(xs: list[float], lags: int = HOLD_SESSIONS) -> dict:
    """{n, mean, t, lo, hi}: the mean with its autocorrelation-robust t and 95% interval (None below 3 values)."""
    n = len(xs)
    if n < 3:
        return {"n": n, "mean": statistics.fmean(xs) if xs else None, "t": None, "lo": None, "hi": None}
    mean = statistics.fmean(xs)
    e = [x - mean for x in xs]
    var = sum(x * x for x in e) / n
    for k in range(1, min(lags, n - 1) + 1):
        var += 2 * (1 - k / (lags + 1)) * sum(a * b for a, b in zip(e[k:], e)) / n
    if var <= 0:
        return {"n": n, "mean": mean, "t": None, "lo": None, "hi": None}
    se = math.sqrt(var / n)
    return {"n": n, "mean": mean, "t": mean / se, "lo": mean - 1.96 * se, "hi": mean + 1.96 * se}


def daily(res: Result, variant: str, venue: str, fees, slippage: float) -> list[dict]:
    """One row per session with at least one filled plan on `venue`: {day, net, gross, excess, n}."""
    out = []
    for day in res.dates:
        ts = [t for s in res.picks[variant][day] if (t := res.trades[(day, s)])["venue"] == venue and t["status"] in BOUGHT]
        base = res.benchmark[day].get(venue)
        if ts and base is not None:
            net = statistics.fmean(net_return(t["open_entry"], t["open_exit"], fees, slippage) for t in ts)
            out.append({"day": day, "net": net, "gross": statistics.fmean(t["gross"] for t in ts), "excess": net - base, "n": len(ts)})
    return out


def equity(res: Result, variant: str, venue: str, fees, slippage: float, max_plans: int, days: list[str]) -> list[float]:
    """Net asset value per session of ten overlapping sleeves, each split in `max_plans` equal slots; a slot without a filled
    plan stays in cash. Covers the plans signalled on `days` until the last of them is sold."""
    if not days:
        return []
    weight, cost = 1 / (HOLD_SESSIONS * max_plans), (1 + slippage) * (1 + fees.fee_buy_rate)
    chosen = [t for d in days for s in res.picks[variant][d] if (t := res.trades[(d, s)])["venue"] == venue and t["status"] in BOUGHT]
    calendar = {d: k for k, d in enumerate(res.dates)}
    change: dict[int, float] = {}
    for t in chosen:
        k, prev = calendar[t["signal"]] + 1, 0.0
        values = [p / cost - 1 for p in t["path"]] + [net_return(t["open_entry"], t["open_exit"], fees, slippage)]
        for v in values:
            change[k] = change.get(k, 0.0) + weight * (v - prev)
            k, prev = k + 1, v
    nav, out = 1.0, []
    for k in range(calendar[days[0]], max(change, default=calendar[days[-1]]) + 1):
        nav *= 1 + change.get(k, 0.0)
        out.append(nav)
    return out


def max_drawdown(nav: list[float]) -> float:
    """The largest fall from an earlier high, as a negative fraction (0 when it never fell)."""
    high, worst = 1.0, 0.0
    for v in nav:
        high = max(high, v)
        worst = min(worst, v / high - 1)
    return worst


def segments(dates: list[str]) -> list[list[str]]:
    """The last SEGMENTS blocks of SEGMENT_SESSIONS development sessions, oldest first (fewer when the data is short)."""
    dev = [d for d in dates if d <= DEV_END]
    cut = [dev[max(0, len(dev) - (k + 1) * SEGMENT_SESSIONS):len(dev) - k * SEGMENT_SESSIONS] for k in range(SEGMENTS)]
    return [c for c in reversed(cut) if len(c) == SEGMENT_SESSIONS]


def summarize(res: Result, variant: str, venue: str, fees, max_plans: int, days: list[str], slippage: float = BASE_SLIPPAGE) -> dict:
    """The figures of one variant on one venue over `days`."""
    want = set(days)
    rows = [r for r in daily(res, variant, venue, fees, slippage) if r["day"] in want]
    plans = [t for d in days for s in res.picks[variant][d] if (t := res.trades[(d, s)])["venue"] == venue]
    count: dict[str, int] = {}
    for t in plans:
        count[t["status"]] = count.get(t["status"], 0) + 1
    bought = [t for t in plans if t["status"] in BOUGHT]
    nets = [net_return(t["open_entry"], t["open_exit"], fees, slippage) for t in bought]

    def by(key):
        split: dict[str, list[float]] = {}
        for r in rows:
            split.setdefault(key(r["day"]), []).append(r["excess"])
        return {k: {"n": len(v), "mean": statistics.fmean(v)} for k, v in sorted(split.items())}
    sector: dict[str, list[float]] = {}
    for t, net in zip(bought, nets):
        sector.setdefault(t["icb"] or "UNCLASSIFIED", []).append(net)
    nav = equity(res, variant, venue, fees, slippage, max_plans, days)
    return {"sessions": len(days), "plans": len(plans), "status": count, "excess": newey_west([r["excess"] for r in rows]),
            "net": newey_west([r["net"] for r in rows]), "win_rate": sum(x > 0 for x in nets) / len(nets) if nets else None,
            "max_drawdown": max_drawdown(nav), "total_return": nav[-1] - 1 if nav else None,
            "turnover_per_year": 2 * len(bought) / (HOLD_SESSIONS * max_plans) / len(days) * YEAR if days else None,
            "by_year": by(lambda d: d[:4]), "by_state": by(res.states.get),
            "by_sector": {k: {"n": len(v), "mean_net": statistics.fmean(v)} for k, v in sorted(sector.items())}}


def gate_verdict(res: Result, fees, max_plans: int, gated: str, free: str, *, venue: str = "HOSE") -> dict:
    """Whether the market gate stays (owner decision E2, rule fixed before any result was seen): over the development
    segments, neither the mean net return nor the largest drawdown is worse than without it. Otherwise it only warns.
    The excess is not used: when the market falls, the average the plans are compared with falls too."""
    days = [d for s in segments(res.dates) for d in s]
    a, b = (summarize(res, v, venue, fees, max_plans, days) for v in (gated, free))
    x, y = a["net"]["mean"], b["net"]["mean"]
    return {"keep": None not in (x, y) and x >= y and a["max_drawdown"] >= b["max_drawdown"], "net": x, "net_free": y,
            "drawdown": a["max_drawdown"], "drawdown_free": b["max_drawdown"]}


def verdict(res: Result, fees, max_plans: int, pairs: tuple = (("mf-v1", "rs20"), ("mf-no-gate", "rs20"))) -> dict:
    """The replacement criteria of spec v6 6.4, fixed before any result was seen. Passing means "good enough to replace the
    baseline", not "shown to make money". The look-ahead test (criterion 5) is a unit test, not a figure.

    `pairs`: (method, baseline). The gated method sits out the weak sessions the baseline trades in, which alone can make it
    look better, so the choice of names must also pass without the gate: every pair has to meet every criterion."""
    by = {m: criteria(res, fees, max_plans, m, b) for m, b in pairs}
    return {"passed": all(c["passed"] for c in by.values()), "by": by, "span": next(iter(by.values()))["span"]}


def criteria(res: Result, fees, max_plans: int, method: str, baseline: str, venue: str = "HOSE") -> dict:
    """One method against one baseline over the development segments."""
    segs = segments(res.dates)
    days = [d for s in segs for d in s]
    new, old = (summarize(res, v, venue, fees, max_plans, days) for v in (method, baseline))
    per = [summarize(res, method, venue, fees, max_plans, s)["excess"]["mean"] for s in segs]
    a, b = new["excess"]["mean"], old["excess"]["mean"]
    checks = {"excess_above_zero": a is not None and a > 0, "not_below_baseline": None not in (a, b) and a >= b,
              "positive_segments": len(segs) == SEGMENTS and sum(x is not None and x > 0 for x in per) >= 4,
              "drawdown_not_worse": new["max_drawdown"] >= old["max_drawdown"]}
    x, y = ({r["day"]: r["excess"] for r in daily(res, v, venue, fees, BASE_SLIPPAGE)} for v in (method, baseline))
    return {"passed": all(checks.values()), "checks": checks, "segments": per, "span": [days[0], days[-1]] if days else None,
            "baseline": baseline, "paired": newey_west([x[d] - y[d] for d in days if d in x and d in y])}
