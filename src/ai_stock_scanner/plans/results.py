"""Plan results (spec v2 F9): what each buy plan would have returned by its time exit, after estimated costs.

Measured after the fact, never predicted. t = signal session, t+1 = entry session (buy at the open when it is at or below
the entry cap), t+11 = the time-exit session (sell at its open; the first bar on or after it if the stock did not trade).
Every plan is measured, the skipped ones too, so the skip rule itself can be judged later:
  FILLED            the entry open was at or below the cap
  NOT_FILLED        the open was above the cap (the rule skips it); the return is what buying anyway would have given
  ENTRY_UNOBSERVED  no bar on the entry session: nothing to measure
  CA_UNRESOLVED     the stored history was replaced (`refresh --rebase`) on or after t: its prices no longer share the
                    plan's basis (a corporate action), so no return is given
  NOT_MATURED       the exit session has no bar yet; shown, never stored
Stored once in scanner.sqlite (plan_result, append-only) by `run`. Prices are the vendor's adjusted opens; costs are the
`sizing` placeholders. "Stop hit" is by close from the entry session to the session before the exit and does not change
the return: the frozen baseline exits on time. A handful of plans says nothing about the rule: every report says so.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import statistics

from ai_stock_scanner.analysis.features import PRICE_UNIT, Day
from ai_stock_scanner.analysis.snapshot import bars_for, rebase_dates
from ai_stock_scanner.plans.store import latest_plans
from ai_stock_scanner.storage.db import utc_z

SMALL_SAMPLE = "mẫu nhỏ, không đủ kết luận"
STORED = ("FILLED", "NOT_FILLED", "ENTRY_UNOBSERVED", "CA_UNRESOLVED")
COLS = ("plan_key", "ticker", "signal_session", "entry_session", "exit_session", "status", "open_entry_vnd", "open_exit_vnd",
        "ret_net", "stop_hit", "stop_hit_session")


def net_return(open_entry: float, open_exit: float, fees, slippage: float = 0.0) -> float:
    """Return of buying at one open and selling at another, after fees, sale tax and `slippage` (a fraction per side)."""
    return (open_exit * (1 - slippage) * (1 - fees.fee_sell_rate - fees.tax_rate)
            / (open_entry * (1 + slippage) * (1 + fees.fee_buy_rate)) - 1)


def evaluate(plan: dict, bars: list[Day], *, asof: str, rebased_on: str | None, fees) -> dict:
    """The result of one plan as of `asof` (the newest market session). `fees`: the `sizing` settings."""
    t, entry, exit_ = plan["signal_session"], plan["entry_session"], plan["time_exit_session"]
    out = dict.fromkeys(COLS) | {"plan_key": plan["plan_key"], "ticker": plan["ticker"], "signal_session": t,
                                 "entry_session": entry}
    if rebased_on and rebased_on >= t:
        return out | {"status": "CA_UNRESOLVED"}
    xb = next((b for b in bars if b.d >= exit_), None)
    if asof < exit_ or xb is None:
        return out | {"status": "NOT_MATURED"}
    eb = next((b for b in bars if b.d == entry), None)
    if eb is None or not eb.open:
        return out | {"status": "ENTRY_UNOBSERVED"}
    oe, ox = round(eb.open * PRICE_UNIT), round(xb.open * PRICE_UNIT)
    ret = net_return(oe, ox, fees)
    stop = plan.get("stop_vnd")
    hit = next((b.d for b in bars if entry <= b.d < xb.d and stop and b.close * PRICE_UNIT <= stop), None)
    return out | {"status": "FILLED" if oe <= plan["entry_cap_vnd"] else "NOT_FILLED", "exit_session": xb.d,
                  "open_entry_vnd": oe, "open_exit_vnd": ox, "ret_net": round(ret, 6),
                  "stop_hit": None if not stop else int(hit is not None), "stop_hit_session": hit}


def _stored(conn: sqlite3.Connection) -> dict[str, dict]:
    try:
        rows = conn.execute(f"SELECT {','.join(COLS)} FROM plan_result").fetchall()
    except sqlite3.DatabaseError:                    # scanner.sqlite older than this slice
        return {}
    return {r[0]: dict(zip(COLS, r)) for r in rows}


def record(conn: sqlite3.Connection, crawl: sqlite3.Connection, *, asof: str, fees, run_id: int,
           now: dt.datetime) -> list[dict]:
    """Inside the caller's transaction: store the result of every plan that has matured (or can never be measured)
    and has none yet. Returns what was stored."""
    done = _stored(conn)
    rebased = rebase_dates(crawl)
    out = []
    for p in latest_plans(conn):
        if p["plan_key"] in done or p["signal_session"] > asof:
            continue
        r = evaluate(p, bars_for(crawl, p["ticker"]), asof=asof, rebased_on=rebased.get(p["ticker"]), fees=fees)
        if r["status"] == "NOT_MATURED":
            continue
        detail = {"entry_cap_vnd": p["entry_cap_vnd"], "stop_vnd": p.get("stop_vnd"), "asof": asof,
                  "fees": {"buy": fees.fee_buy_rate, "sell": fees.fee_sell_rate, "tax": fees.tax_rate}}
        conn.execute(f"INSERT INTO plan_result({','.join(COLS)},detail_json,run_id,created_at) VALUES({','.join('?' * len(COLS))},?,?,?)",
                     (*(r[c] for c in COLS), json.dumps(detail), run_id, utc_z(now)))
        out.append(r)
    return out


def report(conn: sqlite3.Connection) -> dict:
    """Stored results (newest entry first), the plans still waiting (NOT_MATURED) and a summary per ISO week of entry."""
    stored = _stored(conn)
    try:
        plans = latest_plans(conn)
    except sqlite3.DatabaseError:
        plans = []
    rows = sorted(stored.values(), key=lambda r: (r["entry_session"], r["ticker"]), reverse=True)
    pending = [{"plan_key": p["plan_key"], "ticker": p["ticker"], "signal_session": p["signal_session"],
                "entry_session": p["entry_session"], "exit_session": p["time_exit_session"], "status": "NOT_MATURED"}
               for p in plans if p["plan_key"] not in stored]
    weeks: dict[str, list[dict]] = {}
    for r in rows:
        y, w, _ = dt.date.fromisoformat(r["entry_session"]).isocalendar()
        weeks.setdefault(f"{y}-W{w:02d}", []).append(r)
    summary = []
    for wk, rs in sorted(weeks.items(), reverse=True):
        filled = [r for r in rs if r["status"] == "FILLED"]
        summary.append({"week": wk, "plans": len(rs), "filled": len(filled),
                        "not_filled": sum(r["status"] == "NOT_FILLED" for r in rs),
                        "unmeasured": sum(r["status"] in ("ENTRY_UNOBSERVED", "CA_UNRESOLVED") for r in rs),
                        "mean_ret_filled": round(statistics.mean(r["ret_net"] for r in filled), 6) if filled else None,
                        "stop_hit_filled": sum(bool(r["stop_hit"]) for r in filled)})
    return {"rows": rows, "pending": pending, "weeks": summary}


def render_report(rep: dict) -> str:
    """`ai-scanner buy results`: the weekly summary and every plan, as plain text."""
    L = [f"Buy plan results at the time exit (t+11), after estimated costs. SMALL SAMPLE: not enough to conclude anything "
         f"({SMALL_SAMPLE}). Adjusted vendor prices; costs are placeholders.", ""]
    if not rep["rows"] and not rep["pending"]:
        return "\n".join(L + ["No buy plan yet."])
    L.append("Week       plans filled skipped unmeasured  mean (filled)  stop hit")
    for w in rep["weeks"]:
        mean = f"{w['mean_ret_filled']:+.2%}" if w["mean_ret_filled"] is not None else "n/a"
        L.append(f"{w['week']:<10} {w['plans']:>5} {w['filled']:>6} {w['not_filled']:>7} {w['unmeasured']:>10}  "
                 f"{mean:>13}  {w['stop_hit_filled']:>8}")
    L += ["", "Plan                      status            entry open  exit open   net    stop hit"]
    for r in rep["pending"] + rep["rows"]:
        ret = f"{r['ret_net']:+.2%}" if r.get("ret_net") is not None else ""
        L.append(f"{r['plan_key']:<25} {r['status']:<17} {r.get('open_entry_vnd') or '':>10} {r.get('open_exit_vnd') or '':>10} "
                 f"{ret:>7}  {r.get('stop_hit_session') or ''}"
                 + (f"  (exit {r['exit_session']})" if r["status"] == "NOT_MATURED" else ""))
    return "\n".join(L)
