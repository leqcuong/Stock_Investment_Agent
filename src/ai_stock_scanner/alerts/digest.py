"""End-of-day digest text (R11 4.4). Holdings first and never capped; no "top pick" or gain wording; as-of date and
coverage always shown so a thin or stale day is visible; synthetic data carries a banner. One screen of plain text."""
from __future__ import annotations

from ai_stock_scanner.alerts.outbox import Operational, Transition
from ai_stock_scanner.backup.service import footer_line
from ai_stock_scanner.holdings.monitor import ALARMS
from ai_stock_scanner.holdings.report import FLAG_TEXT
from ai_stock_scanner.plans.report import size_brief


def operational_events(last_ingest: dict | None, freshness: dict | None) -> list[Operational]:
    """Only a condition that needs the owner is pushed as an event; the rest is footer text (R11 4.6)."""
    out = []
    if last_ingest and last_ingest.get("status") == "blocked" and str(last_ingest.get("error_code", "")).startswith("VNSTOCK"):
        out.append(Operational("VNSTOCK_AUTH_REQUIRED", "MEDIUM",
                               "The data source needs your action (licence or login); prices are not being refreshed."))
    return out


def market_line(market: dict) -> str:
    """One observational line (spec v2 F4): it never blocks a plan and is not a forecast."""
    b, above = market.get("breadth"), market.get("vnindex_above_sma50")
    return (f"Market context (observational, EXPERIMENTAL): {market['state']}"
            + (f" - VNINDEX {'above' if above else 'below'} its SMA50" if above is not None else "")
            + (f"; {b:.0%} of {market['breadth_names']:,} eligible names close above their SMA20" if b is not None else "") + ".")


