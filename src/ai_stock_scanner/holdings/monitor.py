"""Daily holding monitor: one status per position from the ledger, its plan, the latest bars and the broker snapshot.

`assess` is a pure function. `monitor_holdings` loads inputs read-only and calls it; nothing is written here (the batch
run persists transitions and alerts in the next slice). Everything is evaluated on the close of the latest bar and any
sale would execute at the next eligible open (ADR-009). States use the handoff 10.1 words plus `HOLD` (a held position
with no trigger), a proposed addition to that table.

Rules, in priority order (all alarm states are HIGH and are never suppressed by zero sellable quantity):
  INVALIDATED         close <= plan stop
  EXIT_REVIEW         trailing stop breached (EXPERIMENTAL) or the time exit is due (alert on the close before the exit open)
  TAKE_PROFIT_REVIEW  close >= target (plan target, else the EXPERIMENTAL R-multiple)
  INSUFFICIENT_DATA   no plan, no bar, or stale data with no trigger on the last known bar (MEDIUM)
  HOLD                nothing to report
Stale data never cancels a trigger already visible in the last known bar: it is reported, labelled stale.
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from dataclasses import asdict, dataclass, field

from ai_stock_scanner.analysis.features import PRICE_UNIT, atr          # the one ATR and price unit of the app
from ai_stock_scanner.analysis.snapshot import rebase_dates
from ai_stock_scanner.config import SellRules, Settings
from ai_stock_scanner.holdings.commands import load_trades, rebase_acks
from ai_stock_scanner.holdings.ledger import ALARMS, Position, replay
from ai_stock_scanner.holdings.settlement import session_after, sellable_at_next_open, sessions_held
from ai_stock_scanner.ingest.sessions import closed_dates, expected_session, sessions_between
from ai_stock_scanner.market.rules import closed_at_floor
from ai_stock_scanner.storage.db import connect

SEVERITY = {"INVALIDATED": "HIGH", "EXIT_REVIEW": "HIGH", "TAKE_PROFIT_REVIEW": "HIGH", "INSUFFICIENT_DATA": "MEDIUM", "HOLD": "INFO"}


@dataclass(frozen=True)
class Bar:
    d: dt.date
    open: float
    high: float
    low: float
    close: float


@dataclass(frozen=True)
class Plan:
    stop_vnd: int
    target_vnd: int | None = None
    time_exit_sessions: int | None = None


@dataclass(frozen=True)
class BrokerSnap:
    as_of: dt.date
    quantity: int
    sellable_quantity: int


@dataclass
class HoldingStatus:
    ticker: str
    state: str
    severity: str
    reasons: list[str]
    flags: list[str]
    quantity: int
    avg_cost_vnd: float | None
    mark_vnd: int | None
    mark_date: str | None
    unrealised_pnl_vnd: int | None
    unrealised_pct: float | None
    fees_complete: bool
    stop_vnd: int | None
    distance_to_stop_pct: float | None
    sessions_held: int | None
    time_exit_open: str | None
    sellable_next_open: int | None
    ledger_sellable: int
    next_eligible_open: str | None
    next_open: str
    rules: list[str] = field(default_factory=list)       # EXPERIMENTAL rule ids that fired

    def as_dict(self) -> dict:
        return asdict(self)


def assess(pos: Position, plan: Plan | None, bars: list[Bar], *, asof: dt.date, rules: SellRules, closed=frozenset(),
           confirmed_until: dt.date | None = None, exchange: str | None = None, broker: BrokerSnap | None = None) -> HoldingStatus:
    reasons: list[str] = []
    flags: list[str] = []
    fired: list[str] = []
    entry = pos.opened_on
    sell = sellable_at_next_open(pos, asof, closed, confirmed_until)
    last = bars[-1] if bars else None
    mark = round(last.close * PRICE_UNIT) if last else None
    avg = pos.avg_cost_vnd
    pnl = round(mark * pos.quantity - pos.cost_vnd) if mark is not None else None
    pnl_pct = round(100 * pnl / pos.cost_vnd, 2) if pnl is not None and pos.cost_vnd else None

    # ---- broker bound: the broker always wins
    sellable = sell.ledger_quantity
    if broker is not None:
        if pos.last_trade_date and broker.as_of < pos.last_trade_date:
            flags.append("BROKER_SNAPSHOT_OLDER_THAN_LAST_TRADE")
        elif sessions_held(broker.as_of, asof, closed) > rules.stale_broker_sessions:
            flags.append("BROKER_SNAPSHOT_STALE")
        else:
            sellable = min(sellable, broker.sellable_quantity)
            if broker.quantity != pos.quantity:
                flags.append("RECONCILIATION_GAP")
                reasons.append(f"ledger {pos.quantity} vs broker {broker.quantity} shares")
    else:
        flags.append("NOT_BROKER_CONFIRMED")
    if not pos.fees_complete:
        flags.append("FEES_INCOMPLETE")
    if not sell.next_open.confirmed:
        flags.append("SESSION_DATES_UNCONFIRMED")

    stale = 0
    if last is not None:
        stale = len(sessions_between(last.d, asof, closed))
        if stale:
            flags.append("STALE_DATA")
            reasons.append(f"newest bar {last.d.isoformat()} is {stale} session(s) behind {asof.isoformat()}")

    state = None
    stop = plan.stop_vnd if plan else None
    dist = round(100 * (mark - stop) / mark, 2) if mark and stop else None
    held = sessions_held(entry, last.d, closed) if entry and last else None
    exit_n = (plan.time_exit_sessions if plan and plan.time_exit_sessions else rules.time_exit_sessions)
    exit_open = session_after(entry, exit_n, closed, confirmed_until) if entry else None

    if plan is None:
        flags.append("NO_PLAN")
        reasons.append("no plan with a stop is saved for this position")
    if last is None:
        flags.append("NO_BARS")
        reasons.append("no daily bar for this ticker")

    if plan is not None and last is not None:
        close_vnd = mark
        R = (avg - stop) if (avg is not None and stop < avg) else None
        if R is None:
            flags.append("STOP_NOT_BELOW_COST")
        if close_vnd <= stop:
            state = "INVALIDATED"
            reasons.append(f"close {close_vnd:,} is at or below the stop {stop:,}")
        trigger_exit, target_hit = False, False
        # time exit: alert on the close of the session before the exit open
        if held is not None and held >= exit_n - 1:
            trigger_exit = True
            reasons.append(f"time exit due: exit open {exit_open.date.isoformat()} (held {held} sessions)")
        # EXPERIMENTAL trailing stop
        if R is not None:
            since = [b for b in bars if b.d >= entry]
            a = atr(bars, rules.atr_period)
            if a is None:
                flags.append("TRAIL_UNAVAILABLE")
            elif since:
                high_close = max(b.close for b in since) * PRICE_UNIT
                if high_close >= avg + rules.trail_activation_r * R:
                    trail = high_close - rules.trail_atr_multiple * a * PRICE_UNIT
                    if trail > stop and close_vnd <= trail:
                        trigger_exit = True
                        fired.append("EXPERIMENTAL:TRAILING_STOP")
                        reasons.append(f"close {close_vnd:,} is at or below the trailing stop {round(trail):,} (experimental)")
            target = plan.target_vnd
            if target is None and rules.target_r_multiple is not None:
                target = round(avg + rules.target_r_multiple * R)
                tag = "EXPERIMENTAL:TARGET"
            else:
                tag = None
            if target is not None and close_vnd >= target:
                target_hit = True
                if tag:
                    fired.append(tag)
                reasons.append(f"close {close_vnd:,} is at or above the target {target:,}" + (" (experimental)" if tag else ""))
        elif plan.target_vnd is not None and close_vnd >= plan.target_vnd:
            target_hit = True
            reasons.append(f"close {close_vnd:,} is at or above the target {plan.target_vnd:,}")
        if state is None and trigger_exit:
            state = "EXIT_REVIEW"
        if state is None and target_hit:
            state = "TAKE_PROFIT_REVIEW"
        if state in ALARMS:
            if len(bars) > 1 and closed_at_floor(exchange, close_vnd, round(bars[-2].close * PRICE_UNIT)):
                flags.append("LOCKED_AT_FLOOR")
                reasons.append("closed at the floor: a sale may not fill")
            if sellable == 0:
                flags.append("BLOCKED_UNSETTLED" if sell.unsettled_quantity else "NOTHING_SELLABLE")
                if not sell.unsettled_quantity:
                    reasons.append("the broker-confirmed sellable quantity is 0 (your ledger alone would allow a sale)")
                if sell.earliest_open_for_rest:
                    reasons.append(f"nothing sellable at the next open; earliest eligible open {sell.earliest_open_for_rest.date.isoformat()}")
    if state is None:
        bad_input = plan is None or last is None or stale > 0
        state = "INSUFFICIENT_DATA" if bad_input else "HOLD"
    return HoldingStatus(
        ticker=pos.ticker, state=state, severity=SEVERITY[state], reasons=reasons, flags=sorted(set(flags)),
        quantity=pos.quantity, avg_cost_vnd=round(avg, 2) if avg is not None else None, mark_vnd=mark,
        mark_date=last.d.isoformat() if last else None, unrealised_pnl_vnd=pnl, unrealised_pct=pnl_pct,
        fees_complete=pos.fees_complete, stop_vnd=stop, distance_to_stop_pct=dist, sessions_held=held,
        time_exit_open=exit_open.date.isoformat() if exit_open else None, sellable_next_open=sellable,
        ledger_sellable=sell.ledger_quantity,
        next_eligible_open=sell.earliest_open_for_rest.date.isoformat() if sell.earliest_open_for_rest else None,
        next_open=sell.next_open.date.isoformat(), rules=sorted(set(fired)))


# ------------------------------------------------------------------------------------------------ loading (read-only)
def _bars(conn: sqlite3.Connection, ticker: str, limit: int = 80) -> list[Bar]:
    rows = conn.execute("SELECT d,open,high,low,close FROM daily_bars WHERE symbol=? ORDER BY d DESC LIMIT ?", (ticker, limit)).fetchall()
    return [Bar(dt.date.fromisoformat(r[0]), r[1], r[2], r[3], r[4]) for r in reversed(rows)]


def load_plans(conn: sqlite3.Connection) -> dict[str, Plan]:
    out = {}
    for t, stop, target, n in conn.execute("SELECT ticker,stop_vnd,target_vnd,time_exit_sessions FROM holding_plan ORDER BY plan_id"):
        out[t] = Plan(stop, target, n)                 # the newest plan per ticker wins
    return out


def load_broker(conn: sqlite3.Connection) -> dict[str, BrokerSnap]:
    out = {}
    for t, a, q, s in conn.execute("SELECT ticker,as_of,quantity,sellable_quantity FROM broker_position ORDER BY as_of, snap_id"):
        out[t] = BrokerSnap(dt.date.fromisoformat(a), q, s)
    return out


@dataclass
class MonitorReport:
    asof: str
    statuses: list[HoldingStatus]
    untracked_broker: list[tuple[str, int]]     # held at the broker, absent from the ledger
    realised: dict[str, tuple[int, bool]]       # ticker -> (realised P&L, fees complete) for positions with sells


def rebase_notices(settings: Settings) -> list[dict]:
    """Held names whose stored price history was replaced (refresh --rebase) on or after the oldest open lot and that
    the owner has not marked as seen: [{ticker, rebase_date, opened_on}]. The ledger's costs are never adjusted, so
    marks and P&L for these names compare an adjusted price with an unadjusted cost (spec v3 S11a, A-F6-a)."""
    if not (settings.app_state_db.exists() and settings.crawl_db.exists()):
        return []
    app = connect(settings.app_state_db, readonly=True)
    try:
        book, acks = replay(load_trades(app)), rebase_acks(app)
    finally:
        app.close()
    held = {t: p.opened_on for t, p in book.items() if p.quantity > 0 and p.opened_on}
    if not held:
        return []
    crawl = connect(settings.crawl_db, readonly=True)
    try:
        rebased = rebase_dates(crawl)
    finally:
        crawl.close()
    return [{"ticker": t, "rebase_date": rebased[t], "opened_on": o.isoformat()} for t, o in sorted(held.items())
            if t in rebased and rebased[t] >= o.isoformat() and (t, rebased[t]) not in acks]


def monitor_holdings(settings: Settings, now: dt.datetime) -> MonitorReport:
    if not settings.app_state_db.exists():
        return MonitorReport(expected_session(now).isoformat(), [], [], {})
    app = connect(settings.app_state_db, readonly=True)
    try:
        trades, plans, broker = load_trades(app), load_plans(app), load_broker(app)
    finally:
        app.close()
    book = replay(trades)
    closed = closed_dates(settings.scanner_db)
    confirmed_until = None
    if settings.scanner_db.exists():
        sc = connect(settings.scanner_db, readonly=True)
        try:
            row = sc.execute("SELECT coverage_to FROM calendar_coverage WHERE exchange='HOSE'").fetchone()
            confirmed_until = dt.date.fromisoformat(row[0]) if row else None
        except sqlite3.DatabaseError:
            pass
        finally:
            sc.close()
    asof = expected_session(now, closed)
    crawl = connect(settings.crawl_db, readonly=True) if settings.crawl_db.exists() else None
    venue = {}
    try:
        if crawl is not None:
            venue = dict(crawl.execute("SELECT symbol, exchange FROM symbols"))
        statuses = []
        for ticker, pos in sorted(book.items()):
            if pos.quantity == 0:
                continue
            bars = _bars(crawl, ticker) if crawl is not None else []
            statuses.append(assess(pos, plans.get(ticker), bars, asof=asof, rules=settings.sell_rules, closed=closed,
                                   confirmed_until=confirmed_until, exchange=venue.get(ticker), broker=broker.get(ticker)))
    finally:
        if crawl is not None:
            crawl.close()
    held = {s.ticker for s in statuses}
    untracked = [(t, b.quantity) for t, b in sorted(broker.items()) if b.quantity > 0 and t not in held]
    realised = {t: (p.realised_pnl_vnd, p.realised_fees_complete) for t, p in book.items() if p.sold_any}
    return MonitorReport(asof.isoformat(), statuses, untracked, realised)
