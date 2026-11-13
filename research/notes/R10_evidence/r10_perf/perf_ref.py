"""R10 performance-accounting reference (unit-value TWR, drawdown, gate).

Money = integer VND. Ratios/unit values = Decimal. No floats except in the
illustrative IRR solver at the bottom (labelled).

Conventions (all parameters, see position.md):
  * equity E = positions_mid + settled_cash + receivable - debt   (receivable = unsettled sale
    proceeds at net amount; it IS equity, it is NOT withdrawable)
  * valuation at the close; external flows booked AFTER the close valuation ("EOD" timing)
  * unit value u_t = E_pre_t / units_{t-1};  units_t = units_{t-1} + F_t / u_t  (F = deposit - withdrawal)
  * drawdown dd_t = 1 - u_t / peak_t, peak_t = max(peak_{t-1}, u_t); flows never move peak
  * gate: dd >= 4% -> HALF, dd >= 6% -> PAUSE (inclusive)
"""
from dataclasses import dataclass, field
from decimal import Decimal, getcontext
from typing import Optional

getcontext().prec = 50
D = Decimal
HALF_AT = D("0.04")
PAUSE_AT = D("0.06")


@dataclass
class Flow:
    kind: str          # "D" deposit, "W" withdrawal
    amount: int        # VND > 0


@dataclass
class DayResult:
    date: str
    status: str                      # OK | UNAVAILABLE | INCEPTION
    equity_pre: Optional[int] = None
    equity_post: Optional[int] = None
    r: Optional[Decimal] = None      # daily TWR return (None when not computable)
    u: Optional[Decimal] = None
    peak: Optional[Decimal] = None
    dd: Optional[Decimal] = None
    gate: str = "UNKNOWN"            # FULL | HALF | PAUSE | UNKNOWN
    underwater_sessions: Optional[int] = None
    settled_cash_post: Optional[int] = None
    withdrawn_executed: int = 0
    withdrawal_shortfall: int = 0
    flags: list = field(default_factory=list)


def gate_state(dd: Optional[Decimal]) -> str:
    if dd is None:
        return "UNKNOWN"
    if dd >= PAUSE_AT:
        return "PAUSE"
    if dd >= HALF_AT:
        return "HALF"
    return "FULL"


