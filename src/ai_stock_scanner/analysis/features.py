"""Per-stock features from adjusted daily bars (spec v2 6.1). Pure Python: runs in the app environment.

Prices are the vendor's adjusted prices in thousand VND; turnover is close x 1,000 x volume (a proxy, as in R06). A
value uses bars up to and including the as-of session only. A value that cannot be computed is None, with a reason
code in `missing`; nothing is interpolated.

The eligibility rules, RS20 and the percentile are those of the frozen baseline R06 `R06-RS20-SMA20-v1`, so their values are
constants here and not settings. The research script scripts/scan/rs20_scan.py ranks the same names the same way;
tests/test_rs20_scan.py checks that they agree. How names are scored and chosen is in analysis/factors.py.
"""
from __future__ import annotations

import math
import re
import statistics
from typing import NamedTuple, Sequence

from ai_stock_scanner.market.rules import BAND, closed_at_ceiling, closed_at_floor, price_limits

PRICE_UNIT = 1000                   # vendor bars are in thousand VND
RS_SESSIONS = 21                    # closes needed for r20 (R06)
MIN_TURNOVER_VND = 10_000_000_000   # R06 liquidity gate: median of the last 20 sessions
JUMP_TOLERANCE = 0.02               # data-integrity gate of rs20_scan: |1-day move| > band + this => not ranked
ORDINARY_TICKER = re.compile(r"^[A-Z0-9]{3}$")   # excludes ETF, covered-warrant and fund codes (as rs20_scan)
ATR_PERIOD = 14
LOOKBACK_SESSIONS = 260             # SMA200 plus room for MACD and the 60-session return
SIZES = (("L", "Lớn", 20_000_000_000), ("V", "Vừa", 2_000_000_000), ("B", "Bé", 500_000_000), ("K", "Khác", 0))   # by mean turnover
YEAR_SESSIONS = 250                 # about 52 weeks of sessions (hi_52w, lo_52w)


class Day(NamedTuple):
    d: str
    open: float
    high: float
    low: float
    close: float
    volume: float


# ------------------------------------------------------------------------------------------------ series and values
def sma(xs: Sequence[float], n: int) -> float | None:
    return sum(xs[-n:]) / n if len(xs) >= n else None


def change(xs: Sequence[float], n: int) -> float | None:
    """xs[t] / xs[t-n] - 1 (needs n + 1 values)."""
    return xs[-1] / xs[-n - 1] - 1 if len(xs) > n and xs[-n - 1] else None


def sma_series(xs: Sequence[float], n: int) -> list[float | None]:
    out, run = [], 0.0
    for i, x in enumerate(xs):
        run += x
        if i >= n:
            run -= xs[i - n]
        out.append(run / n if i >= n - 1 else None)
    return out


def ema_series(xs: Sequence[float | None], n: int) -> list[float | None]:
    """EMA seeded with the SMA of the first n values; leading None values are skipped."""
    out: list[float | None] = [None] * len(xs)
    start = next((i for i, x in enumerate(xs) if x is not None), None)
    if start is None or len(xs) - start < n:
        return out
    k = 2 / (n + 1)
    e = sum(xs[start:start + n]) / n
    out[start + n - 1] = e
    for i in range(start + n, len(xs)):
        e = xs[i] * k + e * (1 - k)
        out[i] = e
    return out


def rsi_series(closes: Sequence[float], n: int = 14) -> list[float | None]:
    """Wilder RSI: the first average is the mean of n changes, then (prev x (n-1) + x) / n."""
    out: list[float | None] = [None] * len(closes)
    if len(closes) < n + 1:
        return out
    ch = [b - a for a, b in zip(closes, closes[1:])]
    up = sum(max(c, 0) for c in ch[:n]) / n
    dn = sum(max(-c, 0) for c in ch[:n]) / n

    def value(u, d):
        return 100.0 if d == 0 else 100 - 100 / (1 + u / d)
    out[n] = value(up, dn)
    for i in range(n, len(ch)):
        up = (up * (n - 1) + max(ch[i], 0)) / n
        dn = (dn * (n - 1) + max(-ch[i], 0)) / n
        out[i + 1] = value(up, dn)
    return out


