"""The only module that writes the owner's records to app_state.sqlite (ADR-004: single writer for that file).

Every write is validated first and is append-only: a wrong trade is voided with a reason, a plan is superseded by
a newer one. Nothing here sends an order; the owner trades by hand and records what actually happened.
"""
from __future__ import annotations

import csv
import datetime as dt
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from ai_stock_scanner.holdings.ledger import LedgerError, Trade, replay, validate_new_trade
from ai_stock_scanner.ingest.sessions import VN_TZ, is_weekday
from ai_stock_scanner.storage.db import utc_z


class CommandError(ValueError):
    pass


NEW_TRADE_ID = 10**12        # sorts after every stored trade on the same date, for validation only


def _today(now: dt.datetime | None) -> dt.date:
    return (now or dt.datetime.now(VN_TZ)).astimezone(VN_TZ).date()


def _date(text: str) -> dt.date:
    try:
        return dt.date.fromisoformat(text.strip())
    except ValueError as exc:
        raise CommandError(f"date must be YYYY-MM-DD, got {text!r}") from exc


def _ticker(text: str) -> str:
    t = text.strip().upper()
    if not (2 <= len(t) <= 12 and t.isalnum()):
        raise CommandError(f"invalid ticker {text!r}")
    return t


def _int(value, name: str, minimum: int = 0, allow_none=False):
    if value is None or value == "":
        if allow_none:
            return None
        raise CommandError(f"{name} is required")
    try:
        f = float(str(value).replace(",", "").strip())
    except ValueError as exc:
        raise CommandError(f"{name} must be a number, got {value!r}") from exc
    if f != int(f):
        raise CommandError(f"{name} must be a whole number of VND/shares, got {value!r}")
    if int(f) < minimum:
        raise CommandError(f"{name} must be at least {minimum}")
    return int(f)


def load_trades(conn: sqlite3.Connection, include_voided: bool = False) -> list[Trade]:
    sql = ("SELECT t.trade_id,t.ticker,t.side,t.trade_date,t.quantity,t.price_vnd,t.fee_vnd,t.tax_vnd FROM trade t "
           + ("" if include_voided else "WHERE t.trade_id NOT IN (SELECT trade_id FROM trade_void) ")
           + "ORDER BY t.trade_date, t.trade_id")
    return [Trade(r[0], r[1], r[2], dt.date.fromisoformat(r[3]), r[4], r[5], r[6], r[7]) for r in conn.execute(sql)]


def _check_trade(conn, *, ticker, side, trade_date, quantity, price_vnd, fee_vnd, tax_vnd, known_symbols, closed_dates,
                 now, allow_unknown_ticker) -> Trade:
    if side not in ("BUY", "SELL"):
        raise CommandError("side must be BUY or SELL")
    if trade_date > _today(now):
        raise CommandError(f"trade date {trade_date} is in the future")
    if not is_weekday(trade_date) or trade_date in closed_dates:
        raise CommandError(f"{trade_date} was not a trading session")
    if known_symbols is not None and ticker not in known_symbols and not allow_unknown_ticker:
        raise CommandError(f"{ticker} is not in the symbol list (typo? pass allow_unknown_ticker to override)")
    if tax_vnd and side == "BUY":
        raise CommandError("a buy has no sale tax")
    t = Trade(0, ticker, side, trade_date, quantity, price_vnd, fee_vnd, tax_vnd)
    try:
        validate_new_trade(load_trades(conn), Trade(NEW_TRADE_ID, ticker, side, trade_date, quantity, price_vnd, fee_vnd, tax_vnd))
    except LedgerError as exc:
        raise CommandError(str(exc).replace(f"(trade {NEW_TRADE_ID})", "(this trade)")) from exc
    return t


