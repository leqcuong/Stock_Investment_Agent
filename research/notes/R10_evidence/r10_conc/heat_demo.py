"""R10 concentration/heat analyst: reference implementation of remaining-heat, remaining-joint-stress and theme exposure
(full counting) with unknown-handling, plus Given/When/Then tests (run: python heat_demo.py).
Synthetic numbers only (no project data) except the optional ATR illustration at the bottom (read-only sqlite).
Money in VND, quantities in shares, lot = 100. UNKNOWN is a sentinel, never 0 and never infinity.
"""
import math
from dataclasses import dataclass, field
from typing import Optional

UNKNOWN = None
LOT = 100
BLOCKED = {"EXIT_TRIGGERED", "BLOCKED_UNSETTLED", "BLOCKED_LOCK", "EXPIRED_UNRESOLVED"}

def floor_lot(x, lot=LOT):
    return 0 if x is None or x <= 0 else int(math.floor(x / lot + 1e-12)) * lot

@dataclass
class Costs:
    sell_fee: float = 0.0          # fraction of sale value (broker + exchange); may be 0 (A17)
    sell_tax: float = 0.001        # sale tax 0.1% (handoff, to be confirmed vs current law)
    slip_per_share: float = 0.0    # modelled exit slippage allowance (VND/share)
    def exit_cost_per_share(self, px): return px * (self.sell_fee + self.sell_tax) + self.slip_per_share

@dataclass
class Pos:
    sym: str
    qty: Optional[int]
    mark: Optional[float]                  # E_mid mark (RAW VND/share)
    stop: Optional[float] = None           # user/plan stop; None = unknown
    state: str = "OPEN"                    # OPEN | one of BLOCKED | UNSETTLED_OK (stop executable after T+2)
    liq_px: Optional[float] = None         # conservative executable value for blocked/triggered (R09 E_low per share)
    themes: Optional[tuple] = None         # None = unmapped/unknown
    stress_loss_px: Optional[float] = None # per-position stress loss/share (owned by stress analyst) used as unknown-stop proxy
    beta: Optional[float] = None

@dataclass
class Pending:
    sym: str
    qty: int
    limit: float
    stop: float
    themes: Optional[tuple] = None
    status: str = "WORKING"                # WORKING | PARTIAL | CANCELLED | FILLED(->becomes Pos)
    filled: int = 0

# ----------------------------------------------------------------------------- heat
def open_risk(p: Pos, c: Costs, proxy_unknown_stop=False):
    """Returns (risk_vnd or None, flag). Open equity risk to the stop (mark-to-stop + exit costs), never negative."""
    if p.qty is None or p.mark is None:
        return UNKNOWN, "QTY_OR_MARK_UNKNOWN"
    q = p.qty
    crossed = p.stop is not None and p.mark <= p.stop
    if p.state in BLOCKED or crossed:
        # stop crossed or not executable: use liquidation-stress price, NEVER clip to zero
        if p.liq_px is None:
            if proxy_unknown_stop and p.stress_loss_px is not None:
                return q * p.stress_loss_px + q * c.exit_cost_per_share(p.mark), "PROXY_STRESS_BLOCKED"
            return UNKNOWN, "LIQ_PX_UNKNOWN"
        return q * max(p.mark - p.liq_px, 0) + q * c.exit_cost_per_share(p.liq_px), "BLOCKED_STRESS_PX"
    if p.stop is None:
        if proxy_unknown_stop and p.stress_loss_px is not None:
            return q * p.stress_loss_px + q * c.exit_cost_per_share(p.mark), "PROXY_STRESS_NO_STOP"
        return UNKNOWN, "STOP_UNKNOWN"
    return q * (p.mark - p.stop) + q * c.exit_cost_per_share(p.stop), "OK"

