"""Watchlist states (spec v2 F2). Pure: the snapshot row of the stock, its state in the previous session, and whether
it is held. EXPERIMENTAL rules (D4):

  HELD               the ticker is also an open position: the holding monitor owns it, nothing is evaluated here
  INSUFFICIENT_DATA  no price, prices behind the expected session, or C1/C2 cannot be decided (not ranked)
  ENTRY_SETUP        C1 (close above SMA20) and C2 (RS20 percentile >= 90)
  WEAKENING          not a setup now, and either the previous session was ENTRY_SETUP or the close just crossed below SMA20
  WAIT               anything else (including a name below the R06 liquidity gate, which can never be a setup)

"Previous session" is the latest state stored for an EARLIER session, not the previous run: a second run in the same
session gives the same answer, so it creates nothing new (A-F2-a). A watched name that is not held never gets a quantity.
"""
from __future__ import annotations

GROUP = {"ENTRY_SETUP": "watch_setup", "WAIT": "watch_wait", "WEAKENING": "watch_weak", "INSUFFICIENT_DATA": "watch_nodata",
         "HELD": "watch_held"}
REASON_EN = {"NO_BARS": "no price data", "STALE_DATA": "prices are behind the expected session",
             "NOT_RANKED": "no RS20 percentile (not ranked)", "NO_SMA20": "fewer than 20 sessions",
             "HELD": "also an open position: see holdings", "SETUP": "close above SMA20 and RS20 percentile at or above 90",
             "WAS_SETUP": "setup conditions weakened (it was a setup in the previous session)",
             "CROSSED_BELOW_SMA20": "setup conditions weakened (the close just crossed below SMA20)",
             "MISSING_C1": "close not above SMA20", "MISSING_C2": "RS20 percentile below 90",
             "BELOW_LIQUIDITY_GATE": "turnover below the R06 liquidity gate"}


def assess(row: dict | None, *, prev_session_state: str | None, held: bool, expected: str) -> dict:
    """{"state", "reasons": [codes]} for one watched ticker."""
    if held:
        return {"state": "HELD", "reasons": ["HELD"]}
    m = (row or {}).get("metrics") or {}
    if m.get("close") is None:
        return {"state": "INSUFFICIENT_DATA", "reasons": ["NO_BARS"]}
    if m.get("d") is None or m["d"] < expected:
        return {"state": "INSUFFICIENT_DATA", "reasons": ["STALE_DATA"]}
    ok = {c["id"]: c["ok"] for c in row["criteria"]}
    c1, c2 = ok.get("C1"), ok.get("C2")
    if c1 is None:
        return {"state": "INSUFFICIENT_DATA", "reasons": ["NO_SMA20"]}
    if c2 is None and m.get("rs_reason") != "BELOW_LIQUIDITY_GATE":
        return {"state": "INSUFFICIENT_DATA", "reasons": ["NOT_RANKED"]}
    if c1 and c2:
        return {"state": "ENTRY_SETUP", "reasons": ["SETUP"]}
    if prev_session_state == "ENTRY_SETUP":
        return {"state": "WEAKENING", "reasons": ["WAS_SETUP"]}
    if m.get("crossed_below_sma20"):
        return {"state": "WEAKENING", "reasons": ["CROSSED_BELOW_SMA20"]}
    missing = (["MISSING_C1"] if not c1 else []) + (["BELOW_LIQUIDITY_GATE"] if c2 is None else ["MISSING_C2"] if not c2 else [])
    return {"state": "WAIT", "reasons": missing}


def describe(w: dict) -> str:
    return "; ".join(REASON_EN.get(r, r) for r in w["reasons"])