def scan_lines(scan: dict, session: str) -> list[str]:
    """The market scan of the run (spec v2 F3): what was ranked, and why plans were or were not made."""
    st = scan["status"]
    if st == "NO_SNAPSHOT":
        return ["Market scan: not run (no market snapshot)."]
    L = [f"Market scan ({scan['method']}, EXPERIMENTAL): {scan['candidates']} candidate(s), {scan['near']} near "
         f"(one of C1/C2 short), {scan['ranked']:,} names ranked."]
    if scan["ranked"] and scan["no_statements"]:
        L.append(f"{scan['no_statements']:,} ranked names have no usable financial statements: a loss could not be checked for them.")
    if st == "STALE":
        L.append(f"No plan: prices end {scan['asof']}, before session {session}. An old ranking is not tomorrow's setup.")
    elif st == "PARTIAL_RANKING":
        L.append(f"PARTIAL_RANKING: {scan['covered']:,} of {scan['liquid']:,} liquid names have a price for {scan['asof']} "
                 f"({scan['coverage']:.0%}; {scan['coverage_min']:.0%} needed). No plan is made from a partial ranking.")
    elif st == "INSUFFICIENT_CROSS_SECTION":
        L.append(f"No ranking: only {scan['eligible']:,} eligible names. No plan.")
    elif st == "NO_CANDIDATES":
        L.append("NO_CANDIDATES: no name meets the rule today. This is a valid result, not a market call.")
    elif scan.get("plan_error"):
        L.append(f"Plans could not be built ({scan['plan_error']}); the ranking is on the board.")
    elif scan.get("not_saved"):
        L.append("No plan saved: " + "; ".join(scan["not_saved"]) + ".")
    else:
        made = {k: sum(1 for v in scan.get("plans", {}).values() if v == k) for k in ("created", "revised", "unchanged")}
        L.append("Plans from the scan: " + (", ".join(f"{n} {k}" for k, n in made.items() if n) or "none") + ".")
        if scan["weak_market"]:
            L.append("MARKET WARNING: the market is weak or its state is unknown. This does not block the plans; read the market line above first.")
    return L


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
                 last_ingest: dict | None = None, untracked_broker: list | None = None, setups: list[dict] | None = None, backup: dict | None = None,
                 market: dict | None = None, watch: list[Transition] | None = None, scan: dict | None = None,
                 results: list[dict] | None = None, key: dict | None = None, rebased: list[dict] | None = None,
                 method: dict | None = None) -> dict:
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
    if market:
        L.append(market_line(market))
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
    if scan:
        L += [f"   {x}" for x in scan_lines(scan, session)]
    if setups:
        if method and method["state"] == "DECAY":
            L.append("   FILTER WARNING (SUY GIẢM): the backtest finds that this way of choosing has lately done worse than it should; see section 5.")
        for p in setups:
            L.append(f"   {p['ticker']:<6} buy only at or below {p['entry_cap_vnd']:,} on {p['entry_session']}; stop {p['stop_vnd'] or 0:,}; "
                     f"{size_brief(p)}  ({p['plan_key']})")
        L.append("   Above the band at the open: skip, do not chase. Details: ai-scanner buy show <id>.")
    else:
        L.append("   No open setup. An empty section says nothing about the market.")
    if results:
        L.append(f"   Plan results stored at the time exit: {len(results)} ("
                 + ", ".join(f"{r['ticker']} {r['status']}" + (f" {r['ret_net']:+.1%}" if r["ret_net"] is not None else "")
                             for r in results)
                 + "). Small sample, not evidence; see `ai-scanner buy results`.")
    L += ["", "3. WATCHLIST  (EXPERIMENTAL rules; a watched name is never treated as owned)"]
    watched = [t for t in (watch or []) if t.new != "REMOVED"]
    for t in watched:
        L.append(f"   {t.ticker:<6} {t.new:<18} {'; '.join(t.status.get('reasons', []))}"
                 + (f"  (was {t.prev})" if t.prev and t.prev != t.new else ""))
    if watch is None:
        L.append("   Not evaluated: no market snapshot in this run.")
    elif not watched:
        L.append("   No tickers on the watchlist. Add one with `ai-scanner watch add TICKER`.")
    changes = [t for t in transitions if t.prev != t.new and not (t.prev is None and t.new == "HOLD")]
    L += ["", "4. CHANGES SINCE LAST DIGEST"]
    L += [f"   {t.ticker}  {t.prev or 'new'} -> {t.new}" for t in changes] or ["   (none)"]
    L += ["", "5. DATA QUALITY AND SYSTEM"]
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
    for n in rebased or []:
        sysl.append(f"{n['ticker']}: price history adjusted on {n['rebase_date']}; your cost from {n['opened_on']} is not adjusted, "
                    "so its P&L and stop distance mix adjusted and unadjusted prices. Mark it as seen on the Holdings page.")
    if key and key.get("state") in ("SOON", "DUE"):
        sysl.append(f"{key['source']} key " + ("EXPIRED" if key["state"] == "DUE" else f"expires in {key['days_left']} day(s)")
                    + f" ({key['due_on']}): store a new one with `vnstock keys set {key['source']}` in your own terminal.")
    if method and method["state"] == "DECAY":
        sysl.append(f"FILTER WEAKENING (SUY GIẢM): backtest {method['backtest_id']} (data to {method['data_to']}) finds that the way candidates are "
                    "chosen no longer beats the average eligible stock, or falls more than it ever did. Nothing was changed; see `ai-scanner "
                    "backtest report` before acting on a new setup.")
    elif scan is not None:
        sysl.append(f"Filter check: {method['state']} (backtest {method['backtest_id']}, data to {method['data_to']})." if method else
                    "Filter check: never done for this method; run `ai-scanner backtest run`.")
    sysl.append(footer_line(backup) if backup else "Backup: status not checked in this run.")
    L += [f"   {x}" for x in sysl]
    L += ["", "Analysis only. No order is placed by this tool. Trailing and default-target rules are experimental."]
    counts = {"alarms": len(alarms), "cannot_evaluate": len(lacking), "hold": len(rest), "changes": len(changes),
              "setups": len(setups or []), "watch": len(watched), "candidates": (scan or {}).get("candidates", 0)}
    return {"text": "\n".join(L), "counts": counts, "late": late, "session": session}