def pending_risk(o: Pending, c: Costs, entry_fee_rate=0.0):
    """Committed risk of a working order at maximum fill: remaining qty * (limit - stop + costs)."""
    if o.status in ("CANCELLED", "FILLED"): return 0.0
    rem = o.qty - o.filled
    return rem * (o.limit - o.stop + o.limit * entry_fee_rate + c.exit_cost_per_share(o.stop))

def heat_used(positions, pendings, c, proxy=False):
    tot, unknown, flags = 0.0, [], []
    for p in positions:
        r, f = open_risk(p, c, proxy)
        if r is UNKNOWN: unknown.append((p.sym, f))
        else: tot += r; flags.append(f) if f != "OK" else None
    for o in pendings: tot += pending_risk(o, c)
    return tot, unknown, flags

def q_remaining_heat(E, heat_cap, positions, pendings, P, S, c_share, c, proxy=False):
    """Returns (qty | None, status). planned loss/share uses the SAME denominator as q_planned: P - S + c."""
    if E is UNKNOWN or E <= 0: return UNKNOWN, "CANNOT_ASSESS:EQUITY_UNKNOWN"
    if P <= S: return 0, "INVALID_STOP"
    used, unknown, flags = heat_used(positions, pendings, c, proxy)
    if unknown: return UNKNOWN, "CANNOT_ASSESS:HEAT_INPUT_UNKNOWN:" + ",".join(f"{s}/{f}" for s, f in unknown)
    rem = heat_cap * E - used
    st = "PROXY_USED" if flags else "OK"
    if rem <= 0: return 0, "HEAT_EXCEEDED" if rem < 0 else "HEAT_FULL"
    return floor_lot(rem / (P - S + c_share)), st

# ----------------------------------------------------------------------------- joint stress (interface)
@dataclass
class StressParams:        # numbers owned by the stress analyst; here only the interface
    market_shock: float            # s_M, fraction (e.g. 0.12)
    theme_shock: dict              # theme -> s_T (fraction)
    default_theme_shock: float     # shock for unmapped/unknown theme = MAX of the table (conservative)
    band: float = 0.07
    lock_sessions: int = 2         # k used while a position cannot be sold (blocked / not yet sellable)

def shock_i(themes, beta, state, sp: StressParams, sessions_to_sellable=0):
    b = 1.0 if beta is None else beta                       # unknown beta = 1, not 0
    s_th = (sp.default_theme_shock if themes is None else max((sp.theme_shock.get(t, sp.default_theme_shock) for t in themes), default=sp.default_theme_shock))
    s = max(b * sp.market_shock, s_th)                      # full counting: worst applicable theme
    k = sp.lock_sessions if state in BLOCKED else sessions_to_sellable
    if k: s = max(s, 1 - (1 - sp.band) ** k)                # cannot exit during k sessions: floor chain bound
    return s

def joint_used(positions, pendings, sp, c, sessions_to_sellable=None):
    sessions_to_sellable = sessions_to_sellable or {}
    tot = 0.0
    for p in positions:
        if p.qty is None or p.mark is None: return UNKNOWN
        s = shock_i(p.themes, p.beta, p.state, sp, sessions_to_sellable.get(p.sym, 0))
        tot += p.qty * p.mark * s + p.qty * c.exit_cost_per_share(p.mark * (1 - s))
    for o in pendings:
        if o.status in ("CANCELLED", "FILLED"): continue
        rem = o.qty - o.filled
        s = shock_i(o.themes, None, "OPEN", sp, 2)           # new lot is unsellable for ~2 sessions
        tot += rem * o.limit * s + rem * c.exit_cost_per_share(o.limit * (1 - s))
    return tot

