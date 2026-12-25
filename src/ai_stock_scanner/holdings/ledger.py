"""Position ledger derived from the append-only trade list (pure functions, no database).

Assumptions, all stated in the report: sells consume the oldest lots first (FIFO); a missing fee or tax is treated as
0 and the result is flagged `fees_complete=False`; corporate actions (bonus shares, splits, rights) are NOT modelled,
so the owner reconciles against the broker snapshot. Prices are integer VND per share.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field


class LedgerError(ValueError):
    pass


@dataclass(frozen=True)
class Trade:
    trade_id: int
    ticker: str
    side: str                    # BUY | SELL
    trade_date: dt.date
    quantity: int
    price_vnd: int
    fee_vnd: int | None = None
    tax_vnd: int | None = None


# Holding states that need the owner's attention (set by holdings/monitor.py). Defined in this standard-library module so
# the snapshot, the alerts and the sizing inputs share one list, also in the vnstock environment.
ALARMS = ("INVALIDATED", "EXIT_REVIEW", "TAKE_PROFIT_REVIEW")


@dataclass
class Lot:
    ticker: str
    acquired_on: dt.date
    quantity: int                # remaining shares
    unit_cost_vnd: float         # (price x qty + buy fee) / qty
    fees_known: bool
    trade_id: int


@dataclass
class Position:
    ticker: str
    lots: list[Lot] = field(default_factory=list)
    realised_pnl_vnd: int = 0
    realised_fees_complete: bool = True
    sold_any: bool = False
    last_trade_date: dt.date | None = None

    @property
    def quantity(self) -> int:
        return sum(l.quantity for l in self.lots)

    @property
    def cost_vnd(self) -> int:
        return round(sum(l.quantity * l.unit_cost_vnd for l in self.lots))

    @property
    def avg_cost_vnd(self) -> float | None:
        q = self.quantity
        return self.cost_vnd / q if q else None

    @property
    def fees_complete(self) -> bool:
        return all(l.fees_known for l in self.lots)

    @property
    def opened_on(self) -> dt.date | None:
        """Entry session of the position: the oldest open lot (one position per name, ADR-009)."""
        return min((l.acquired_on for l in self.lots), default=None)


def replay(trades: list[Trade]) -> dict[str, Position]:
    """Apply trades in (date, id) order. Raises LedgerError if any sell exceeds the shares held at that point."""
    book: dict[str, Position] = {}
    for t in sorted(trades, key=lambda x: (x.trade_date, x.trade_id)):
        pos = book.setdefault(t.ticker, Position(t.ticker))
        pos.last_trade_date = t.trade_date
        if t.side == "BUY":
            cost = t.price_vnd * t.quantity + (t.fee_vnd or 0)
            pos.lots.append(Lot(t.ticker, t.trade_date, t.quantity, cost / t.quantity, t.fee_vnd is not None, t.trade_id))
        elif t.side == "SELL":
            if t.quantity > pos.quantity:
                raise LedgerError(f"{t.ticker}: sell of {t.quantity} on {t.trade_date} exceeds the {pos.quantity} held "
                                  f"(trade {t.trade_id})")
            remaining, basis = t.quantity, 0.0
            for lot in pos.lots:
                take = min(lot.quantity, remaining)
                basis += take * lot.unit_cost_vnd
                lot.quantity -= take
                remaining -= take
                if remaining == 0:
                    break
            pos.lots = [l for l in pos.lots if l.quantity > 0]
            pos.sold_any = True
            pos.realised_pnl_vnd += round(t.price_vnd * t.quantity - (t.fee_vnd or 0) - (t.tax_vnd or 0) - basis)
            pos.realised_fees_complete &= t.fee_vnd is not None and t.tax_vnd is not None
        else:
            raise LedgerError(f"unknown side {t.side!r}")
    return book


def validate_new_trade(existing: list[Trade], new: Trade) -> None:
    """Reject a trade that would make any point in the history negative (a back-dated buy can only help)."""
    replay(existing + [new])
