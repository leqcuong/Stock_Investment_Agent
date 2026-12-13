"""Session counting and first-sellable dates for lots.

Rule (R09 R-SET-1, ADR-009): on a daily bar the earliest executable sale of a lot is the OPEN of the third session
after the trade session, for every trade date. (From 2022-08-25 the shares are sellable in the T+2 afternoon, but a
daily bar cannot show the morning from the afternoon, so the primary rule stays OPEN-only.) The live bound is
`min(ledger, broker-confirmed)`; the broker always wins. Session counts use known closed days; a count that
runs past the last day the calendar confirms is flagged `confirmed=False`, never silently treated as certain.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from ai_stock_scanner.holdings.ledger import Position
from ai_stock_scanner.ingest.sessions import is_weekday

SELL_LAG_SESSIONS = 3


@dataclass(frozen=True)
class SessionDate:
    date: dt.date
    confirmed: bool


def session_after(d: dt.date, n: int, closed=frozenset(), confirmed_until: dt.date | None = None) -> SessionDate:
    """The n-th session after date d (n >= 1), skipping weekends and known closed days."""
    if n < 1:
        raise ValueError("n must be at least 1")
    cur, left = d, n
    while left:
        cur += dt.timedelta(days=1)
        if is_weekday(cur) and cur not in closed:
            left -= 1
    return SessionDate(cur, confirmed_until is not None and cur <= confirmed_until)


def sessions_held(entry: dt.date, upto: dt.date, closed=frozenset()) -> int:
    """Sessions elapsed after the entry session, up to and including `upto` (entry itself counts 0)."""
    n, d = 0, entry
    while d < upto:
        d += dt.timedelta(days=1)
        if is_weekday(d) and d not in closed:
            n += 1
    return n


@dataclass(frozen=True)
class Sellable:
    ledger_quantity: int               # shares whose first sellable open is on or before the next open
    next_open: SessionDate
    earliest_open_for_rest: SessionDate | None   # when the not-yet-eligible shares become eligible
    unsettled_quantity: int


def sellable_at_next_open(pos: Position, asof: dt.date, closed=frozenset(), confirmed_until=None) -> Sellable:
    """`asof` is the last completed session; the question answered is "what could be sold at the next open"."""
    nxt = session_after(asof, 1, closed, confirmed_until)
    ok, later = 0, []
    for lot in pos.lots:
        first = session_after(lot.acquired_on, SELL_LAG_SESSIONS, closed, confirmed_until)
        if first.date <= nxt.date:
            ok += lot.quantity
        else:
            later.append(first)
    rest = min(later, key=lambda s: s.date) if later else None
    return Sellable(ok, nxt, rest, pos.quantity - ok)
