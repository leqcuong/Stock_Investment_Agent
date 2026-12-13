"""Position sizing engine: the R10 reference implementation of handoff section 11, vendored without changes in behaviour.

Provenance: research/notes/R10_evidence/r10_sizing/sizing_ref.py (R10_findings 4.1). The app must not import from research/,
so this is a copy; tests/test_plans.py compares it with the research module on random inputs whenever that file is
present, so the two cannot drift silently. Change the rules in the research track first.

Money is integer VND, quantity integer shares, rates exact Fractions (no float in the sizing path). Budgets are floored,
losses and costs are ceiled, quantities are floored to the lot. An unknown input is never zero (CANNOT_ASSESS).
"""
from __future__ import annotations
from dataclasses import dataclass, field, replace
from fractions import Fraction as F
from math import floor, ceil
from typing import Optional, Dict, List, Tuple

BIG = 10 ** 15                      # "no limit" quantity
ORDER = ["HELD_NAME", "PLANNED", "STRESS", "CASH", "NAME", "SECTOR", "LIQUIDITY", "HEAT", "JOINT"]
BAND = {"HOSE": F(7, 100), "HNX": F(10, 100), "UPCOM": F(15, 100)}


def chain_shock(exchange: str, sessions: int = 3) -> F:
    """Compounded consecutive limit-down: 1-(1-band)^k. HOSE k=3: 0.195643 (handoff 20.3: 'about 19.56%')."""
    return 1 - (1 - BAND[exchange]) ** sessions


SQRT10_UP = F(31623, 10000)          # sqrt(10)=3.16228 rounded UP (never understate the shock)


def shock_of(exchange: str, sigma20: Optional[F], cfg) -> F:
    ch = chain_shock(exchange)
    if cfg.vol_m is None or sigma20 is None:
        return ch
    return min(max(ch, cfg.vol_m * sigma20 * SQRT10_UP), F(95, 100))


# ---------------------------------------------------------------- tick / rounding (raw prices only)
def tick(price: int, exchange: str = "HOSE") -> int:
    """HOSE equity tick: <10,000: 10; 10,000-49,950: 50; >=50,000: 100 (R03 S8, broker-documented; HNX 100, UPCoM 100: A)."""
    if exchange == "HOSE":
        return 10 if price < 10_000 else (50 if price < 50_000 else 100)
    return 100


def tick_up(p: F, ex: str = "HOSE") -> int:
    p = F(p); t = tick(ceil(p), ex)
    return ceil(p / t) * t


def tick_down(p: F, ex: str = "HOSE") -> int:
    p = F(p); t = tick(floor(p), ex)
    return max(0, floor(p / t) * t)