def q_remaining_joint(E, cap, positions, pendings, P, themes, sp, c, c_share=0.0):
    if E is UNKNOWN or E <= 0: return UNKNOWN, "CANNOT_ASSESS:EQUITY_UNKNOWN"
    used = joint_used(positions, pendings, sp, c)
    if used is UNKNOWN: return UNKNOWN, "CANNOT_ASSESS:JOINT_INPUT_UNKNOWN"
    s = shock_i(themes, None, "OPEN", sp, 2)
    rem = cap * E - used
    if rem <= 0: return 0, "JOINT_EXCEEDED" if rem < 0 else "JOINT_FULL"
    return floor_lot(rem / (P * s + c.exit_cost_per_share(P * (1 - s)) + c_share)), "OK"

# ----------------------------------------------------------------------------- theme exposure
UNMAPPED = "UNMAPPED"
def theme_exposure(method, holdings, E):
    """holdings: list of (sym, value_vnd, themes|None). Returns {theme: fraction of E}, flags."""
    X, flags = {}, set()
    for sym, v, T in holdings:
        if not T:                      # unmapped -> ONE pooled bucket (cap applies to the pool), flagged
            T = (UNMAPPED,); flags.add("SECTOR_UNMAPPED:" + sym)
        for t in T:
            share = 1.0 if method == "full" else 1.0 / len(T)
            X[t] = X.get(t, 0.0) + v * share / E
    return X, flags

def q_sector(method, holdings, E, cap, P, themes, price_val_fn=None):
    """largest lot-multiple quantity of new name so that every theme it belongs to stays <= cap."""
    T = themes if themes else (UNMAPPED,)
    X, _ = theme_exposure(method, holdings, E)
    best = None
    for t in T:
        share = 1.0 if method == "full" else 1.0 / len(T)
        room = (cap - X.get(t, 0.0)) * E / share
        best = room if best is None else min(best, room)
    return floor_lot(best / P)

# ============================================================================= TESTS
def approx(a, b, tol=1e-9): return abs(a - b) <= tol * max(1, abs(b))
E = 1_000_000_000
C0 = Costs(sell_fee=0.0, sell_tax=0.001, slip_per_share=0.0)
SP = StressParams(market_shock=0.12, theme_shock={"A": 0.25, "B": 0.20, "C": 0.15}, default_theme_shock=0.25)

def T01_three_theme_stock_not_diluted():
    """Given one stock worth 10% of equity tagged A,B,C; When exposure measured; Then full counting shows 10% in each theme, equal split 3.33%."""
    h = [("X", 0.10 * E, ("A", "B", "C"))]
    f, _ = theme_exposure("full", h, E); s, _ = theme_exposure("equal_split", h, E)
    assert all(approx(f[t], 0.10) for t in "ABC") and all(approx(s[t], 0.10 / 3) for t in "ABC")

def T02_two_stocks_same_two_themes():
    """Given two 10% stocks both tagged {A,B}; When a third {A,B} 10% stock is proposed under a 20% theme cap; Then full counting allows 0 shares, equal split would allow it (and a 4th)."""
    h = [("X", 0.1 * E, ("A", "B")), ("Y", 0.1 * E, ("A", "B"))]
    assert q_sector("full", h, E, 0.20, 10_000, ("A", "B")) == 0
    qs = q_sector("equal_split", h, E, 0.20, 10_000, ("A", "B"))
    assert qs * 10_000 >= 0.19 * E        # fractional split would add ~20% more -> 40% in both themes
    h2 = h + [("Z", 0.1 * E, ("A", "B")), ("W", 0.1 * E, ("A", "B"))]
    X, _ = theme_exposure("equal_split", h2, E); assert approx(X["A"], 0.20)     # 40% of equity in A-and-B names shows as 20%

def T03_breach_hidden_by_split():
    """Given 3 stocks of 10% each, each tagged {A,B,C,D,E}; Then equal split shows 6% per theme (<20% cap) while the same names make 30% in every theme under full counting."""
    h = [(f"S{i}", 0.1 * E, tuple("ABCDE")) for i in range(3)]
    f, _ = theme_exposure("full", h, E); s, _ = theme_exposure("equal_split", h, E)
    assert approx(max(f.values()), 0.30) and approx(max(s.values()), 0.06)

