"""Market and sector context (spec v2 F4). Observational only: it is shown, never used to block a buy plan.

State: VNINDEX against its SMA50, and breadth = share of RS20-eligible names closing above their SMA20.
  STRONGER  both positive     WEAKER  both negative     MIXED  otherwise     UNKNOWN  either cannot be computed
Sectors: median RS20 by ICB level 2 over the eligible names; a sector with fewer names than the minimum says so; a
name without a sector code goes to UNCLASSIFIED (never guessed). Thresholds are EXPERIMENTAL settings (D4).
"""
from __future__ import annotations

import statistics
from typing import Sequence

from ai_stock_scanner.analysis.features import Day, change, sma

INDEX_STRIP = ("VNINDEX", "VN30", "HNXINDEX", "UPCOMINDEX")
SPARK_SESSIONS = 30               # closes drawn in an index card
MOVERS_N = 10
UNCLASSIFIED = "UNCLASSIFIED"
ICB_NAMES = {"0500": "Dầu khí", "1300": "Hóa chất", "1700": "Tài nguyên cơ bản", "2300": "Xây dựng và vật liệu",
             "2700": "Hàng và dịch vụ công nghiệp", "3300": "Ô tô và phụ tùng", "3500": "Thực phẩm và đồ uống",
             "3700": "Hàng cá nhân và gia dụng", "4500": "Y tế", "5300": "Bán lẻ", "5500": "Truyền thông",
             "5700": "Du lịch và giải trí", "6500": "Viễn thông", "7500": "Tiện ích", "8300": "Ngân hàng", "8500": "Bảo hiểm",
             "8600": "Bất động sản", "8700": "Dịch vụ tài chính", "9500": "Công nghệ thông tin"}   # ICB level 2 (supersector)


def sector_name(code: str | None) -> str:
    if not code or code == UNCLASSIFIED:
        return "Chưa phân ngành"
    return ICB_NAMES.get(code, code)


def index_strip(index_days: dict[str, Sequence[Day]]) -> list[dict]:
    out = []
    for sym in INDEX_STRIP:
        days = index_days.get(sym) or []
        closes = [x.close for x in days]
        out.append({"symbol": sym, "d": days[-1].d if days else None, "close": closes[-1] if closes else None,
                    "chg_1d": round(change(closes, 1), 6) if change(closes, 1) is not None else None,
                    "spark": [round(x, 2) for x in closes[-SPARK_SESSIONS:]]})
    return out


def day_breadth(metrics: Sequence[dict], asof: str) -> dict:
    """Advancers, unchanged and decliners on `asof` among the names priced that day with a previous close (A-UI-f:
    the three add up to `priced`)."""
    chg = [m["chg_1d"] for m in metrics if m.get("d") == asof and m.get("chg_1d") is not None]
    return {"asof": asof, "up": sum(c > 0 for c in chg), "flat": sum(c == 0 for c in chg), "down": sum(c < 0 for c in chg),
            "priced": len(chg)}


def movers(metrics: dict[str, dict], asof: str, min_turnover_vnd: int, n: int = MOVERS_N) -> dict:
    """Top gainers, decliners and traded value on `asof`, liquid names only (20-session median turnover at or above the
    R06 gate), so a thin name's jump never heads the list."""
    liquid = [(s, m) for s, m in metrics.items() if m.get("d") == asof and m.get("chg_1d") is not None
              and (m.get("turnover20_vnd") or 0) >= min_turnover_vnd]

    def rows(items):
        return [{"symbol": s, "close": m["close"], "chg_1d": m["chg_1d"], "value_vnd": m.get("value_vnd")} for s, m in items[:n]]
    return {"liquid": len(liquid),
            "up": rows(sorted([x for x in liquid if x[1]["chg_1d"] > 0], key=lambda x: (-x[1]["chg_1d"], x[0]))),
            "down": rows(sorted([x for x in liquid if x[1]["chg_1d"] < 0], key=lambda x: (x[1]["chg_1d"], x[0]))),
            "value": rows(sorted(liquid, key=lambda x: (-(x[1].get("value_vnd") or 0), x[0])))}


def market_state(vnindex: Sequence[Day], eligible: Sequence[dict], breadth_min: float) -> dict:
    """`eligible`: metrics of the RS20-eligible names (close, sma_20)."""
    closes = [x.close for x in vnindex]
    s50 = sma(closes, 50)
    above = None if s50 is None else closes[-1] > s50
    counted = [m for m in eligible if m.get("sma_20") is not None]
    breadth = sum(m["close"] > m["sma_20"] for m in counted) / len(counted) if counted else None
    wide = None if breadth is None else breadth >= breadth_min
    if above is None or wide is None:
        state = "UNKNOWN"
    elif above and wide:
        state = "STRONGER"
    elif not above and not wide:
        state = "WEAKER"
    else:
        state = "MIXED"
    return {"state": state, "vnindex_close": closes[-1] if closes else None, "vnindex_sma50": round(s50, 4) if s50 else None,
            "vnindex_above_sma50": above, "breadth": round(breadth, 4) if breadth is not None else None,
            "breadth_names": len(counted), "breadth_min": breadth_min}


def sectors(eligible: Sequence[dict], min_names: int) -> list[dict]:
    """One row per ICB level-2 code over the eligible names (`icb`, `rs20`); the counts add up to len(eligible)."""
    by: dict[str, list[float]] = {}
    for m in eligible:
        by.setdefault(m.get("icb") or UNCLASSIFIED, []).append(m["rs20"])
    out = []
    for code, vals in by.items():
        enough = code != UNCLASSIFIED and len(vals) >= min_names
        out.append({"icb": code, "names": len(vals), "status": "OK" if enough else
                    ("UNCLASSIFIED" if code == UNCLASSIFIED else "TOO_FEW_NAMES"),
                    "median_rs20": round(statistics.median(vals), 6) if enough else None})
    return sorted(out, key=lambda r: (r["median_rs20"] is None, -(r["median_rs20"] or 0), r["icb"]))
