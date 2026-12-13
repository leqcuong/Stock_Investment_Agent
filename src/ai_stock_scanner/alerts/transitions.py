"""When does a state change become an event? (R11 4.2, ADR-011.) Pure functions, no database."""
from __future__ import annotations

HOLD_ALARM = frozenset({"EXIT_REVIEW", "TAKE_PROFIT_REVIEW", "INVALIDATED"})
NEW_SETUP_CAP = 3        # default; configurable (alerts.new_setup_cap)


def classify(prev: str | None, new: str, context: str) -> tuple[bool, str]:
    """Return (emit_event, severity). The digest repeats the latest state regardless of this rule."""
    if prev == new:
        return False, "INFO"
    if context == "holding":
        if new in HOLD_ALARM:
            return True, "HIGH"                       # never suppressed: not by acknowledgement, not by zero sellable
        if new == "INSUFFICIENT_DATA":
            return True, "MEDIUM"                     # a real holding cannot be evaluated
        return False, "INFO"                          # recovery / de-escalation / first HOLD: digest only
    # watchlist and discovery (S4): ownership is never assumed
    if new == "ENTRY_SETUP":
        return True, "MEDIUM"
    if new == "WEAKENING" and prev == "ENTRY_SETUP":
        return True, "MEDIUM"
    if new in ("INVALIDATED", "EXPIRED") and prev == "ENTRY_SETUP":
        return True, "INFO"
    return False, "INFO"


def event_key(kind: str, ticker: str | None, context: str, frm: str | None, to: str | None, session: str, vintage: int) -> str:
    """`kind|ticker|context|from>to|session|vN`. No wall-clock time anywhere: a replay must collide with itself."""
    return "|".join([kind, ticker or "-", context, f"{frm or 'NONE'}>{to or '-'}", session, f"v{vintage}"])
