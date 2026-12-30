"""Chart data for one stock (spec v2 6.5 `/api/bars`): bars and indicator series in VND, from the same functions as the
snapshot, so the last point of each series equals the stored metric. Indicators use the whole stored history and are cut
to the last `n` sessions afterwards (a 3-month window still shows a correct SMA200). `weekly` draws one bar per ISO week
(dated by its first session) and computes the indicators on the weekly closes; signals are daily and not drawn there.
`trend`: 1 when the close is at or above the EMA20, else -1 (the strip under the chart)."""
from __future__ import annotations

import datetime as dt
from typing import Sequence

from ai_stock_scanner.analysis import signals as sg
from ai_stock_scanner.analysis.features import PRICE_UNIT, Day, ema_series, macd_series, rsi_series, sma_series

SMA_PERIODS = (20, 50, 200)


def _vnd(xs, nd: int = 1):
    return [None if x is None else round(x * PRICE_UNIT, nd) for x in xs]


def weekly(days: Sequence[Day]) -> list[Day]:
    """One bar per ISO week: first open, highest high, lowest low, last close, summed volume, dated by the first session."""
    out: list[Day] = []
    week = None
    for x in days:
        k = dt.date.fromisoformat(x.d).isocalendar()[:2]
        if k != week:
            out.append(x)
            week = k
        else:
            w = out[-1]
            out[-1] = Day(w.d, w.open, max(w.high, x.high), min(w.low, x.low), x.close, (w.volume or 0) + (x.volume or 0))
    return out


def _signals(days: Sequence[Day], cut: int, weekly_bars: bool) -> dict:
    if weekly_bars:
        return {"signals": [], "refs": []}
    found = sg.marks(days)
    out = [{"d": m["d"], "code": m["code"], "levels": m["levels"], "tone": sg.SIGNALS[m["code"]].tone, "name": sg.SIGNALS[m["code"]].name} for m in found]
    first = days[cut:][0].d if days else ""
    return {"signals": [m for m in out if m["d"] >= first], "refs": [r | {"price": round(r["price"] * PRICE_UNIT, 1)} for r in sg.references(days, found)]}


def payload(days: Sequence[Day], n: int | None = None, weekly_bars: bool = False) -> dict:
    days = [x for x in days if x.close is not None and x.close > 0]
    if weekly_bars:
        days = weekly(days)
    closes = [x.close for x in days]
    cut = -n if n else 0
    slow = ema_series(closes, sg.SLOW)
    line, sig, hist = macd_series(closes)
    rsi = rsi_series(closes, 14)
    out = {"bars": [{"d": x.d, "o": round(x.open * PRICE_UNIT, 1), "h": round(x.high * PRICE_UNIT, 1),
                     "l": round(x.low * PRICE_UNIT, 1), "c": round(x.close * PRICE_UNIT, 1), "v": x.volume} for x in days[cut:]],
           "sma": {str(p): _vnd(sma_series(closes, p)[cut:]) for p in SMA_PERIODS},
           "ema": {str(p): _vnd(ema_series(closes, p)[cut:]) for p in (sg.FAST, sg.SLOW)},
           "trend": [None if e is None else 1 if c >= e else -1 for c, e in zip(closes, slow)][cut:], **_signals(days, cut, weekly_bars),
           "rsi14": [None if x is None else round(x, 2) for x in rsi[cut:]],
           "macd": {"line": _vnd(line[cut:], 2), "signal": _vnd(sig[cut:], 2), "hist": _vnd(hist[cut:], 2)},
           "sessions": len(days), "weekly": weekly_bars, "notes": []}
    unit = "tuần" if weekly_bars else "phiên"
    for p in SMA_PERIODS:
        if len(days) < p:
            out["notes"].append(f"SMA{p}: chưa đủ {p} {unit} (có {len(days)} {unit}), không vẽ.")
    return out
