"""Price signals of the watch desk (spec v7 F23): what happened at a session's close, one mark per session.

A signal only describes. It never enters the ranking, the seven criteria or a buy plan; what each one was worth in the past is
measured by backtest/signals.py and shown next to it. The constants belong to VERSION and were fixed before that measurement:
changing one means a new version and a new measurement.

Pure functions over adjusted daily bars, oldest first; a mark uses bars up to its own session only. A bar without volume (a
halted stock keeps its last price in the source) gets no mark.
"""
from __future__ import annotations

from typing import NamedTuple, Sequence

from ai_stock_scanner.analysis.features import Day, ema_series

VERSION = "SIG-v1"
FAST, SLOW = 10, 20                 # EMA10, EMA20
RANGE = 20                          # sessions of the high and low, of the mean volume, and the life of a bounce's low
VOLUME_X = 1.5                      # "Vừa": volume against the mean of the 20 sessions before
PULL_NEAR, LOW_NEAR, CLOSE_HIGH, HOT = 1.01, 1.005, 0.6, 1.15


class Signal(NamedTuple):
    name: str
    rising: bool                    # only rising signals are filtered by the levels "Vừa" and "Chặt"
    tone: str                       # up | up2 | dn | dn2 | mut | ref: the colour class; "2" is the lighter form
    means: str


# In the order of priority: a session keeps the first one that applies (F23.1).
SIGNALS = {
    "S_LOWFAIL": Signal("Thủng đáy bật", False, "dn", "Đóng cửa dưới đáy của phiên bật gần nhất: nhịp bật đã hỏng."),
    "S_DOWN": Signal("Mất EMA20", False, "dn", "Hôm trước còn ở trên hoặc bằng EMA20, hôm nay đóng cửa dưới."),
    "S_UP": Signal("Vượt EMA20", True, "up", "Hôm trước ở dưới hoặc bằng EMA20, hôm nay đóng cửa trên."),
    "S_BREAK": Signal("Vượt đỉnh 20", True, "up", "Đóng cửa cao hơn mọi mức giá của 20 phiên trước, khi EMA10 trên EMA20."),
    "S_LOW": Signal("Bật từ đáy", True, "mut", "Còn dưới EMA20, chạm vùng đáy 20 phiên rồi đóng cửa tăng ở phần trên của nến."),
    "S_WARN": Signal("Dưới EMA10", False, "dn2", "Đóng cửa dưới EMA10 nhưng vẫn trên EMA20."),
    "S_HOT": Signal("Tăng nóng", False, "ref", "Vừa cao hơn EMA20 quá 15%."),
    "S_PULL": Signal("Về EMA10", True, "up2", "Trong xu hướng tăng, giá lùi về EMA10 rồi đóng cửa tăng trở lại."),
}
LEVELS = (("L", "Lỏng"), ("V", "Vừa"), ("C", "Chặt"))


def marks(days: Sequence[Day]) -> list[dict]:
    """[{d, code, levels, vol}] oldest first. `levels`: the filter levels that show it ("L", "LV" or "LVC"); `vol`: volume over
    the mean of the 20 sessions before."""
    close = [x.close for x in days]
    fast, slow = ema_series(close, FAST), ema_series(close, SLOW)
    out, bounce = [], None                                              # bounce: (index, low) of the last S_LOW still standing
    for i in range(max(SLOW, RANGE), len(days)):
        x, c, p, e10, e20 = days[i], close[i], close[i - 1], fast[i], slow[i]
        if not x.volume:
            continue
        before = days[i - RANGE:i]
        hi, lo = max(b.high for b in before), min(b.low for b in before)
        if bounce and i - bounce[0] > RANGE:
            bounce = None
        test = {
            "S_LOWFAIL": bounce is not None and c < bounce[1],
            "S_DOWN": p >= slow[i - 1] and c < e20,
            "S_UP": p <= slow[i - 1] and c > e20,
            "S_BREAK": c > hi and e10 > e20,
            "S_LOW": c < e20 and x.low <= lo * LOW_NEAR and c > p and x.high > x.low and (c - x.low) / (x.high - x.low) >= CLOSE_HIGH,
            "S_WARN": p >= fast[i - 1] and e20 < c < e10,
            "S_HOT": p <= slow[i - 1] * HOT and c > e20 * HOT,
            "S_PULL": e10 > e20 and p > slow[i - 1] and x.low <= e10 * PULL_NEAR and c > e10 and c > p}
        code = next((k for k in SIGNALS if test[k]), None)
        if code is None:
            continue
        if code == "S_LOW":
            bounce = (i, x.low)
        elif code == "S_LOWFAIL":
            bounce = None
        mean = sum(b.volume or 0 for b in before) / RANGE
        vol = x.volume / mean if mean else 0.0
        levels = "LVC" if not SIGNALS[code].rising else "L" if vol < VOLUME_X else "LVC" if e10 > e20 else "LV"
        out.append({"d": x.d, "code": code, "levels": levels, "vol": round(vol, 2)})
    return out


def references(days: Sequence[Day], found: Sequence[dict]) -> list[dict]:
    """Observation levels at the last bar (F23.3), in the bars' own unit: the EMA20 to win back when the price is below it, and
    the level that proves the last rise wrong: the low of a standing bounce, or the EMA20 when the price is above it."""
    if len(days) < SLOW:
        return []
    c, e20 = days[-1].close, ema_series([x.close for x in days], SLOW)[-1]
    if c >= e20:
        return [{"kind": "wrong", "label": "Mốc sai (EMA20)", "price": e20}]
    out = [{"kind": "back", "label": "Mốc EMA20", "price": e20}]
    last = next((m for m in reversed(found) if m["code"] in ("S_LOW", "S_LOWFAIL")), None)
    recent = {x.d: x for x in days[-RANGE - 1:]}
    if last and last["code"] == "S_LOW" and last["d"] in recent:
        out.append({"kind": "wrong", "label": "Mốc sai (đáy phiên bật)", "price": recent[last["d"]].low})
    return out