class Tracker:
    """Daily unit-value tracker. withdrawal_mode: 'cap' (simulator: capped at settled cash, shortfall
    reported) or 'record' (live account: a withdrawal that already happened is booked in full; settled
    cash may go negative and is flagged NEGATIVE_CASH, never shown as zero)."""

    def __init__(self, withdrawal_mode="cap", tiny_base=1_000_000):
        assert withdrawal_mode in ("cap", "record")
        self.mode, self.tiny = withdrawal_mode, tiny_base
        self.units: Optional[Decimal] = None
        self.u: Optional[Decimal] = None
        self.peak: Optional[Decimal] = None
        self.peak_idx = 0
        self.idx = 0
        self.prev_post: Optional[int] = None
        self.gap_days = 0
        self.gap_flows = 0
        self.gap_unknown = False     # set by the caller when flows during the gap were not declared
        self.segment = 0
        self.history: list = []

    # ---- one session ---------------------------------------------------
    def day(self, date, positions_mid: Optional[int], settled_cash: Optional[int],
            receivable: Optional[int] = 0, debt: int = 0, flows=()) -> DayResult:
        self.idx += 1
        flows = list(flows)
        flags = []
        if positions_mid is None or settled_cash is None or receivable is None:
            # a missing equity value is never zero
            if self.units is not None:           # before inception there is no series to gap
                self.gap_days += 1
                self.gap_flows += sum(f.amount for f in flows)
            res = DayResult(date, "UNAVAILABLE", flags=["EQUITY_MISSING"],
                            u=self.u, peak=self.peak,
                            dd=(None if self.u is None else self._dd()),
                            gate="UNKNOWN")
            self.history.append(res)
            return res

        e_pre = positions_mid + settled_cash + receivable - debt
        dep = sum(f.amount for f in flows if f.kind == "D")
        wd_req = sum(f.amount for f in flows if f.kind == "W")

        # ---- inception (first known equity): units = E, u = 1 ----
        if self.units is None:
            if flows:
                flags.append("INCEPTION_FLOWS_IGNORED")
            self.units, self.u, self.peak = D(e_pre), D(1), D(1)
            self.peak_idx = self.idx
            self.prev_post = e_pre
            res = DayResult(date, "INCEPTION", e_pre, e_pre, None, self.u, self.peak, D(0), "FULL", 0,
                            settled_cash, flags=flags + (["TINY_BASE"] if e_pre < self.tiny else []))
            self.history.append(res)
            return res

        # ---- flows (booked AFTER the close valuation): withdrawal limited to settled cash ----
        w_exec, shortfall = wd_req, 0
        if self.mode == "cap" and wd_req > 0:
            avail = max(0, settled_cash + dep)       # a same-close deposit is settled cash
            w_exec = min(wd_req, avail)
            shortfall = wd_req - w_exec
            if shortfall:
                flags.append("WITHDRAWAL_CAPPED")
        cash_post = settled_cash + dep - w_exec
        if cash_post < 0:
            flags.append("NEGATIVE_CASH")
        net_flow = dep - w_exec
        e_post = e_pre + net_flow

        # ---- return over the day: E_pre_t / E_post_{t-1} - 1 ----
        base = self.prev_post
        r = None
        gap_break = False
        if self.gap_days:
            if self.gap_flows or self.gap_unknown:
                gap_break = True
                flags.append("GAP_WITH_FLOWS_SEGMENT_BREAK" if self.gap_flows else "GAP_FLOWS_UNKNOWN_SEGMENT_BREAK")
            else:
                flags.append(f"GAP_LINKED_{self.gap_days}_SESSIONS")
        if base is None or base <= 0:
            # equity zero (full withdrawal) or negative: no return defined; carry u, restart units
            flags.append("ZERO_BASE_RESTART")
            self.segment += 1
            u_new = self.u
            self.units = D(e_post) / u_new if e_post > 0 else D(0)
        elif gap_break:
            self.segment += 1
            u_new = self.u                      # gap return excluded, flagged
            self.units = D(e_post) / u_new if e_post > 0 else D(0)
        else:
            r = D(e_pre) / D(base) - 1
            u_new = self.u * (1 + r) if e_pre > 0 else D(0)
            self.units = self.units + (D(net_flow) / u_new if u_new > 0 else D(0))
            if e_pre <= 0:
                flags.append("NEGATIVE_EQUITY")
        if base is not None and 0 < base < self.tiny:
            flags.append("TINY_BASE")
        self.gap_days = self.gap_flows = 0
        self.gap_unknown = False
        self.u = u_new
        if u_new > self.peak:
            self.peak, self.peak_idx = u_new, self.idx
        dd = self._dd()
        res = DayResult(date, "OK", e_pre, e_post, r, u_new, self.peak, dd, gate_state(dd),
                        self.idx - self.peak_idx, cash_post, w_exec, shortfall, flags)
        self.prev_post = e_post
        self.history.append(res)
        return res

    def _dd(self):
        if self.u is None or self.peak is None:
            return None
        if self.u <= 0:
            return D(1)
        return 1 - self.u / self.peak

    def reset_peak(self):
        """Explicit, logged 'review' event; never automatic."""
        self.peak, self.peak_idx = self.u, self.idx

    # ---- period returns come from the unit series (exact chain-linking) ----
    def period_return(self, i0: int, i1: int) -> Decimal:
        u0 = self.history[i0].u
        u1 = self.history[i1].u
        return u1 / u0 - 1


def naive_drawdown(equity_post_series):
    """The WRONG way: drawdown of raw equity (flows counted as performance)."""
    peak = None
    out = []
    for e in equity_post_series:
        peak = e if peak is None or e > peak else peak
        out.append(D(1) - D(e) / D(peak))
    return out


# ---- comparison metrics (illustration; floats allowed for IRR only) ------------------------
def modified_dietz(v0: int, v1: int, flows_by_day, n_days: int) -> Decimal:
    """flows_by_day: list of (day_index t in 1..n_days, signed amount booked at the close of day t).
    Weight = (n_days - t)/n_days (days the flow is invested)."""
    net = sum(a for _, a in flows_by_day)
    den = D(v0) + sum(D(a) * D(n_days - t) / D(n_days) for t, a in flows_by_day)
    return D(v1 - v0 - net) / den


def irr_period(v0: int, v1: int, flows_by_day, n_days: int) -> float:
    """Money-weighted return over the period: solve v0*(1+x)^(1) + sum F_t*(1+x)^((n-t)/n) = v1 for x
    (period IRR with compounding over the fraction of the period; float bisection)."""
    def f(x):
        return v0 * (1 + x) + sum(a * (1 + x) ** ((n_days - t) / n_days) for t, a in flows_by_day) - v1
    lo, hi = -0.99, 10.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if f(lo) * f(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def twr_sod_return(e_prev_post: int, e_close_incl_flow: int, flow: int) -> Decimal:
    """Start-of-day convention (sensitivity only): the flow is present for the whole day,
    r = E_close(incl. flow) / (E_prev_post + flow) - 1."""
    return D(e_close_incl_flow) / D(e_prev_post + flow) - 1