def macd_series(closes: Sequence[float], fast: int = 12, slow: int = 26, signal: int = 9):
    """(macd, signal, histogram) lists aligned with closes; the first value needs slow + signal - 1 closes."""
    ef, es = ema_series(closes, fast), ema_series(closes, slow)
    line = [f - s if f is not None and s is not None else None for f, s in zip(ef, es)]
    sig = ema_series(line, signal)
    hist = [m - s if m is not None and s is not None else None for m, s in zip(line, sig)]
    return line, sig, hist


def atr(bars, period: int) -> float | None:
    """Simple mean of the last `period` true ranges (needs period + 1 bars). The one ATR of the app: the holding
    monitor's trailing stop, the features and the baseline scan's NATR14 all use this definition."""
    if len(bars) < period + 1:
        return None
    trs = [max(b.high - b.low, abs(b.high - p.close), abs(b.low - p.close)) for p, b in zip(bars[-period - 1:-1], bars[-period:])]
    return sum(trs) / period


def percentiles(scores: dict[str, float]) -> dict[str, float]:
    """R06: 100 x (n_less + 0.5 x n_equal) / N, equality on the stored values (ties share their average rank)."""
    n = len(scores)
    ordered = sorted(scores.values())
    pct_of, i = {}, 0
    while i < n:
        j = i
        while j + 1 < n and ordered[j + 1] == ordered[i]:
            j += 1
        pct_of[ordered[i]] = 100.0 * (i + (j - i + 1) / 2) / n           # n_less + half of n_equal
        i = j + 1
    return {k: pct_of[v] for k, v in scores.items()}


# ------------------------------------------------------------------------------------------------ RS20 eligibility
def venue_sessions(dates: Sequence[str], closed: set[str] | frozenset = frozenset(), n: int = RS_SESSIONS) -> list[str]:
    """The last `n` index sessions the venue took part in. A day without a single trade on the whole venue (HNX, 24 and
    25/12/2026) is not a gap in each of its stocks. The newest session always counts: nobody is ranked on old prices."""
    return [d for d in dates[:-1] if d not in closed][-(n - 1):] + list(dates[-1:])


def rs_eligibility(days: Sequence[Day], dates: Sequence[str], exchange: str) -> tuple[str | None, float | None]:
    """(reason the name is not ranked, or None; its 20-session return). `dates` are the last 21 index sessions."""
    want = set(dates)
    sub = [x for x in days if x.d in want]
    if len(sub) != len(dates) or {x.d for x in sub} != want:
        return "MISSING_SESSIONS", None
    o, h, lo, c, v = ([getattr(x, k) for x in sub] for k in ("open", "high", "low", "close", "volume"))
    for i in range(len(sub)):
        vals = (o[i], h[i], lo[i], c[i], v[i])
        if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in vals) or min(o[i], h[i], lo[i], c[i]) <= 0 \
                or h[i] < max(o[i], lo[i], c[i]) or lo[i] > min(o[i], h[i], c[i]) or v[i] < 0:
            return "INCOHERENT_OHLC", None
    if max(abs(b / a - 1) for a, b in zip(c, c[1:])) > BAND[exchange] + JUMP_TOLERANCE:
        return "JUMP_BEYOND_BAND", None
    if v[-1] <= 0:
        return "NO_TRADE_ON_ASOF", None
    if statistics.median(ci * vi * PRICE_UNIT for ci, vi in zip(c[1:], v[1:])) < MIN_TURNOVER_VND:
        return "BELOW_LIQUIDITY_GATE", None
    return None, c[-1] / c[0] - 1


# ------------------------------------------------------------------------------------------------ one stock
def _r(x, nd=6):
    return None if x is None else round(x, nd)


def size_of(m: dict) -> str:
    """The size class of a name (spec v7 F22.2), only for looking at the board: the ranking gate is the median. A snapshot older
    than the mean falls back to the median; an unknown value is the smallest class."""
    value = m.get("turnover20_mean_vnd") or m.get("turnover20_vnd") or 0
    return next(k for k, _, floor in SIZES if value >= floor)


