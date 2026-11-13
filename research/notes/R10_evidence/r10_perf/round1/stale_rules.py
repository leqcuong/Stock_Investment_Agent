"""Occasional-equity layer (A16): what is shown between user entries, and how gaps link or break.
Rules (all parameters):
  R1 no interpolation, no carry-forward as a fresh value: between entries unit value u is the last entered one,
     status STALE(age), no daily points are drawn; equity may be re-marked daily ONLY if holdings quantities were
     supplied (status DERIVED, cash/flows assumed unchanged since the entry; label it) - not implemented here.
  R2 age <= L sessions (L=3, A: same limit as the sizing account-age limit) -> STALE_OK; age > L -> STALE_EXPIRED.
  R3 gate: STALE_OK shows the last gate state with its age; STALE_EXPIRED shows UNKNOWN, except that a last known
     HALF/PAUSE is shown as "<state> (last known <date>, equity stale)": unknown never releases a pause, never creates one.
     Sizing on STALE_EXPIRED = CANNOT_ASSESS (sizing engineer).
  R4 at the next entry the user declares flows since the last entry: NONE | LIST(dates, amounts) | UNKNOWN (default).
     NONE  -> one linked sub-period return over the gap (GAP_LINKED_n), drawdown measured at entry dates only
              (DD_AT_ENTRIES_ONLY: intra-gap lows are unobserved, so max drawdown can be understated).
     LIST or UNKNOWN -> TWR segment BREAK: gap return excluded (u carried), flag shown, no gain/loss fabricated.
"""
from decimal import Decimal as D
from perf_ref import Tracker, Flow

L = 3


class Occasional:
    def __init__(self, limit=L):
        self.tr = Tracker(withdrawal_mode="record"); self.limit = limit
        self.last_entry_idx = None; self.last_gate = "UNKNOWN"; self.last_entry_date = None
        self.idx = 0; self.views = []

    def session(self, date, equity=None, flows_declared="UNKNOWN", flows=()):
        """equity None = user did not enter anything this session."""
        self.idx += 1
        if equity is None:
            r = self.tr.day(date, None, None, None)
            age = None if self.last_entry_idx is None else self.idx - self.last_entry_idx
            if age is None:
                v = dict(date=date, status="NO_ACCOUNT", u=None, dd=None, gate="UNKNOWN", flags=[])
            else:
                ok = age <= self.limit
                gate = self.last_gate if ok else (f"{self.last_gate} (last known {self.last_entry_date}, equity stale)"
                                                  if self.last_gate in ("HALF", "PAUSE") else "UNKNOWN")
                v = dict(date=date, status=f"STALE_OK({age})" if ok else f"STALE_EXPIRED({age})", u=r.u, dd=r.dd,
                         gate=gate, flags=[], sizing=None if ok else "CANNOT_ASSESS")
            self.views.append(v); return v
        if self.last_entry_idx is not None:
            if flows_declared == "UNKNOWN":
                self.tr.gap_unknown = self.tr.gap_days > 0
            elif flows_declared == "LIST":
                self.tr.gap_flows += sum(f.amount for f in flows)
                flows = ()
        r = self.tr.day(date, equity, 0, 0, flows=flows)
        flags = list(r.flags)
        if any(f.startswith("GAP_LINKED") for f in flags):
            flags.append("DD_AT_ENTRIES_ONLY")
        self.last_entry_idx, self.last_gate, self.last_entry_date = self.idx, r.gate, date
        v = dict(date=date, status=r.status, u=r.u, dd=r.dd, gate=r.gate, flags=flags, r=r.r)
        self.views.append(v); return v