def floor_to_lot(x: int, lot: int) -> int:
    return (max(0, x) // lot) * lot


# ---------------------------------------------------------------- configuration (all editable research defaults)
@dataclass(frozen=True)
class Config:
    r_trade: F = F(5, 1000)          # 0.5% of equity, planned loss incl. costs
    r_stress: F = F(1, 100)          # 1% of equity under the selected scenario
    heat_cap: F = F(15, 1000)        # 1.5%
    joint_cap: F = F(3, 100)         # 3%
    name_cap: F = F(10, 100)
    sector_cap: Optional[F] = F(20, 100)   # None = disabled by the user (constraint NOT_APPLICABLE)
    participation: F = F(1, 1000)    # 0.1% of median-20 turnover
    lot: int = 100
    # tariff (A: placeholders, the broker tariff is era-versioned, R09 R-COST-3). min fee 0 = unknown/none.
    fee_buy_rate: F = F(15, 10000)
    fee_sell_rate: F = F(15, 10000)
    tax_rate: F = F(1, 1000)         # sale tax, charged on sale value (also at the stop exit)
    min_fee_buy: int = 0
    min_fee_sell: int = 0
    entry_slip_ticks: int = 1        # A: adverse ticks added to the entry (incl. impact evaluated at the cap)
    stop_slip_ticks: int = 1         # A: adverse ticks below the tick-rounded stop at the stop exit
    unsellable_uses_stress: bool = False     # round-1: default OFF (double counts with joint stress); option kept
    vol_m: Optional[F] = None                # stress analyst: s = max(chain, m*sigma20*sqrt(10)); None = chain only
    gap_allowance: F = F(0)                  # fraction of price added below the stop (EOD-latched stop: 25/1000, A)
    joint_agg: str = "ADDITIVE"              # ADDITIVE | CORR
    rho_same: F = F(1)
    rho_cross: F = F(1, 2)
    dd_scales_stress: bool = True            # round-1: the drawdown multiplier also scales the per-trade stress budget
    equity_tol: F = F(1, 200)                # component-vs-equity consistency tolerance (0.5%)
    heat_missing_stop: str = "UNKNOWN"       # "UNKNOWN" (default) or "STRESS"
    max_account_age_days: int = 3    # A
    max_mark_age_sessions: int = 5   # R09 R-STA-3
    max_price_age_sessions: int = 1  # A


# ---------------------------------------------------------------- inputs
@dataclass(frozen=True)
class Position:
    sym: str
    qty: int                         # odd lots allowed (imported holdings are preserved)
    mark: Optional[int]              # raw VND
    stop: Optional[int] = None
    themes: Optional[Tuple[str, ...]] = None
    state: str = "OPEN"              # OPEN | EXIT_TRIGGERED | BLOCKED_LOCK | BLOCKED_UNSETTLED ...
    sellable_qty: Optional[int] = None   # None = all of qty
    mark_age: int = 0
    exchange: str = "HOSE"
    sigma20: Optional[F] = None
    group: Optional[str] = None


@dataclass(frozen=True)
class Pending:                        # pending BUY order at the broker (user-reported), not a saved plan
    sym: str
    qty: int
    limit: int
    stop: Optional[int] = None
    themes: Optional[Tuple[str, ...]] = None
    exchange: str = "HOSE"
    sigma20: Optional[F] = None
    group: Optional[str] = None


@dataclass(frozen=True)
class Account:
    equity: Optional[int]                         # net of debt, E_mid; None = unknown (never 0)
    age_days: int = 0
    settled_cash: Optional[int] = None
    unsettled: Optional[Tuple[Tuple[Optional[int], int], ...]] = None   # (usable_session or None, amount)
    debt: Optional[int] = None                    # 0 = declared debt-free; None = unknown
    positions: Optional[Tuple[Position, ...]] = None   # () = declared empty; None = not imported
    pending: Optional[Tuple[Pending, ...]] = None      # () = declared none
    dd_multiplier: Optional[F] = F(1)             # 1, 1/2, 0 from the drawdown gate; None = unknown


@dataclass(frozen=True)
class Plan:
    sym: str
    exchange: str = "HOSE"
    entry_ref: Optional[int] = None     # planned entry price, RAW VND
    stop: Optional[int] = None          # invalidation, RAW VND
    price_basis: str = "RAW"            # RAW | RAW_ESTIMATED | ADJ_PROXY | RAW_UNRESOLVED
    price_age: int = 0
    themes: Optional[Tuple[str, ...]] = None
    exec_session: int = 0
    shock: Optional[F] = None           # explicit override; default shock_of(exchange, sigma20, cfg)
    sigma20: Optional[F] = None         # std of last 20 daily log returns (ratio; adjusted prices are fine)
    group: Optional[str] = None         # ICB level-2 group for the correlated joint aggregator


@dataclass(frozen=True)
class Market:
    median20_turnover: Optional[int] = None    # raw VND
    turnover_kind: str = "UNKNOWN"             # MATCHED | TOTAL | UNKNOWN
    median20_volume: Optional[int] = None      # raw shares (price-free; valid on adjusted data)


# ---------------------------------------------------------------- outputs
@dataclass
class C:                                # one constraint
    name: str
    state: str                          # KNOWN | UNKNOWN | STALE | NOT_APPLICABLE
    q_shares: Optional[int] = None      # exact share count before lot flooring
    q_lot: Optional[int] = None
    why: str = ""


@dataclass
class Result:
    status: str                         # OK | ZERO | CANNOT_ASSESS | INVALID_PLAN
    q_allowed: Optional[int]            # None = unavailable (never a fabricated number)
    completeness: str                   # COMPLETE | PROVISIONAL | UNAVAILABLE | HYPOTHETICAL
    binding: List[str] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)
    constraints: Dict[str, C] = field(default_factory=dict)
    valid: Dict[str, object] = field(default_factory=dict)      # outputs valid without account state
    known_upper_bound: Optional[int] = None                     # DIAGNOSTIC_NOT_A_SIZE


