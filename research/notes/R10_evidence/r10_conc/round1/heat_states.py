"""Round 1: one remaining-heat term per lot state (R09 4.7 vocabulary). Parameters: g gap allowance (fraction of mark, stress analyst ~0.025),
s_blk stress shock for blocked states = max(1-(1-band)^k, z*sigma*sqrt(k+h)) (same number the joint-stress uses), c_x exit cost per share."""
from dataclasses import dataclass
from typing import Optional
@dataclass
class Lot:
    state: str; q: int; M: float; S: Optional[float]=None; band: float=0.07; k: int=2; sigma: float=0.02
    limit: Optional[float]=None; marked_value: Optional[float]=None   # PENDING_BUY limit; EXPIRED_UNRESOLVED marked value/share
G, Z, H = 0.025, 1.64, 2
def cx(px, fee=0.0, tax=0.001, slip=0.0): return px*(fee+tax)+slip
def s_blk(l): return max(1-(1-l.band)**l.k, Z*l.sigma*(l.k+H)**0.5)
def heat_term(l: Lot):
    """returns VND or None (UNKNOWN)"""
    st = l.state
    if st in ("OPEN_SELLABLE", "UNSETTLED"):          # stop armed (UNSETTLED: arms when sellable); stop-model + gap allowance
        if l.S is None or l.M is None: return None
        return l.q*max(l.M-l.S+G*l.M, G*l.M) + l.q*cx(l.S)       # M<=S would be EXIT_TRIGGERED: floor at gap term -> continuity at M=S
    if st == "EXIT_TRIGGERED":                        # stop crossed at EOD, exit at next open, not blocked
        return l.q*G*l.M + l.q*cx(l.M*(1-G))
    if st in ("BLOCKED_UNSETTLED", "BLOCKED_LOCK", "BLOCKED_NO_ROW", "FILLED_EXCEPT_ODD"):
        s = s_blk(l); return l.q*l.M*s + l.q*cx(l.M*(1-s))
    if st == "PENDING_BUY":
        if l.S is None or l.limit is None: return None
        return l.q*(l.limit-l.S+G*l.limit+cx(l.S))
    if st == "EXPIRED_UNRESOLVED":                    # no executable exit; headline mark already in E_mid; residual = write-off of marked value
        if l.marked_value is None: return None
        return l.q*l.marked_value
    raise ValueError(st)
if __name__ == "__main__":
    # continuity at M=S between OPEN_SELLABLE and EXIT_TRIGGERED (no heat relief when the stop is crossed)
    a = heat_term(Lot("OPEN_SELLABLE", 1000, 28_500.01, 28_500)); b = heat_term(Lot("EXIT_TRIGGERED", 1000, 28_500))
    assert abs(a-b) < 0.002*a, (a,b)
    # blocked >= exit_triggered >= 0, monotone in k
    bl = [heat_term(Lot("BLOCKED_LOCK", 1000, 27_000, 28_500, k=k)) for k in (1,2,3)]
    assert heat_term(Lot("EXIT_TRIGGERED",1000,27_000)) < bl[0] <= bl[1] <= bl[2]
    # unsettled lot in heat == sellable lot (stop model), but joint stress carries the horizon (not computed here)
    assert heat_term(Lot("UNSETTLED",1000,30_000,28_500)) == heat_term(Lot("OPEN_SELLABLE",1000,30_000,28_500))
    # pending buy equals planned loss at fill: equals OPEN_SELLABLE at M=limit
    p = heat_term(Lot("PENDING_BUY",1000,0,28_500,limit=30_000)); o = heat_term(Lot("OPEN_SELLABLE",1000,30_000,28_500)); assert abs(p-o) < 1e-6
    # UNKNOWN never 0
    assert heat_term(Lot("OPEN_SELLABLE",1000,30_000,None)) is None and heat_term(Lot("EXPIRED_UNRESOLVED",1000,10_000)) is None
    # sizing-engineer variant: unsettled at stress throttles entries: three consecutive-day buys, each 1%E stress-sized
    print("OPEN/UNSETTLED/PENDING terms (1,000 sh @30,000 stop 28,500):", round(o), " blocked k=2:", round(bl[1]), " exit_triggered@27,000:", round(heat_term(Lot('EXIT_TRIGGERED',1000,27_000))))
    print("all state tests pass")