def stock_features(days: Sequence[Day], exchange: str | None) -> tuple[dict, dict]:
    """(metrics, missing) for the last bar of `days` (sorted by date). Missing maps a metric to its reason code."""
    m: dict = {"sessions": len(days)}
    missing: dict = {}
    if not days:
        return m, {"close": "NO_BARS"}
    closes = [x.close for x in days]
    vols = [x.volume for x in days]
    last, close = days[-1], closes[-1]
    m.update(d=last.d, close=_r(close, 4), volume=last.volume, open=_r(last.open, 4), high=_r(last.high, 4), low=_r(last.low, 4),
             value_vnd=round(close * last.volume * PRICE_UNIT) if last.volume is not None else None)
    year = days[-YEAR_SESSIONS:]                                       # the 52-week range of the stored (adjusted) bars
    m["hi_52w"] = _r(max((x.high for x in year if x.high is not None), default=None), 4)
    m["lo_52w"] = _r(min((x.low for x in year if x.low is not None), default=None), 4)
    m["sessions_52w"] = len(year)
    prev = closes[-2] if len(closes) > 1 else None
    m["prev_close"] = _r(prev, 4)
    m["chg_1d"] = _r(change(closes, 1))
    for n in (5, 20, 60):
        m[f"ret_{n}"] = _r(change(closes, n))
        if m[f"ret_{n}"] is None:
            missing[f"ret_{n}"] = "INSUFFICIENT_HISTORY"
    m["ret_120_20"] = _r(change(closes[:-20], 100))                    # medium-term momentum: from 120 to 20 sessions ago
    if m["ret_120_20"] is None:
        missing["ret_120_20"] = "INSUFFICIENT_HISTORY"
    prev_s20 = sma(closes[:-1], 20)
    s20 = sma(closes, 20)
    m["crossed_below_sma20"] = (None if prev_s20 is None or s20 is None or prev is None
                                else prev >= prev_s20 and close < s20)
    for n in (20, 50, 200):
        s = sma(closes, n)
        m[f"sma_{n}"] = _r(s, 4)
        m[f"dist_sma_{n}"] = _r(close / s - 1) if s else None
        if s is None:
            missing[f"sma_{n}"] = "INSUFFICIENT_HISTORY"
    for n in (10, 20):
        m[f"ema_{n}"] = _r(ema_series(closes, n)[-1], 4)
    a = atr(days, ATR_PERIOD)
    m["atr14"] = _r(a, 4)
    m["atr14_pct"] = _r(a / close) if a is not None and close else None
    if a is None:
        missing["atr14"] = "INSUFFICIENT_HISTORY"
    if len(days) >= 21:
        med = statistics.median(vols[-21:-1])
        m["vol_ratio"] = _r(vols[-1] / med, 4) if med > 0 else None
        if med <= 0:
            missing["vol_ratio"] = "NO_VOLUME"
    else:
        m["vol_ratio"] = None
        missing["vol_ratio"] = "INSUFFICIENT_HISTORY"
    if len(days) >= 20:
        value = [c * v * PRICE_UNIT for c, v in zip(closes[-20:], vols[-20:])]
        m["turnover20_vnd"], m["turnover20_mean_vnd"] = round(statistics.median(value)), round(statistics.fmean(value))
    else:
        m["turnover20_vnd"] = m["turnover20_mean_vnd"] = None
        missing["turnover20_vnd"] = "INSUFFICIENT_HISTORY"
    m["rsi14"] = _r(rsi_series(closes, 14)[-1], 2)
    if m["rsi14"] is None:
        missing["rsi14"] = "INSUFFICIENT_HISTORY"
    line, sig, hist = macd_series(closes)
    m.update(macd=_r(line[-1], 4), macd_signal=_r(sig[-1], 4), macd_hist=_r(hist[-1], 4))
    if hist[-1] is None:
        missing["macd"] = "INSUFFICIENT_HISTORY"
    close_vnd = close * PRICE_UNIT
    m["floor_vnd"], m["ceiling_vnd"] = price_limits(exchange, close_vnd)      # for the next session
    if prev:
        m["at_ceiling"] = closed_at_ceiling(exchange, close_vnd, prev * PRICE_UNIT)
        m["at_floor"] = closed_at_floor(exchange, close_vnd, prev * PRICE_UNIT)
    else:
        m["at_ceiling"] = m["at_floor"] = None
    return m, missing
