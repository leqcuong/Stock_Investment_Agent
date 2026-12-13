"""Plain-text holdings report. It states its limits every time: end-of-day only, estimates, nothing is an order."""
from __future__ import annotations

from ai_stock_scanner.holdings.monitor import HoldingStatus, MonitorReport

FLAG_TEXT = {
    "STALE_DATA": "data is stale",
    "NO_PLAN": "no plan/stop saved",
    "NO_BARS": "no price data",
    "NOT_BROKER_CONFIRMED": "sellable quantity not confirmed by the broker",
    "BROKER_SNAPSHOT_STALE": "broker snapshot too old to use",
    "BROKER_SNAPSHOT_OLDER_THAN_LAST_TRADE": "broker snapshot predates your last trade",
    "RECONCILIATION_GAP": "ledger and broker disagree",
    "FEES_INCOMPLETE": "fees/tax missing: P&L is gross",
    "SESSION_DATES_UNCONFIRMED": "settlement dates cross days the calendar has not confirmed",
    "BLOCKED_UNSETTLED": "cannot be sold yet (T+3 open rule)",
    "NOTHING_SELLABLE": "nothing sellable",
    "LOCKED_AT_FLOOR": "closed at the floor",
    "STOP_NOT_BELOW_COST": "stop is not below cost: R-based rules off",
    "TRAIL_UNAVAILABLE": "not enough bars for the trailing stop",
}


def _money(v) -> str:
    return "n/a" if v is None else f"{v:,.0f}"


def render_status(s: HoldingStatus) -> str:
    pnl = "n/a" if s.unrealised_pnl_vnd is None else f"{s.unrealised_pnl_vnd:+,} VND ({s.unrealised_pct:+.2f}%)"
    lines = [f"[{s.severity}] {s.ticker}  {s.state}   qty {s.quantity:,}  avg cost {_money(s.avg_cost_vnd)}  "
             f"mark {_money(s.mark_vnd)} ({s.mark_date or 'no bar'})  P&L {pnl}",
             f"    stop {_money(s.stop_vnd)}"
             + ("" if s.distance_to_stop_pct is None else
                f" ({s.distance_to_stop_pct:.1f}% below the mark)" if s.distance_to_stop_pct >= 0 else
                f" (the mark is {-s.distance_to_stop_pct:.1f}% below the stop)")
             + f"  held {s.sessions_held if s.sessions_held is not None else 'n/a'} sessions"
             f"  time-exit open {s.time_exit_open or 'n/a'}",
             f"    sellable at next open ({s.next_open}): {s.sellable_next_open:,} of {s.quantity:,}"
             + (f"; the rest eligible from {s.next_eligible_open}" if s.next_eligible_open else "")]
    for r in s.reasons:
        lines.append(f"    - {r}")
    if s.rules:
        lines.append(f"    experimental rules fired: {', '.join(s.rules)}")
    notes = [FLAG_TEXT.get(f, f) for f in s.flags]
    if notes:
        lines.append(f"    notes: {'; '.join(notes)}")
    return "\n".join(lines)


def render_report(r: MonitorReport) -> str:
    out = [f"Holdings as of the close of {r.asof} (end-of-day; any sale would execute at a later open)", ""]
    if not r.statuses:
        out.append("No open positions recorded. Add fills with `ai-scanner trade add`.")
    order = {"HIGH": 0, "MEDIUM": 1, "INFO": 2}
    for s in sorted(r.statuses, key=lambda x: (order[x.severity], x.ticker)):
        out += [render_status(s), ""]
    for ticker, qty in r.untracked_broker:
        out.append(f"[MEDIUM] {ticker}: the broker shows {qty:,} shares but your ledger has none (record the trades).")
    if r.realised:
        out.append("")
        out.append("Realised P&L from recorded sells: " + ", ".join(
            f"{t} {v:+,}" + ("" if ok else " (gross, fees/tax missing)") for t, (v, ok) in sorted(r.realised.items())))
    out += ["", "Estimates only: prices are vendor bars (adjusted-only, unverified against raw), corporate actions on holdings are "
            "not modelled, and trailing/target rules are EXPERIMENTAL. Analysis only, not an order or a recommendation."]
    return "\n".join(out)
