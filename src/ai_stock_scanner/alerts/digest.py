"""End-of-day digest text (R11 4.4). Holdings first and never capped; no "top pick" or gain wording; as-of date and
coverage always shown so a thin or stale day is visible; synthetic data carries a banner. One screen of plain text."""
from __future__ import annotations

from ai_stock_scanner.alerts.outbox import Operational, Transition
from ai_stock_scanner.backup.service import footer_line
from ai_stock_scanner.holdings.report import FLAG_TEXT
from ai_stock_scanner.plans.report import size_brief

ALARMS = ("INVALIDATED", "EXIT_REVIEW", "TAKE_PROFIT_REVIEW")


def operational_events(last_ingest: dict | None, freshness: dict | None) -> list[Operational]:
    """Only a condition that needs the owner is pushed as an event; the rest is footer text (R11 4.6)."""
    out = []
    if last_ingest and last_ingest.get("status") == "blocked" and str(last_ingest.get("error_code", "")).startswith("VNSTOCK"):
        out.append(Operational("VNSTOCK_AUTH_REQUIRED", "MEDIUM",
                               "The data source needs your action (licence or login); prices are not being refreshed."))
    return out


def _holding_line(s: dict) -> list[str]:
    lines = [f"   {s['ticker']:<6} {s['state']:<19} qty {s['quantity']:,}  mark {s['mark_vnd']:,} on {s['mark_date']}"
             if s.get("mark_vnd") else f"   {s['ticker']:<6} {s['state']:<19} qty {s['quantity']:,}  no price data"]
    for r in s["reasons"][:3]:
        lines.append(f"          {r}")
    sellable = s.get("sellable_next_open")
    if s["state"] in ALARMS and sellable is not None:
        lines.append(f"          Sellable at next open ({s['next_open']}): {sellable:,} of {s['quantity']:,}"
                     + (f"; the rest from {s['next_eligible_open']}" if s.get("next_eligible_open") else "")
                     + (". A review does not mean you can sell today." if sellable < s["quantity"] else "."))
    notes = [FLAG_TEXT.get(f, f) for f in s.get("flags", []) if f in ("STALE_DATA", "NO_PLAN", "RECONCILIATION_GAP", "LOCKED_AT_FLOOR")]
    if notes:
        lines.append(f"          Notes: {'; '.join(notes)}")
    if s.get("rules"):
        lines.append(f"          Experimental rule fired: {', '.join(s['rules'])}")
    return lines


def build_digest(*, session: str, transitions: list[Transition], freshness: dict | None, late: bool,
                 scheduled_for: str | None = None, run_at: str | None = None, synthetic: bool = False,
                 last_ingest: dict | None = None, untracked_broker: list | None = None, setups: list[dict] | None = None, backup: dict | None = None) -> dict:
    statuses = [t.status for t in transitions]
    alarms = [s for s in statuses if s["state"] in ALARMS]
    lacking = [s for s in statuses if s["state"] == "INSUFFICIENT_DATA"]
    rest = [s for s in statuses if s["state"] == "HOLD"]
    L = []
    if synthetic:
        L.append("[DEMO / SYNTHETIC DATA - not real market data]")
    L.append(f"AI Stock Scanner - end-of-day digest - session {session}")
    if late:
        L.append(f"Analysed {run_at or 'later'} (LATE: catch-up run" + (f", scheduled {scheduled_for}" if scheduled_for else "") + ")")
    if freshness and freshness.get("latest_bar"):
        cov = freshness.get("coverage")
        L.append(f"Data as of close {freshness['latest_bar']}"
                 + (f"; {freshness['sessions_behind']} session(s) behind {freshness['expected_session']}" if freshness.get("sessions_behind") else "")
                 + (f". Coverage {freshness['symbols_on_latest']:,} of {freshness['symbols_recently_active']:,} active symbols ({cov:.0%})" if cov is not None else "")
                 + ".")
    else:
        L.append("Data: no price data found.")
    L += ["", "1. HOLDINGS NEEDING REVIEW  (always shown first; never hidden by acknowledgement)"]
    if alarms:
        for s in sorted(alarms, key=lambda x: x["ticker"]):
            L += _holding_line(s)
    else:
        L.append("   (none)")
    if lacking:
        L.append("   Cannot be evaluated:")
        for s in lacking:
            L += _holding_line(s)
    if rest:
        L.append("   Other positions, no trigger:")
        for s in rest:
            L.append(f"   {s['ticker']:<6} HOLD  qty {s['quantity']:,}  P&L "
                     + (f"{s['unrealised_pct']:+.2f}%" if s.get("unrealised_pct") is not None else "n/a")
                     + (f"  stop {s['distance_to_stop_pct']:.1f}% below" if s.get("distance_to_stop_pct") is not None else ""))
    if not statuses:
        L.append("   No open positions recorded.")
    for t, qty in (untracked_broker or []):
        L.append(f"   {t}: the broker shows {qty:,} shares that are not in your ledger.")
    L += ["", "2. CONDITIONAL BUY SETUPS FOR THE NEXT SESSION  (for review; not orders, not advice)"]
    if setups:
        for p in setups:
            L.append(f"   {p['ticker']:<6} buy only at or below {p['entry_cap_vnd']:,} on {p['entry_session']}; stop {p['stop_vnd'] or 0:,}; "
                     f"{size_brief(p)}  ({p['plan_key']})")
        L.append("   Above the band at the open: skip, do not chase. Details: ai-scanner buy show <id>.")
    else:
        L.append("   None saved. An empty section says nothing about the market: the baseline scan is run separately (`buy scan`).")
    changes = [t for t in transitions if t.prev != t.new and not (t.prev is None and t.new == "HOLD")]
    L += ["", "3. CHANGES SINCE LAST DIGEST"]
    L += [f"   {t.ticker}  {t.prev or 'new'} -> {t.new}" for t in changes] or ["   (none)"]
    L += ["", "4. DATA QUALITY AND SYSTEM"]
    sysl = []
    if freshness and freshness.get("status") == "STALE":
        sysl.append("Prices are stale: nothing here is current until the data refresh works.")
    if freshness and freshness.get("status") == "EMPTY":
        sysl.append("No price data on disk.")
    if last_ingest and last_ingest.get("status") in ("blocked", "failed", "partial"):
        sysl.append(f"Last data refresh: {last_ingest['status']} ({last_ingest.get('error_code') or 'no code'}).")
    unconfirmed = sum(1 for s in statuses if "NOT_BROKER_CONFIRMED" in s["flags"])
    if unconfirmed:
        sysl.append(f"{unconfirmed} position(s) have no broker-confirmed sellable quantity.")
    if any("FEES_INCOMPLETE" in s["flags"] for s in statuses):
        sysl.append("Some P&L is gross: fees or tax are missing.")
    if any("SESSION_DATES_UNCONFIRMED" in s["flags"] for s in statuses):
        sysl.append("Some settlement dates run past the confirmed calendar.")
    sysl.append(footer_line(backup) if backup else "Backup: status not checked in this run.")
    L += [f"   {x}" for x in sysl]
    L += ["", "Analysis only. No order is placed by this tool. Trailing and default-target rules are experimental."]
    counts = {"alarms": len(alarms), "cannot_evaluate": len(lacking), "hold": len(rest), "changes": len(changes),
              "setups": len(setups or [])}
    return {"text": "\n".join(L), "counts": counts, "late": late, "session": session}
