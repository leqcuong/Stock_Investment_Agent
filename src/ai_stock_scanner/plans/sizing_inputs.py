"""Adapter between the app's records and the sizing engine (R10 4.1). Read-only: it builds engine inputs from the ledger,
the saved holding plans, the daily-bar cache and the account block of the settings. It never writes.

Honesty rules carried over from R10:
  * an unknown input is CANNOT_ASSESS, never a zero and never a guess;
  * with no equity in the settings the plan shows `hypothetical` sizes on a reference grid, labelled as such;
  * the drawdown multiplier needs an equity history this app does not have: it is fixed at 1 and the plan says so.
"""
from __future__ import annotations

import datetime as dt
import math
import sqlite3
import statistics
from fractions import Fraction as F

from ai_stock_scanner.config import Settings, Sizing
from ai_stock_scanner.holdings.settlement import sessions_held
from ai_stock_scanner.sizing import engine as eng

PRICE_UNIT = 1000
ALARMS = ("INVALIDATED", "EXIT_REVIEW", "TAKE_PROFIT_REVIEW")
INDEX = "VNINDEX"


def _frac(x: float) -> F:
    return F(str(x))


def engine_config(s: Sizing) -> eng.Config:
    return eng.Config(r_trade=_frac(s.risk_per_trade), r_stress=_frac(s.stress_per_trade), heat_cap=_frac(s.heat_cap),
                      joint_cap=_frac(s.joint_cap), name_cap=_frac(s.name_cap),
                      sector_cap=None if s.sector_cap is None else _frac(s.sector_cap), participation=_frac(s.participation),
                      fee_buy_rate=_frac(s.fee_buy_rate), fee_sell_rate=_frac(s.fee_sell_rate), tax_rate=_frac(s.tax_rate),
                      min_fee_buy=s.min_fee_vnd, min_fee_sell=s.min_fee_vnd, gap_allowance=_frac(s.gap_allowance),
                      vol_m=_frac(s.vol_multiple))


# ------------------------------------------------------------------------------------------------ market metrics
def load_series(conn: sqlite3.Connection, symbol: str, limit: int = 40) -> list[tuple[str, float, int | None]]:
    """(date, close in thousand VND, volume), oldest first, one row per date (the latest retrieval wins)."""
    rows = conn.execute("SELECT d, close, volume FROM daily_bars WHERE symbol=? ORDER BY d DESC, retrieved_at DESC",
                        (symbol,)).fetchall()
    seen, out = set(), []
    for d, close, vol in rows:
        if d in seen or close is None:
            continue
        seen.add(d)
        out.append((d, close, vol))
        if len(out) == limit:
            break
    return out[::-1]


def sigma20(series: list[tuple[str, float, int | None]]) -> F | None:
    """Sample std of the last 20 daily log returns, quantised to 1e-6. None when fewer than 20 returns exist."""
    closes = [c for _, c, _ in series if c and c > 0]
    if len(closes) < 21:
        return None
    rets = [math.log(b / a) for a, b in zip(closes[-21:-1], closes[-20:])]
    return F(round(statistics.stdev(rets) * 10**6), 10**6)


def median20_volume(series: list[tuple[str, float, int | None]]) -> int | None:
    vols = [v for _, _, v in series[-20:] if v is not None]
    if len(series) < 20 or len(vols) < 20:
        return None
    return int(statistics.median(vols))


def effective_sigma(own: F | None, index: F | None) -> tuple[F | None, str | None]:
    """sigma_eff = max(sigma20, 2 x index sigma20). With the stock's own sigma missing the index floor alone is used and the
    result is provisional; with both missing the chain-of-limit-down shock stands alone (engine flags it)."""
    if index is None:
        return own, ("INDEX_SIGMA_UNKNOWN" if own is not None else None)
    if own is None:
        return 2 * index, "OWN_SIGMA_UNKNOWN"
    return max(own, 2 * index), None


