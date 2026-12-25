"""Buy-plan construction: candidates from the baseline scan, the next-session entry band, a default stop, and the
evidence shown with them. Pure functions; no database, no network, no pandas.

A plan is a conditional setup for the owner to review. It is not an order, not a recommendation and not a forecast
(R06: the ranking is an observation; no edge has been validated). The words used here must keep that distinction.

Units: the scan CSV and the daily-bar cache are in THOUSAND VND (vendor convention); everything a plan stores is whole VND.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from ai_stock_scanner.analysis.features import PRICE_UNIT
from ai_stock_scanner.config import Sizing
from ai_stock_scanner.market.rules import floor_to_tick, price_limits, tick_size

ENTRY_CAP = 1.02                 # baseline rule (R06): limit cap = 1.02 x signal close, clamped to the band ceiling
BASELINE = "rs20_sma20"
_NAME = re.compile(r"_(\d{4}-\d{2}-\d{2})\.csv$")


class ScanFileError(ValueError):
    pass


@dataclass(frozen=True)
class Candidate:
    symbol: str
    exchange: str
    close_vnd: int
    r20: float
    sma20_vnd: int
    natr14: float
    turnover_median_vnd: float
    score: float
    percentile: float
    trend_ok: bool


def signal_date_from_name(path: Path) -> str | None:
    m = _NAME.search(path.name)
    return m.group(1) if m else None


def read_scan_csv(path: Path) -> list[Candidate]:
    """Read the baseline scan output (written by scripts/scan/rs20_scan.py in the vnstock environment)."""
    need = {"symbol", "exchange", "close", "r20", "sma20", "natr14", "turnover_median_vnd", "score", "percentile", "trend_ok"}
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            rd = csv.DictReader(fh)
            missing = need - set(rd.fieldnames or [])
            if missing:
                raise ScanFileError(f"{path.name}: missing columns {sorted(missing)}")
            out = []
            for n, r in enumerate(rd, start=2):
                try:
                    out.append(Candidate(r["symbol"].strip().upper(), r["exchange"].strip().upper(),
                                         round(float(r["close"]) * PRICE_UNIT), float(r["r20"]),
                                         round(float(r["sma20"]) * PRICE_UNIT), float(r["natr14"]),
                                         float(r["turnover_median_vnd"]), float(r["score"]), float(r["percentile"]),
                                         r["trend_ok"].strip().lower() in ("true", "1", "yes")))
                except (ValueError, KeyError) as exc:
                    raise ScanFileError(f"{path.name} line {n}: unreadable row ({exc})") from exc
    except OSError as exc:
        raise ScanFileError(f"cannot read {path}: {exc}") from exc
    return out


def from_snapshot(rows: list[dict]) -> list[Candidate]:
    """The ranked rows of the daily snapshot (analysis/snapshot.py) as scan candidates: the same fields rs20_scan writes
    (r20, SMA20, NATR14 = mean of 14 true ranges / close, median turnover of 20 sessions), so `pick` treats both alike."""
    out = []
    for r in rows:
        m = r["metrics"]
        if m.get("rs20_pct") is None or None in (m.get("close"), m.get("sma_20"), m.get("atr14_pct"), m.get("ret_20")):
            continue
        out.append(Candidate(r["symbol"], m["exchange"], round(m["close"] * PRICE_UNIT), m["ret_20"],
                             round(m["sma_20"] * PRICE_UNIT), m["atr14_pct"], float(m["turnover20_vnd"]), m["rs20"],
                             m["rs20_pct"], m["close"] > m["sma_20"]))
    return out


def pick(cands: list[Candidate], rules: Sizing) -> list[Candidate]:
    """The frozen baseline: percentile >= threshold and trend_ok, best score first, ties by symbol, top N."""
    ok = [c for c in cands if c.percentile >= rules.min_percentile and c.trend_ok and c.close_vnd > 0]
    return sorted(ok, key=lambda c: (-c.score, c.symbol))[:rules.max_candidates]


def entry_band(exchange: str | None, signal_close_vnd: int) -> dict:
    """Next-session buy limit cap, floor and ceiling. Same arithmetic as scripts/scan/rs20_scan.py:entry_plan (parity-tested);
    an unresolved venue uses the HOSE band (ADR-009)."""
    floor_, ceiling = price_limits(exchange, signal_close_vnd)
    raw = min(ENTRY_CAP * signal_close_vnd, ceiling)
    cap = floor_to_tick(raw, tick_size(exchange, raw))
    return {"entry_cap_vnd": cap, "floor_vnd": floor_, "ceiling_vnd": ceiling, "tick": tick_size(exchange, raw),
            "unobtainable": cap < floor_}


def default_stop(exchange: str | None, entry_cap_vnd: int, natr14: float, rules: Sizing) -> tuple[int, float]:
    """EXPERIMENTAL invalidation level: entry - m x ATR%, clipped to a percentage range, ticked down (R10 design: 2 x ATR14
    clipped 3-12%). The owner may replace it with `plan` after the fill. Returns (stop_vnd, distance as a fraction)."""
    pct = min(max(rules.stop_atr_multiple * natr14, rules.stop_min_pct), rules.stop_max_pct)
    stop = floor_to_tick(entry_cap_vnd * (1 - pct), tick_size(exchange, entry_cap_vnd * (1 - pct)))
    return stop, 1 - stop / entry_cap_vnd


def evidence(c: Candidate, band: dict, *, stop_pct: float, signal_at_ceiling: bool, sizing_status: str) -> dict:
    """What the owner sees next to the plan: why it was listed, and the strongest reasons not to act. Never a probability,
    never "top pick", never expected gain."""
    why = [f"20-day return {c.r20:+.1%}; score vs VNINDEX {c.score:+.1%}, percentile {c.percentile:.1f} of the eligible universe",
           f"Close {c.close_vnd:,} is above its 20-day average {c.sma20_vnd:,} (trend filter passed)",
           f"Median 20-day turnover {c.turnover_median_vnd / 1e9:,.1f} bn VND (vendor volume x adjusted close: a proxy)"]
    against = [
        "This is a ranking observation from a frozen rule. No research track has shown it predicts returns after costs.",
        f"The stock has already moved {c.r20:+.0%} in 20 days; the entry cap sits up to {ENTRY_CAP - 1:.0%} above the signal close.",
        f"Default stop {stop_pct:.1%} below the cap is an experimental volatility rule. A stop is not an exit price: a gap or a "
        "floor lock can fill far lower or not at all, and shares bought today are not sellable until the 3rd session after.",
        "Prices come from adjusted bars; the raw price is estimated from the latest bar and must be confirmed at your broker.",
    ]
    if signal_at_ceiling:
        against.insert(1, "The signal-day close was at or near the price ceiling: the next open may gap up out of the band, or "
                          "the limit order may never fill.")
    if band["unobtainable"]:
        against.insert(0, "The entry cap is below the next-session floor, so the order cannot be placed as planned.")
    if sizing_status != "OK":
        against.append("Position size could not be fully assessed; see the sizing section.")
    return {"why_listed": why, "reasons_against": against}


def content_hash(core: dict) -> str:
    """Identity of a plan's inputs. Same hash = same plan (re-running creates nothing); a different hash = a new revision."""
    return hashlib.sha256(json.dumps(core, sort_keys=True, default=str).encode()).hexdigest()[:20]


def plan_key(ticker: str, signal_session: str, rev: int) -> str:
    return f"{ticker}|{signal_session}|r{rev}"