# ---------------------------------------------------------------- cost model
class Costs:
    def __init__(self, cfg: Config):
        self.c = cfg

    def buy_fee(self, value: int) -> int:
        return 0 if value <= 0 else max(self.c.min_fee_buy, ceil(self.c.fee_buy_rate * value))

    def sell_cost(self, value: int) -> int:          # sale fee + sale tax on the SALE value (also at a stop exit)
        return 0 if value <= 0 else max(self.c.min_fee_sell, ceil(self.c.fee_sell_rate * value)) + ceil(self.c.tax_rate * value)


def stop_exit(stop: int, ex: str, cfg: Config, ref: Optional[int] = None) -> int:
    """Assumed stop exit price: stop rounded DOWN to the tick, minus stop_slip_ticks, minus gap_allowance x ref price
    (EOD-latched stops exit at the next open, mean 2-2.6 pp below the stop: r10_stress), rounded DOWN again. A stop is not an exit price."""
    s = tick_down(stop, ex)
    x = F(s - cfg.stop_slip_ticks * tick(max(s, 1), ex))
    if ref is not None and cfg.gap_allowance:
        x -= cfg.gap_allowance * ref
    return tick_down(max(x, F(0)), ex)


def max_q(loss, budget: int, lot: int, upper: int) -> int:
    """Largest multiple of `lot` <= upper with loss(q) <= budget; loss must be non-decreasing in q."""
    if budget <= 0 or upper < lot:
        return 0
    lo, hi = 0, upper // lot
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if loss(mid * lot) <= budget:
            lo = mid
        else:
            hi = mid - 1
    return lo * lot


