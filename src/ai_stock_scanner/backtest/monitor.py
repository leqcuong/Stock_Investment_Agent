"""Is the live method still working? (spec v6 F21). One of three answers from the last WINDOW sessions whose plans have been sold:

  PASS      excess after costs above zero, and so is its 95% lower bound
  DECAY     the 95% upper bound of the excess is below zero, or the drawdown is worse than DRAWDOWN_FACTOR times the worst of
            the development period
  UNPROVEN  anything else, also when too few sessions had a filled plan to say
The answer is shown (screen, digest). Nothing here or downstream changes a parameter, a plan or the method: that is the
owner's decision. `compare_plans` checks the simulation itself against what the real plans did (F21.4).
"""
from __future__ import annotations

import json
import sqlite3
import statistics

from ai_stock_scanner.analysis import factors
from ai_stock_scanner.backtest import stats as st
from ai_stock_scanner.backtest.engine import HOLD_SESSIONS, Data, Result, trade
from ai_stock_scanner.plans.results import net_return

WINDOW = 126
MIN_SESSIONS = 40                 # sessions with a filled plan; fewer say nothing about the excess
DRAWDOWN_FACTOR = 1.5
TEXT = {"PASS": "ĐẠT", "UNPROVEN": "CHƯA ĐỦ BẰNG CHỨNG", "DECAY": "SUY GIẢM"}
GAP_LIMIT, SAME_LIMIT = 0.01, 0.9  # beyond these the simulation does not describe the real plans


def method_status(res: Result, fees, max_plans: int, variant: str) -> dict:
    days = res.dates[:max(0, len(res.dates) - HOLD_SESSIONS - 1)][-WINDOW:]
    dev = [d for s in st.segments(res.dates) for d in s]
    now, old = (st.summarize(res, variant, "HOSE", fees, max_plans, d) for d in (days, dev))
    e, limit = now["excess"], DRAWDOWN_FACTOR * old["max_drawdown"]
    known = e["n"] >= MIN_SESSIONS and e["lo"] is not None
    if (known and e["hi"] < 0) or (dev and limit < 0 and now["max_drawdown"] < limit):
        state = "DECAY"
    else:
        state = "PASS" if known and e["lo"] > 0 else "UNPROVEN"
    return {"state": state, "variant": variant, "from": days[0] if days else None, "to": days[-1] if days else None, "excess": e,
            "max_drawdown": now["max_drawdown"], "drawdown_limit": limit if dev else None}


def compare_plans(conn: sqlite3.Connection, data: Data, fees) -> dict:
    """The stored results of the real plans next to what the simulation says of the same plans."""
    try:
        rows = conn.execute("SELECT ticker, signal_session, status, ret_net FROM plan_result WHERE status IN ('FILLED','NOT_FILLED')").fetchall()
    except sqlite3.DatabaseError:
        rows = []
    at, same, gaps = {d: i for i, d in enumerate(data.dates)}, 0, []
    for sym, day, status, net in rows:
        if sym not in data.stocks or day not in at:
            continue
        t = trade(data, sym, at[day])
        if t["gross"] is None:
            continue
        same += (t["status"] in st.BOUGHT) == (status == "FILLED")
        gaps.append(abs(net_return(t["open_entry"], t["open_exit"], fees) - net))
    out = {"plans": len(gaps), "same_status": same, "mean_gap": statistics.fmean(gaps) if gaps else None}
    return out | {"ok": not gaps or (same / len(gaps) >= SAME_LIMIT and out["mean_gap"] <= GAP_LIMIT)}


def latest(conn: sqlite3.Connection) -> dict | None:
    """The status of the live method in the newest backtest of that method; None when it was never judged."""
    try:
        r = conn.execute("SELECT backtest_id, created_at, data_to, json_extract(summary_json,'$.status') FROM backtest_run WHERE method=? "
                         "ORDER BY backtest_id DESC LIMIT 1", (factors.METHOD,)).fetchone()
    except sqlite3.DatabaseError:                    # scanner.sqlite older than v9
        return None
    return {"backtest_id": r[0], "created_at": r[1], "data_to": r[2], **json.loads(r[3])} if r and r[3] else None
