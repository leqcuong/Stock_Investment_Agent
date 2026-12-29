"""Buy-plan construction: candidates of the daily snapshot, the next-session entry band, a default stop, and the
evidence shown with them. Pure functions; no database, no network, no pandas.

A plan is a conditional setup for the owner to review. It is not an order, not a recommendation and not a forecast
(R06: the ranking is an observation; no edge has been validated). The words used here must keep that distinction.

Units: the snapshot and the daily-bar cache are in THOUSAND VND (vendor convention); everything a plan stores is whole VND.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from ai_stock_scanner.analysis import factors
from ai_stock_scanner.analysis.features import PRICE_UNIT
from ai_stock_scanner.config import Sizing
from ai_stock_scanner.market.rules import floor_to_tick, price_limits, tick_size

ENTRY_CAP = 1.02                 # baseline rule (R06): limit cap = 1.02 x signal close, clamped to the band ceiling
RISK_EN = {"X1_LOSS": "parent profit of the last four quarters is not positive", "X2_NEG_EQUITY": "equity is not positive",
           "X3_VOLATILE": f"ATR14 is above {factors.MAX_ATR_PCT:.0%} of the price",
           "X5_EXTENDED": f"the close is more than {factors.MAX_ATR_ABOVE_SMA20:.0f} x ATR14 above its 20-day average"}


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
    flags: tuple[str, ...] = ()                      # missing-data flags of analysis/factors.py
    risks: tuple[str, ...] = ()                      # its risk rules the name breaks: shown, never blocking (ADR-014)


def from_snapshot(rows: list[dict]) -> list[Candidate]:
    """The names of the snapshot's "candidate" group, best score first (ties by symbol). The snapshot decided who qualifies;
    the caller cuts the list to `scan.max_plans`."""
    out = [Candidate(r["symbol"], m["exchange"], round(m["close"] * PRICE_UNIT), m["ret_20"], round(m["sma_20"] * PRICE_UNIT),
                     m["atr14_pct"], float(m["turnover20_vnd"]), m["score"], m["score_pct"], tuple(m["flags"]), tuple(m["risks"]))
           for r in rows if "candidate" in r["groups"] for m in [r["metrics"]]]
    return sorted(out, key=lambda c: (-c.score, c.symbol))


def entry_band(exchange: str | None, signal_close_vnd: int) -> dict:
    """Next-session buy limit cap, floor and ceiling. An
    unresolved venue uses the HOSE band (ADR-009)."""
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


def evidence(c: Candidate, band: dict, *, stop_pct: float, signal_at_ceiling: bool, sizing_status: str, weak_market: bool = False) -> dict:
    """What the owner sees next to the plan: why it was listed, and the strongest reasons not to act. Never a probability,
    never "top pick", never expected gain."""
    why = [f"{factors.METHOD}: 20-day strength vs VNINDEX {c.score:+.1%}, percentile {c.percentile:.1f} of the eligible names; 20-day return {c.r20:+.1%}",
           f"Close {c.close_vnd:,} is above its 20-day average {c.sma20_vnd:,} (trend filter passed)",
           f"Median 20-day turnover {c.turnover_median_vnd / 1e9:,.1f} bn VND (vendor volume x adjusted close: a proxy)"]
    against = [
        "This is a ranking observation from a frozen rule. Neither the research nor the backtest has shown that it beats the average stock after costs.",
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
    if weak_market:
        against.insert(0, "The market is weak or its state is unknown. The tool only warns: in the backtest, making no plan in such sessions "
                          "did not improve the average return (docs/adr/ADR-013).")
    if risks := [RISK_EN[x] for x in c.risks if x in RISK_EN]:
        against.insert(1, "Risk noted, not used to drop the name: " + "; ".join(risks) + ".")
    if "FIN_UNKNOWN" in c.flags:
        against.append("No usable financial statements: a loss or negative equity could not be checked.")
    if sizing_status != "OK":
        against.append("Position size could not be fully assessed; see the sizing section.")
    return {"why_listed": why, "reasons_against": against}


def content_hash(core: dict) -> str:
    """Identity of a plan's inputs. Same hash = same plan (re-running creates nothing); a different hash = a new revision."""
    return hashlib.sha256(json.dumps(core, sort_keys=True, default=str).encode()).hexdigest()[:20]


def plan_key(ticker: str, signal_session: str, rev: int) -> str:
    return f"{ticker}|{signal_session}|r{rev}"