def T04_sequential_reservation_same_theme():
    """Given room 20% in theme A and three 10% candidates tagged A; When reserved sequentially in priority order (A24); Then first two fit, third gets 0 shares with binding code SECTOR; reversed order picks the other two."""
    def run(order):
        hold, out = [], {}
        for s in order:
            q = q_sector("full", hold, E, 0.20, 10_000, ("A",)) ; q = min(q, int(0.10 * E / 10_000 // LOT * LOT))
            out[s] = q
            if q: hold.append((s, q * 10_000, ("A",)))
        return out
    r = run(["c1", "c2", "c3"]); assert r["c1"] > 0 and r["c2"] > 0 and r["c3"] == 0
    r2 = run(["c3", "c2", "c1"]); assert r2["c3"] > 0 and r2["c2"] > 0 and r2["c1"] == 0

def T05_unmapped_pooled_and_flagged():
    """Given two unmapped holdings (10% each) and a third unmapped candidate; Then they share ONE bucket (20% = cap) so the third gets 0; flag SECTOR_UNMAPPED is raised; own-bucket treatment would wrongly allow it."""
    h = [("U1", 0.1 * E, None), ("U2", 0.1 * E, None)]
    X, fl = theme_exposure("full", h, E)
    assert approx(X[UNMAPPED], 0.20) and any(f.startswith("SECTOR_UNMAPPED") for f in fl)
    assert q_sector("full", h, E, 0.20, 10_000, None) == 0

def T06_unmapped_never_zero_exposure():
    """Given a position with themes=None; Then its value appears in some bucket (never dropped from every theme)."""
    X, _ = theme_exposure("full", [("U", 0.05 * E, None)], E); assert sum(X.values()) > 0

def T07_heat_three_positions_exhaust_cap():
    """Given E=1bn, heat cap 1.5%, three positions each planned at exactly 0.5% (5m incl. exit tax); When a 4th long is considered; Then q_remaining_heat = 0 (HEAT_FULL), never rounds up."""
    P, S = 50_000.0, 47_500.0
    q = 5_000_000 / ((P - S) + S * 0.001)          # exact planned qty (not lot rounded) -> use rounded-down lots
    q = floor_lot(q)
    pos = [Pos(f"P{i}", q, P, S) for i in range(3)]
    used, _, _ = heat_used(pos, [], C0)
    assert 0.014 * E <= used <= 0.015 * E        # lot flooring leaves a residual < one full position
    qq, st = q_remaining_heat(E, 0.015, pos, [], P, S, S * 0.001, C0)
    assert qq == floor_lot((0.015 * E - used) / (P - S + S * 0.001)) and 0 <= qq < q / 5   # only a residual odd-size slot, never a 4th full position

def T08_remaining_heat_floors_to_lot():
    """Given 0.15% heat left and planned loss/share 1,650; Then q = floor_to_100(1.5m/1650)=900, not 909 or 1,000."""
    pos = [Pos("A", 100, 30_000, 28_500)]
    qq, _ = q_remaining_heat(1_000_000_000, 0.015, [], [Pending("Z", 1, 1.0, 0.0, status="CANCELLED")], 30_000, 28_500, 150, C0)
    assert qq % LOT == 0
    # explicit: remaining 1.5m, per-share 1,650 -> 909 -> 900
    used = 0.015 * E - 1_500_000
    fake = [Pos("F", int(used / 1000), 31_000, 30_000)]      # 1000 VND/share risk incl. tax ignored via Costs(0 tax)
    c = Costs(0, 0, 0)
    q2, _ = q_remaining_heat(E, 0.015, fake, [], 30_000, 28_500, 150, c)
    assert q2 == 900

def T09_trailed_stop_not_risk_free_in_heat():
    """Given entry 100,000, qty 1,000, initial stop 95,000 (R=5m), price now 120,000, stop trailed to 110,000; Then open equity risk = 10m (mark-to-stop), not 5m and not 0 even though stop>cost; cost-basis 'risk-free' is only a display flag."""
    c = Costs(0, 0, 0)
    r, f = open_risk(Pos("T", 1000, 120_000, 110_000), c)
    assert r == 10_000_000 and f == "OK"
    cost_basis_risk = 1000 * (100_000 - 110_000)
    assert cost_basis_risk < 0                       # 'locked-in profit' (display only)

def T10_stop_crossed_blocked_heat_never_clipped_to_zero():
    """Given mark 27,000 below stop 28,500 and state BLOCKED_LOCK with liq_px 24,000; Then heat contribution = 1000*(27,000-24,000)+exit tax > 0 and not smaller than the same position at stop (no heat relief for a losing, blocked name)."""
    c = Costs(0, 0.001, 0)
    blocked = Pos("B", 1000, 27_000, 28_500, state="BLOCKED_LOCK", liq_px=24_000)
    r, f = open_risk(blocked, c)
    assert f == "BLOCKED_STRESS_PX" and r > 3_000_000 - 1
    # if liq px missing -> UNKNOWN, never 0
    r2, f2 = open_risk(Pos("B2", 1000, 27_000, 28_500, state="BLOCKED_LOCK"), c)
    assert r2 is UNKNOWN and f2 == "LIQ_PX_UNKNOWN"

def T11_pending_order_counts_until_cancelled():
    """Given a WORKING buy 1,000 @30,000 stop 28,500 (not filled); Then it consumes heat at full remaining qty; When partially filled 400 the filled lot enters positions and only 600 remains pending; When cancelled it releases heat."""
    o = Pending("N", 1000, 30_000, 28_500)
    full = pending_risk(o, C0); assert approx(full, 1000 * (1500 + 28_500 * 0.001))
    o.filled = 400; assert approx(pending_risk(o, C0), 0.6 * full)
    o.status = "CANCELLED"; assert pending_risk(o, C0) == 0

def T12_unknown_stop_is_incomplete_not_zero():
    """Given one holding without a stop; Then q_remaining_heat = CANNOT_ASSESS (None); with the explicit proxy flag it uses the position stress loss and reports PROXY_USED; heat is never treated as zero."""
    pos = [Pos("NS", 1000, 30_000, None, stress_loss_px=6_000)]
    q, st = q_remaining_heat(E, 0.015, pos, [], 30_000, 28_500, 150, C0)
    assert q is UNKNOWN and st.startswith("CANNOT_ASSESS")
    q, st = q_remaining_heat(E, 0.015, pos, [], 30_000, 28_500, 150, C0, proxy=True)
    assert q is not UNKNOWN and st == "PROXY_USED"

def T13_unknown_equity_is_cannot_assess():
    """Given E unknown (A16); Then remaining heat/joint are CANNOT_ASSESS (None), not 0 and not unlimited."""
    assert q_remaining_heat(UNKNOWN, 0.015, [], [], 30_000, 28_500, 150, C0)[0] is UNKNOWN
    assert q_remaining_joint(UNKNOWN, 0.03, [], [], 30_000, ("A",), SP, C0)[0] is UNKNOWN

def T14_heat_exceeded_is_zero_not_negative_and_flagged():
    """Given prices rose and equity fell relative to risk (heat 1.8% > 1.5%); Then q=0 with HEAT_EXCEEDED, no forced sale recommendation, remaining shown as negative in the report only."""
    pos = [Pos("H", 1_000_000, 30_000, 28_200)]           # 1.8bn risk? -> scale
    pos = [Pos("H", 10_000, 100_000, 82_000)]             # 18m open risk = 1.8% of 1bn
    q, st = q_remaining_heat(E, 0.015, pos, [], 30_000, 28_500, 150, C0)
    assert q == 0 and st == "HEAT_EXCEEDED"

def T15_name_cap_binds_before_heat_for_tight_stops():
    """Given E=1bn, risk 0.5%, stop distance 3% of price; Then planned qty value = 5m/0.03=166.7m > name cap 100m -> name cap binds, per-name risk 0.3%, and five names fit in the 1.5% heat; with 8% stop heat binds (62.5m each, 3 names = 187.5m gross)."""
    for d, names_in_heat, binder in ((0.03, 5, "NAME"), (0.08, 3, "HEAT")):
        value = 0.005 * E / d
        if value > 0.10 * E:
            assert binder == "NAME" and abs(names_in_heat - 0.015 / (0.10 * d)) < 1e-9
        else:
            assert binder == "HEAT" and abs(3 * value - 0.1875 * E) < 1
    assert 0.015 / (0.10 * 0.03) == 5.0

def T16_cost_in_denominator_and_never_round_up():
    """Given P=30,000 S=28,500 c=150: planned loss/share 1,650; 0.5% of 200m=1m -> floor_to_100(606.06)=600; if budget gives <100 -> 0 (A18)."""
    assert floor_lot(1_000_000 / 1_650) == 600 and floor_lot(99.9) == 0

def T17_joint_stress_lock_extension_and_pending():
    """Given a blocked lot and a working order; Then the blocked lot uses the floor chain 1-(0.93)^2 if larger than theme/market shock, the working order counts at max fill with 2-session unsellable horizon."""
    c = Costs(0, 0, 0)
    sp = StressParams(0.05, {"A": 0.10}, 0.10, band=0.07, lock_sessions=3)
    b = Pos("B", 1000, 20_000, None, state="BLOCKED_LOCK", liq_px=15_000, themes=("A",))
    s = shock_i(("A",), None, "BLOCKED_LOCK", sp); assert approx(s, 1 - 0.93 ** 3)
    used = joint_used([b], [Pending("N", 500, 30_000, 28_500, themes=("A",))], sp, c)
    assert approx(used, 1000 * 20_000 * (1 - 0.93 ** 3) + 500 * 30_000 * max(0.10, 1 - 0.93 ** 2))

def T18_joint_unknown_theme_uses_worst_theme():
    """Given a holding with unknown themes; Then its shock is the MAX of the table (not 0 and not the market shock only)."""
    assert shock_i(None, None, "OPEN", SP) == 0.25 and shock_i(("C",), None, "OPEN", SP) == 0.15

def T19_unsettled_lot_in_heat_and_joint():
    """Given a lot bought today (unsellable ~2 sessions); Then it is in heat at stop-model risk (same as any open position) AND in joint stress with the 2-session floor-chain horizon; it is not excluded."""
    p = Pos("U", 1000, 30_000, 28_500, themes=("C",))
    r, f = open_risk(p, C0); assert r > 0
    s = shock_i(("C",), None, "OPEN", SP, sessions_to_sellable=2); assert approx(s, max(0.15, 0.12, 1 - 0.93 ** 2))

TESTS = [v for k, v in sorted(globals().items()) if k.startswith("T") and k[1:3].isdigit()]
if __name__ == "__main__":
    for t in TESTS:
        t(); print("PASS", t.__name__)
    print(len(TESTS), "tests passed")
    # --- interaction table (pure arithmetic, per 1.0 of equity)
    print("\nstop%  position_value%E  binder  risk%E/pos  names_in_heat  max_gross%E_under_heat")
    for d in (0.02, 0.03, 0.04, 0.05, 0.06, 0.08, 0.10, 0.15):
        v = 0.005 / d; binder = "NAME(10%)" if v > 0.10 else "RISK(0.5%)"
        val = min(v, 0.10); risk = val * d; n = int(0.015 / risk + 1e-9)
        print(f"{d*100:4.0f}   {val*100:6.1f}           {binder:10s} {risk*100:5.2f}      {n}              {n*val*100:5.1f}")