# ---------------------------------------------------------------- the algorithm
def size_position(plan: Plan, acct: Optional[Account], mkt: Market, cfg: Config = Config(),
                  mode: str = "PERSONAL") -> Result:
    cs = Costs(cfg); L = cfg.lot
    res = Result("CANNOT_ASSESS", None, "UNAVAILABLE")
    shock = plan.shock if plan.shock is not None else shock_of(plan.exchange, plan.sigma20, cfg)
    if plan.shock is None and cfg.vol_m is not None and plan.sigma20 is None: res.reasons.append("STRESS_VOL_UNKNOWN")
    unk = lambda n, w, st="UNKNOWN": res.constraints.__setitem__(n, C(n, st, why=w))
    known = lambda n, qs, w="": res.constraints.__setitem__(n, C(n, "KNOWN", qs, floor_to_lot(qs, L), w))

    # ---- A. outputs that never need account state ---------------------------------------------------
    if plan.entry_ref is not None and plan.stop is not None and plan.entry_ref > 0:
        res.valid["stop_dist_ratio"] = F(plan.entry_ref - plan.stop, plan.entry_ref)   # ratio: valid on adjusted prices too
    if plan.entry_ref is not None and plan.stop is not None and plan.stop >= plan.entry_ref:
        res.status, res.reasons = "INVALID_PLAN", ["STOP_NOT_BELOW_ENTRY"]
        res.completeness, res.q_allowed = "COMPLETE", 0
        return res
    # ---- B. price-level inputs ---------------------------------------------------------------------
    raw_ok = plan.price_basis in ("RAW", "RAW_ESTIMATED") and plan.entry_ref and plan.entry_ref > 0
    price_stale = plan.price_age > cfg.max_price_age_sessions
    Pf = Sx = Ss = None
    if raw_ok and plan.stop is not None and not price_stale:
        Pf = tick_up(plan.entry_ref, plan.exchange)
        Pf += cfg.entry_slip_ticks * tick(Pf, plan.exchange)
        Sx = stop_exit(plan.stop, plan.exchange, cfg, Pf)
        if Pf <= Sx:
            res.status, res.reasons = "INVALID_PLAN", ["STOP_NOT_BELOW_ENTRY"]
            res.completeness, res.q_allowed = "COMPLETE", 0
            return res
        Ss = tick_down(F(Pf) * (1 - shock), plan.exchange)
        res.valid["risk_per_share_price_only"] = Pf - Sx          # excludes fees/tax, which are not per-share constants
        res.valid["stress_per_share_price_only"] = Pf - Ss
    why_price = ("PRICE_BASIS_NOT_RAW" if not raw_ok else "PRICE_STALE" if price_stale else "NO_STOP")
    st_price = "STALE" if price_stale and raw_ok else "UNKNOWN"

    def loss_plan(q): return q * (Pf - Sx) + cs.buy_fee(q * Pf) + cs.sell_cost(q * Sx)
    def loss_str(q): return q * (Pf - Ss) + cs.buy_fee(q * Pf) + cs.sell_cost(q * Ss)
    def cash_need(q): return q * Pf + cs.buy_fee(q * Pf)

    def solve(loss, budget, upper=None):
        up = upper if upper is not None else max(L, budget // max(1, min(Pf - Sx, Pf - Ss)) + L)
        return max_q(loss, budget, 1, up)       # share-exact (lot=1); lot floor applied afterwards

    # ---- C. liquidity: market only, no account state ------------------------------------------------
    liq_cands = []
    if mkt.median20_volume is not None:
        liq_cands.append(floor(cfg.participation * mkt.median20_volume))            # price-free
    if mkt.median20_turnover is not None and Pf is not None and mkt.turnover_kind in ("MATCHED", "TOTAL"):
        liq_cands.append(floor(cfg.participation * mkt.median20_turnover / Pf))
    if liq_cands and (mkt.turnover_kind in ("MATCHED", "TOTAL") or mkt.median20_volume is not None):
        known("LIQUIDITY", min(liq_cands))
        if mkt.turnover_kind != "MATCHED":
            res.reasons.append("LIQ_BASIS_NOT_MATCHED_TURNOVER")      # provisional: never claim the matched test passed
    else:
        unk("LIQUIDITY", "NO_TURNOVER")

    # ---- D. account-dependent constraints -----------------------------------------------------------
    a = acct
    acct_ok = a is not None and a.equity is not None
    if a is None or a.equity is None:
        gw = "EQUITY_UNKNOWN"
    elif a.age_days > cfg.max_account_age_days:
        gw, acct_ok = "ACCOUNT_STALE", False
    elif a.debt is None:
        gw, acct_ok = "DEBT_UNKNOWN", False
    else:
        gw = ""
    gstate = "STALE" if gw == "ACCOUNT_STALE" else "UNKNOWN"
    E = a.equity if acct_ok else None
    pos = a.positions if a is not None else None
    pend = a.pending if a is not None else None
    existing_unknown = None
    if pos is not None:
        for p in pos:
            if p.mark is None or p.mark_age > cfg.max_mark_age_sessions:
                existing_unknown = "STALE_MARK" if p.mark is not None else "MARK_UNKNOWN"
    # existing exposure by name and theme (marks, odd lots included, pending buys included)
    name_val: Dict[str, int] = {}; theme_val: Dict[str, int] = {}; themes_missing = False
    if pos is not None and pend is not None and existing_unknown is None:
        for p in pos:
            v = p.qty * p.mark; name_val[p.sym] = name_val.get(p.sym, 0) + v
            if p.themes is None: themes_missing = True
            else:
                for t in p.themes: theme_val[t] = theme_val.get(t, 0) + v
        for o in pend:
            v = o.qty * o.limit; name_val[o.sym] = name_val.get(o.sym, 0) + v
            if o.themes is None: themes_missing = True
            else:
                for t in o.themes: theme_val[t] = theme_val.get(t, 0) + v

    # HELD_NAME (one position per name, R09): needs the holdings list
    if pos is None or pend is None:
        unk("HELD_NAME", "HOLDINGS_NOT_IMPORTED")
    else:
        held = any(p.sym == plan.sym and p.qty > 0 for p in pos) or any(o.sym == plan.sym for o in pend)
        known("HELD_NAME", 0 if held else BIG, "HELD" if held else "")

    # PLANNED (+ drawdown multiplier)
    if Pf is None: unk("PLANNED", why_price, st_price)
    elif not acct_ok: unk("PLANNED", gw, gstate)
    elif a.dd_multiplier is None: unk("PLANNED", "DRAWDOWN_STATE_UNKNOWN")
    else:
        b = floor(cfg.r_trade * a.dd_multiplier * E)
        known("PLANNED", solve(loss_plan, b), "DRAWDOWN_PAUSE" if a.dd_multiplier == 0 else "")
    # STRESS
    if Pf is None: unk("STRESS", why_price, st_price)
    elif not acct_ok: unk("STRESS", gw, gstate)
    elif cfg.dd_scales_stress and a.dd_multiplier is None: unk("STRESS", "DRAWDOWN_STATE_UNKNOWN")
    else:
        mm = a.dd_multiplier if cfg.dd_scales_stress else F(1)
        known("STRESS", solve(loss_str, floor(cfg.r_stress * mm * E)), "DRAWDOWN_PAUSE" if mm == 0 else "")
    # CASH
    if Pf is None: unk("CASH", why_price, st_price)
    elif not acct_ok: unk("CASH", gw, gstate)
    elif a.settled_cash is None or a.unsettled is None or pend is None: unk("CASH", "CASH_STATE_UNKNOWN")
    else:
        usable = a.settled_cash
        for sess, amt in a.unsettled:
            if sess is not None and sess <= plan.exec_session: usable += amt
            elif sess is None: res.reasons.append("UNSETTLED_EXCLUDED")   # timing unknown: excluded, size is provisional
        committed = sum(o.qty * o.limit + cs.buy_fee(o.qty * o.limit) for o in pend)
        avail = usable - committed
        known("CASH", solve(cash_need, avail, max(L, avail // Pf + L)) if avail > 0 else 0,
              f"avail={avail}")
    # NAME
    if Pf is None: unk("NAME", why_price, st_price)
    elif not acct_ok: unk("NAME", gw, gstate)
    elif pos is None or pend is None: unk("NAME", "HOLDINGS_NOT_IMPORTED")
    elif existing_unknown: unk("NAME", existing_unknown, "STALE" if existing_unknown == "STALE_MARK" else "UNKNOWN")
    else:
        head = floor(cfg.name_cap * E) - name_val.get(plan.sym, 0)
        known("NAME", max(0, head // Pf), f"headroom={head}")
    # SECTOR (every theme counted at full exposure)
    if cfg.sector_cap is None: res.constraints["SECTOR"] = C("SECTOR", "NOT_APPLICABLE", why="DISABLED")
    elif Pf is None: unk("SECTOR", why_price, st_price)
    elif not acct_ok: unk("SECTOR", gw, gstate)
    elif pos is None or pend is None: unk("SECTOR", "HOLDINGS_NOT_IMPORTED")
    elif existing_unknown: unk("SECTOR", existing_unknown, "STALE" if existing_unknown == "STALE_MARK" else "UNKNOWN")
    elif plan.themes is None or themes_missing: unk("SECTOR", "THEME_MAP_MISSING")
    else:
        cap = floor(cfg.sector_cap * E)
        known("SECTOR", min(max(0, (cap - theme_val.get(t, 0)) // Pf) for t in plan.themes))
    # HEAT and JOINT (existing risk from current marks). Round-1 rule, one coherent table:
    #   sellable OR unsettled lot with a live stop, mark > stop : (mark - S_exit) + exit costs     [stop model + gap allowance]
    #   EXIT_TRIGGERED / BLOCKED_* / mark <= stop              : stress loss from the mark         [stop is not an exit price]
    #   unsettled lot : stop model (default) -> its unsellable window is carried by JOINT (k sessions) and q_stress;
    #                   cfg.unsellable_uses_stress=True puts it at stress in HEAT too (double counts joint; option only)
    #   pending buy   : planned loss of the order (entry cost is not yet sunk)
    heat_used = joint_used = None; heat_unknown = False; items = []          # items: (stress loss, group) for the aggregator
    if pos is not None and pend is not None and existing_unknown is None and Pf is not None:
        heat_used = joint_used = 0
        for p in pos:
            ex = p.exchange; sh = shock_of(ex, p.sigma20, cfg)
            if cfg.vol_m is not None and p.sigma20 is None: res.reasons.append("STRESS_VOL_UNKNOWN")
            sq = p.qty if p.sellable_qty is None else min(p.qty, p.sellable_qty)
            Sm = tick_down(F(p.mark) * (1 - sh), ex)
            sp = lambda n, p=p, Sm=Sm: n * (p.mark - Sm) + cs.sell_cost(n * Sm)
            joint_used += sp(p.qty); items.append((sp(p.qty), p.group))
            if p.stop is None:
                if cfg.heat_missing_stop == "STRESS": heat_used += sp(p.qty)
                else: heat_unknown = True
                continue
            sx = stop_exit(p.stop, ex, cfg, p.mark)
            if p.state != "OPEN" or p.mark <= sx or (sq == 0 and cfg.unsellable_uses_stress):
                heat_used += sp(p.qty)                              # a stop is not an exit price
            else:
                prot = sq if cfg.unsellable_uses_stress else p.qty
                heat_used += prot * (p.mark - sx) + cs.sell_cost(prot * sx)
                if prot < p.qty: heat_used += sp(p.qty - prot)
        for o in pend:
            Sp = tick_down(F(o.limit) * (1 - shock_of(o.exchange, o.sigma20, cfg)), o.exchange)
            lo = o.qty * (o.limit - Sp) + cs.buy_fee(o.qty * o.limit) + cs.sell_cost(o.qty * Sp)
            joint_used += lo; items.append((lo, o.group))
            if o.stop is None:
                if cfg.heat_missing_stop == "STRESS": heat_used += lo
                else: heat_unknown = True
            else:
                sx = stop_exit(o.stop, o.exchange, cfg, o.limit)
                heat_used += o.qty * (o.limit - sx) + cs.buy_fee(o.qty * o.limit) + cs.sell_cost(o.qty * sx)
    if Pf is None: unk("HEAT", why_price, st_price); unk("JOINT", why_price, st_price)
    elif not acct_ok: unk("HEAT", gw, gstate); unk("JOINT", gw, gstate)
    elif pos is None or pend is None: unk("HEAT", "HOLDINGS_NOT_IMPORTED"); unk("JOINT", "HOLDINGS_NOT_IMPORTED")
    elif existing_unknown:
        st = "STALE" if existing_unknown == "STALE_MARK" else "UNKNOWN"
        unk("HEAT", existing_unknown, st); unk("JOINT", existing_unknown, st)
    else:
        if heat_unknown: unk("HEAT", "POSITION_STOP_UNKNOWN")
        else: known("HEAT", solve(loss_plan, floor(cfg.heat_cap * E) - heat_used), f"used={heat_used}")
        cap_j = floor(cfg.joint_cap * E)
        rho = lambda g1, g2: F(1) if (g1 is None or g2 is None) else (cfg.rho_same if g1 == g2 else cfg.rho_cross)
        A = sum(rho(g1, g2) * l1 * l2 for l1, g1 in items for l2, g2 in items)           # exact J^2 of the existing book
        res.valid["joint_used_additive"] = joint_used
        res.valid["joint_J2_corr"] = A                                                   # J = sqrt(A), display only
        if cfg.joint_agg == "ADDITIVE":
            known("JOINT", solve(loss_str, cap_j - joint_used), f"used={joint_used}")
        else:                                                                           # CORR: J^2(q) = A + 2 B n + n^2 <= cap^2
            B = sum(rho(plan.group, g) * l for l, g in items)
            up = max(L, cap_j // max(1, min(Pf - Sx, Pf - Ss)) + L) if cap_j > 0 else 0
            known("JOINT", max_q(lambda q: A + 2 * B * loss_str(q) + loss_str(q) ** 2, cap_j ** 2, 1, up) if cap_j > 0 else 0,
                  f"J2={A}")

    # equity vs components: equity INCLUDES receivables (unsettled sale proceeds) but q_cash spends only usable cash
    if (acct_ok and pos is not None and existing_unknown is None and a.settled_cash is not None
            and a.unsettled is not None and a.debt is not None):
        derived = sum(p.qty * p.mark for p in pos) + a.settled_cash + sum(x for _, x in a.unsettled) - a.debt
        res.valid["equity_derived"] = derived
        if abs(derived - E) > cfg.equity_tol * max(abs(E), 1): res.reasons.append("EQUITY_COMPONENT_MISMATCH")

    # ---- E. combine ---------------------------------------------------------------------------------
    cons = [res.constraints[n] for n in ORDER if n in res.constraints]
    res.valid["constraints_known"] = [c.name for c in cons if c.state == "KNOWN"]
    kn = [c for c in cons if c.state == "KNOWN"]
    bad = [c for c in cons if c.state in ("UNKNOWN", "STALE")]
    zero = [c for c in kn if c.q_lot == 0]
    if kn: res.known_upper_bound = min(c.q_lot for c in kn)
    if zero:                                              # min() is monotone: a known zero decides, unknowns cannot raise it
        res.status, res.q_allowed = "ZERO", 0
        res.binding = [c.name for c in zero]
        for c in zero:
            res.reasons.append(("ZERO_SUBLOT:" if (c.q_shares or 0) > 0 else "ZERO_EXHAUSTED:") + c.name)
        if bad: res.reasons.append("ZERO_DECIDED_DESPITE_UNKNOWN")
        res.completeness = "UNAVAILABLE" if bad else "COMPLETE"
    elif bad:
        res.status, res.q_allowed = "CANNOT_ASSESS", None
        res.reasons += [f"{c.state}:{c.name}:{c.why}" for c in bad]
        res.completeness = "UNAVAILABLE"
    else:
        qmin = min(c.q_lot for c in kn)
        res.status, res.q_allowed = "OK", qmin
        res.binding = [c.name for c in kn if c.q_lot == qmin]
        flags = {"LIQ_BASIS_NOT_MATCHED_TURNOVER", "UNSETTLED_EXCLUDED", "EQUITY_COMPONENT_MISMATCH", "STRESS_VOL_UNKNOWN"}
        res.completeness = "PROVISIONAL" if flags & set(res.reasons) else "COMPLETE"
    if mode == "HYPOTHETICAL":
        res.completeness = "HYPOTHETICAL"
    res.reasons = list(dict.fromkeys(res.reasons))
    return res


def hypothetical(plan: Plan, mkt: Market, cfg: Config, reference_equity: int) -> Result:
    """Size at a user-chosen reference equity: empty book, all cash, no debt. Never presented as the user's size."""
    acct = Account(equity=reference_equity, settled_cash=reference_equity, unsettled=(), debt=0,
                   positions=(), pending=(), dd_multiplier=F(1))
    return size_position(plan, acct, mkt, cfg, mode="HYPOTHETICAL")


def reserve_all(plans, acct: Account, mkts: Dict[str, Market], cfg: Config = Config()):
    """A24 sequential reservation: size in the caller's priority order, first-fit, no backtracking. Each funded plan is
    appended to the account as a Pending BUY so later plans see its cash, name/theme exposure, heat and joint stress.
    A saved plan is NOT a broker reservation (handoff 11): this runs at review time on a snapshot."""
    out, a = [], acct
    for pl in plans:
        r = size_position(pl, a, mkts[pl.sym], cfg)
        out.append(r)
        if r.status == "OK" and r.q_allowed and a.pending is not None:
            Pf = tick_up(pl.entry_ref, pl.exchange) + cfg.entry_slip_ticks * tick(tick_up(pl.entry_ref, pl.exchange), pl.exchange)
            a = replace(a, pending=tuple(a.pending) + (Pending(pl.sym, r.q_allowed, Pf, pl.stop, pl.themes, pl.exchange),))
    return out