def add_trade(conn: sqlite3.Connection, *, ticker, side, trade_date, quantity, price_vnd, fee_vnd=None, tax_vnd=None,
              note=None, source="manual", known_symbols=None, closed_dates=frozenset(), now=None,
              allow_unknown_ticker=False) -> int:
    """Record a fill the owner actually made. Prices are whole VND per share (e.g. 25450, not 25.45)."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        t = _check_trade(conn, ticker=_ticker(ticker), side=str(side).upper(), trade_date=_date(str(trade_date)),
                         quantity=_int(quantity, "quantity", 1), price_vnd=_int(price_vnd, "price", 1),
                         fee_vnd=_int(fee_vnd, "fee", 0, True), tax_vnd=_int(tax_vnd, "tax", 0, True),
                         known_symbols=known_symbols, closed_dates=closed_dates, now=now,
                         allow_unknown_ticker=allow_unknown_ticker)
        conn.execute("INSERT INTO trade(ticker,side,trade_date,quantity,price_vnd,fee_vnd,tax_vnd,source,note,created_at) "
                     "VALUES(?,?,?,?,?,?,?,?,?,?)", (t.ticker, t.side, t.trade_date.isoformat(), t.quantity, t.price_vnd,
                                                     t.fee_vnd, t.tax_vnd, source, note, utc_z(now or dt.datetime.now(dt.timezone.utc))))
        trade_id = conn.execute("SELECT max(trade_id) FROM trade").fetchone()[0]
        conn.execute("COMMIT")
        return trade_id
    except Exception:
        conn.execute("ROLLBACK")
        raise


def void_trade(conn: sqlite3.Connection, trade_id: int, reason: str, now=None) -> None:
    """Cancel a mistaken record. Refused if removing it would leave a later sell without shares."""
    if not reason or not reason.strip():
        raise CommandError("a reason is required")
    conn.execute("BEGIN IMMEDIATE")
    try:
        row = conn.execute("SELECT 1 FROM trade WHERE trade_id=?", (trade_id,)).fetchone()
        if not row:
            raise CommandError(f"no trade {trade_id}")
        if conn.execute("SELECT 1 FROM trade_void WHERE trade_id=?", (trade_id,)).fetchone():
            raise CommandError(f"trade {trade_id} is already voided")
        try:
            replay([t for t in load_trades(conn) if t.trade_id != trade_id])
        except LedgerError as exc:
            raise CommandError(f"cannot void: {exc}") from exc
        conn.execute("INSERT INTO trade_void VALUES(?,?,?)", (trade_id, reason.strip(), utc_z(now or dt.datetime.now(dt.timezone.utc))))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def set_plan(conn: sqlite3.Connection, *, ticker, stop_vnd, target_vnd=None, time_exit_sessions=None, note=None,
             avg_cost_vnd: float | None = None, now=None) -> int:
    """Attach (or supersede) the plan of a position. A stop at or above the average cost is refused: it would make
    every R-based rule meaningless, so say so now instead of failing silently later."""
    t = _ticker(ticker)
    stop, target = _int(stop_vnd, "stop", 1), _int(target_vnd, "target", 1, True)
    exits = _int(time_exit_sessions, "time_exit_sessions", 2, True)
    if target is not None and target <= stop:
        raise CommandError("target must be above the stop")
    if avg_cost_vnd is not None and stop >= avg_cost_vnd:
        raise CommandError(f"stop {stop} is at or above the average cost {avg_cost_vnd:,.0f}; "
                           "a stop must sit below the cost for the risk rules to work")
    conn.execute("INSERT INTO holding_plan(ticker,stop_vnd,target_vnd,time_exit_sessions,note,created_at) VALUES(?,?,?,?,?,?)",
                 (t, stop, target, exits, note, utc_z(now or dt.datetime.now(dt.timezone.utc))))
    return conn.execute("SELECT max(plan_id) FROM holding_plan").fetchone()[0]


def set_broker_position(conn: sqlite3.Connection, *, ticker, as_of, quantity, sellable_quantity, now=None) -> int:
    """Record what the broker app showed: the live bound on what can be sold."""
    q, s = _int(quantity, "quantity", 0), _int(sellable_quantity, "sellable quantity", 0)
    if s > q:
        raise CommandError("sellable quantity cannot exceed the quantity held")
    d = _date(str(as_of))
    if d > _today(now):
        raise CommandError("as-of date is in the future")
    conn.execute("INSERT INTO broker_position(ticker,as_of,quantity,sellable_quantity,created_at) VALUES(?,?,?,?,?)",
                 (_ticker(ticker), d.isoformat(), q, s, utc_z(now or dt.datetime.now(dt.timezone.utc))))
    return conn.execute("SELECT max(snap_id) FROM broker_position").fetchone()[0]


def ack_events(conn: sqlite3.Connection, event_keys: list[str], now=None) -> int:
    """Mark inbox items as read. This only hides them from the unread list: nothing is deleted, and a later event
    for a new transition is unaffected (acknowledgement never suppresses an alarm)."""
    stamp = utc_z(now or dt.datetime.now(dt.timezone.utc))
    n = 0
    for key in event_keys:
        n += conn.execute("INSERT OR IGNORE INTO alert_ack(event_key, acked_at) VALUES(?,?)", (key, stamp)).rowcount
    return n


@dataclass
class ImportResult:
    rows: int
    imported: int
    dry_run: bool


CSV_COLUMNS = ("date", "ticker", "side", "quantity", "price")      # optional: fee, tax, note


def import_trades_csv(conn: sqlite3.Connection, path: Path, *, dry_run=False, allow_duplicates=False, known_symbols=None,
                      closed_dates=frozenset(), now=None, allow_unknown_ticker=False) -> ImportResult:
    """All-or-nothing: one bad row rejects the file and nothing is written. A row identical to an existing live trade
    is refused as a probable re-import unless `allow_duplicates`."""
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in CSV_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise CommandError(f"CSV is missing columns: {', '.join(missing)}")
        rows = list(reader)
    conn.execute("BEGIN IMMEDIATE")
    try:
        seen = {(t.ticker, t.side, t.trade_date, t.quantity, t.price_vnd, t.fee_vnd, t.tax_vnd) for t in load_trades(conn)}
        for n, row in enumerate(rows, start=2):                  # line 1 is the header
            try:
                ticker, side = _ticker(row["ticker"]), row["side"].strip().upper()
                trade_date = _date(row["date"])
                qty, price = _int(row["quantity"], "quantity", 1), _int(row["price"], "price", 1)
                fee, tax = _int(row.get("fee"), "fee", 0, True), _int(row.get("tax"), "tax", 0, True)
                key = (ticker, side, trade_date, qty, price, fee, tax)
                if key in seen and not allow_duplicates:
                    raise CommandError("identical to a trade already recorded (re-import? use allow_duplicates)")
                t = _check_trade(conn, ticker=ticker, side=side, trade_date=trade_date, quantity=qty, price_vnd=price,
                                 fee_vnd=fee, tax_vnd=tax, known_symbols=known_symbols, closed_dates=closed_dates,
                                 now=now, allow_unknown_ticker=allow_unknown_ticker)
                conn.execute("INSERT INTO trade(ticker,side,trade_date,quantity,price_vnd,fee_vnd,tax_vnd,source,note,created_at) "
                             "VALUES(?,?,?,?,?,?,?,'csv',?,?)",
                             (t.ticker, t.side, t.trade_date.isoformat(), t.quantity, t.price_vnd, t.fee_vnd, t.tax_vnd,
                              (row.get("note") or None), utc_z(now or dt.datetime.now(dt.timezone.utc))))
                seen.add(key)
            except CommandError as exc:
                raise CommandError(f"line {n}: {exc}") from exc
        conn.execute("ROLLBACK" if dry_run else "COMMIT")
        return ImportResult(len(rows), 0 if dry_run else len(rows), dry_run)
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.OperationalError:
            pass                                                  # already rolled back by the dry run
        raise