# ------------------------------------------------------------------------------------------------ account
def build_account(settings: Settings, *, today: dt.date, asof: dt.date, book: dict, holding_plans: dict, statuses: list[dict],
                  crawl: sqlite3.Connection | None, closed=frozenset(), index_sigma: F | None = None):
    """The engine's Account from the settings and ledger, or None when equity is not set (never a guess)."""
    a = settings.account
    if a.equity_vnd is None:
        return None
    age = (today - a.as_of).days if a.as_of else 10**6          # no date: treated as stale, not as fresh
    by_ticker = {s["ticker"]: s for s in statuses}
    venue = icb = {}
    if crawl is not None:
        venue = dict(crawl.execute("SELECT symbol, exchange FROM symbols"))
        icb = dict(crawl.execute("SELECT symbol, icb_code_lv2 FROM symbols"))
    positions = []
    for t, p in sorted(book.items()):
        if p.quantity <= 0:
            continue
        s = by_ticker.get(t, {})
        mark = s.get("mark_vnd")
        mark_age = (sessions_held(dt.date.fromisoformat(s["mark_date"]), asof, closed) if s.get("mark_date") else 0)
        stop = holding_plans[t].stop_vnd if t in holding_plans else None
        own = sigma20(load_series(crawl, t)) if crawl is not None else None
        sig, _ = effective_sigma(own, index_sigma)
        positions.append(eng.Position(sym=t, qty=p.quantity, mark=mark, stop=stop,
                                      themes=(icb[t],) if icb.get(t) else None,
                                      state="EXIT_TRIGGERED" if s.get("state") in ALARMS else "OPEN",
                                      sellable_qty=s.get("sellable_next_open"), mark_age=mark_age,
                                      exchange=_venue(venue.get(t)), sigma20=sig))
    return eng.Account(equity=a.equity_vnd, age_days=age, settled_cash=a.cash_vnd, unsettled=(), debt=a.debt_vnd,
                       positions=tuple(positions), pending=(), dd_multiplier=F(1))


def _venue(v: str | None) -> str:
    return v if v in eng.BAND else "HOSE"          # unresolved venue: HOSE band (ADR-009)


# ------------------------------------------------------------------------------------------------ results
def result_dict(res: eng.Result) -> dict:
    def conv(x):
        if isinstance(x, F):
            return str(x)
        if isinstance(x, dict):
            return {k: conv(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [conv(v) for v in x]
        return x
    return {"status": res.status, "q_allowed": res.q_allowed, "completeness": res.completeness, "binding": list(res.binding),
            "reasons": list(res.reasons), "known_upper_bound": res.known_upper_bound,
            "constraints": {n: {"state": c.state, "q_lot": c.q_lot, "why": c.why} for n, c in res.constraints.items()},
            "valid": conv({k: v for k, v in res.valid.items() if k in ("stop_dist_ratio", "risk_per_share_price_only",
                                                                       "stress_per_share_price_only", "joint_used_additive")})}


def hypothetical_ladder(plan: eng.Plan, mkt: eng.Market, cfg: eng.Config, grid: list[int]) -> list[dict]:
    """Size at stated reference equities (empty book, all cash, no debt). These are examples, never the owner's size."""
    out = []
    for e in grid:
        r = eng.hypothetical(plan, mkt, cfg, e)
        q = r.q_allowed
        out.append({"reference_equity_vnd": e, "status": r.status, "shares": q, "binding": list(r.binding),
                    "value_vnd": (q * plan.entry_ref) if q and plan.entry_ref else None, "reasons": list(r.reasons)})
    return out


def size_all(plans: list[eng.Plan], mkts: dict[str, eng.Market], account, cfg: eng.Config) -> list[dict]:
    """Personalised sizes in rank order, each plan seeing the cash and risk already reserved by the ones before it
    (A24). A saved plan is not a broker reservation: this is a review-time estimate."""
    if account is None:
        return [{"status": "CANNOT_ASSESS", "q_allowed": None, "completeness": "UNAVAILABLE", "binding": [],
                 "reasons": ["EQUITY_UNKNOWN"], "constraints": {}, "valid": {}, "known_upper_bound": None} for _ in plans]
    return [result_dict(r) for r in eng.reserve_all(plans, account, mkts, cfg)]
