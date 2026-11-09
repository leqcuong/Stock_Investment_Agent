"""Synthetic R09 risk-engineer checks. No project data. Stdlib only."""
import hashlib, math
from dataclasses import dataclass, field
from datetime import date, timedelta

OPEN, CLOSE = 0, 1
CUTOVER = date(2022, 8, 25)           # trade-date cutover (ADR-002 verified table)

# ---------------- calendar ----------------
class Cal:
    def __init__(self, start, end, holidays=()):
        hol = set(holidays); d = start; self.s = []
        while d <= end:
            if d.weekday() < 5 and d not in hol: self.s.append(d)
            d += timedelta(1)
        self.ix = {d: i for i, d in enumerate(self.s)}
    def i(self, d): return self.ix[d]
    def d(self, i): return self.s[i]

# ---------------- 1. lot ledger ----------------
@dataclass
class Lot:
    lot_id: int; sym: str; qty: int; buy_i: int; elig: tuple     # elig=(session_idx, phase)
    reserved: int = 0; status: str = "OPEN"                      # OPEN | CLOSED

def eligibility(buy_date, buy_i, t2_phase="CLOSE"):
    """Earliest (session, phase) a lot may be sold on a daily bar."""
    if buy_date < CUTOVER: return (buy_i + 3, OPEN)              # old rule: T+3 session
    return (buy_i + 2, CLOSE) if t2_phase == "CLOSE" else (buy_i + 3, OPEN)

class Ledger:
    def __init__(self, cal, t2_phase="CLOSE"):
        self.cal, self.t2, self.lots, self.n = cal, t2_phase, [], 0
    def buy(self, sym, qty, d):
        self.n += 1; i = self.cal.i(d)
        self.lots.append(Lot(self.n, sym, qty, i, eligibility(d, i, self.t2))); return self.lots[-1]
    def total(self, sym): return sum(l.qty for l in self.lots if l.sym == sym and l.status == "OPEN")
    def sellable(self, sym, i, ph, broker_cap=None):
        q = sum(l.qty - l.reserved for l in self.lots
                if l.sym == sym and l.status == "OPEN" and l.elig <= (i, ph))
        return q if broker_cap is None else min(q, broker_cap)
    def sell_fifo(self, sym, q, i, ph):
        left = q
        for l in sorted(self.lots, key=lambda x: x.buy_i):
            if left == 0: break
            if l.sym == sym and l.status == "OPEN" and l.elig <= (i, ph):
                t = min(left, l.qty); l.qty -= t; left -= t
                if l.qty == 0: l.status = "CLOSED"
        assert left == 0, "oversell"

# ---------------- 2. unsettled proceeds queue ----------------
class Cash:
    def __init__(self, cash): self.settled, self.queue = cash, []   # queue: (usable_idx, amount)
    def sale(self, net, sale_i): self.queue.append((sale_i + 3, net))   # credit at s+2; usable at OPEN of s+3
    def roll(self, i):                                           # call at each session open
        k = [q for q in self.queue if q[0] <= i]
        self.queue = [q for q in self.queue if q[0] > i]
        self.settled += sum(a for _, a in k)
    def receivable(self): return sum(a for _, a in self.queue)

# ---------------- 3. pending-exit state machine ----------------
class Exit:
    def __init__(self, sym, target, trig_i, stop=None):
        self.sym, self.target, self.filled, self.trig_i, self.stop = sym, target, 0, trig_i, stop
        self.state, self.log, self.fills = "EXIT_TRIGGERED", [], []
        self.warning = True                                       # never cleared by a block
    def step(self, led, i, ph, bar, lock, fill_px, allow_close=True):
        if ph == CLOSE and not allow_close: return
        if bar is None: self.log.append((i, ph, "NO_BAR_CARRY")); return
        rem = self.target - self.filled
        if rem == 0: return
        av = led.sellable(self.sym, i, ph)
        if av == 0: self.state = "BLOCKED_UNSETTLED"
        elif lock in ("FLOOR", "INDET"): self.state = "BLOCKED_LOCK"      # no fill, no stop price
        else:
            q = min(rem, av); led.sell_fifo(self.sym, q, i, ph)
            self.filled += q; self.fills.append((i, ph, q, fill_px(bar, ph)))
            self.state = "FILLED" if self.filled == self.target else "ORDER_ELIGIBLE"
        self.log.append((i, ph, self.state))
    def expire_label(self):                                       # horizon/end-of-data: label only
        return "EXPIRED_UNRESOLVED" if self.state != "FILLED" else "FILLED"

# ---------------- 4. sequential reservation ----------------
def floor_lot(x, L=100): return int(math.floor(x / L + 1e-12)) * L
def prio_key(c, dt):
    h = hashlib.sha256(f"{dt}|{c['sym']}".encode()).hexdigest()
    return (-c["score"], c["risk_per_vnd"], -c["turnover"], h)

def reserve(cands, st, cfg, dt):
    """st: dict cash, E, heat_used, joint_used, name{sym:val}, sector{sec:val}. Mutates st."""
    out = []
    for c in sorted(cands, key=lambda c: prio_key(c, dt)):
        P, S = c["res_px"], c["stop"]
        cost_sh = P * (cfg["fee"] + cfg["slip"]) + S * (cfg["fee"] + cfg["tax"] + cfg["slip"])
        loss = P - S + cost_sh
        caps = {
            "RISK_TRADE": cfg["r_trade"] * st["E"] / loss,
            "RISK_STRESS": cfg["r_pos"] * st["E"] / (P * cfg["shock"]),
            "CASH": st["cash"] / (P * (1 + cfg["fee"] + cfg["slip"])),
            "NAME": (cfg["name"] * st["E"] - st["name"].get(c["sym"], 0)) / P,
            "SECTOR": (cfg["sector"] * st["E"] - st["sector"].get(c["sec"], 0)) / P,
            "LIQUIDITY": cfg["part"] * c["turnover"] / P,
            "HEAT": (cfg["heat"] * st["E"] - st["heat_used"]) / loss,
            "JOINT": (cfg["joint"] * st["E"] - st["joint_used"]) / (P * cfg["shock"])}
        raw_bind = min(caps, key=caps.get); raw = max(0.0, caps[raw_bind])
        q = floor_lot(raw)
        if q < 100:
            out.append(dict(sym=c["sym"], status="UNFUNDED", q=0, bind=raw_bind + ("_SUBLOT" if raw > 0 else ""),
                            raw=round(raw, 2))); continue
        val = q * P
        st["cash"] -= val * (1 + cfg["fee"] + cfg["slip"]); st["heat_used"] += q * loss
        st["joint_used"] += val * cfg["shock"]
        st["name"][c["sym"]] = st["name"].get(c["sym"], 0) + val
        st["sector"][c["sec"]] = st["sector"].get(c["sec"], 0) + val
        out.append(dict(sym=c["sym"], status="FUNDED" if q == floor_lot(min(caps["RISK_TRADE"], caps["RISK_STRESS"])) else "FUNDED_PARTIAL",
                        q=q, bind=raw_bind, raw=round(raw, 2), value=val))
    return out

# ---------------- 5. mark and liquidation band ----------------
def mark(q, last, stale_age, sigma_d, state, band, med_turn, cfg):
    mid = q * last
    if state == "DELISTED_UNRESOLVED": return mid, 0.0, ["NO_READY_MARKET"]
    days_liq = max(1, math.ceil(mid / max(1.0, cfg["part"] * med_turn)))
    blocked = {"BLOCKED_LOCK": cfg["lock_extra"], "BLOCKED_UNSETTLED": 1}.get(state, 0)
    n = stale_age + days_liq + blocked
    p_low = last * (1 - cfg["z"] * sigma_d * math.sqrt(n))
    if state == "BLOCKED_LOCK": p_low = min(p_low, last * (1 - band) ** cfg["lock_extra"])
    p_low = max(0.0, p_low)
    low = q * p_low * (1 - cfg["fee"] - cfg["tax"] - cfg["half_spread"])
    flags = (["STALE_MARK"] if stale_age >= cfg["stale_flag"] else []) + ([state] if state.startswith("BLOCKED") else [])
    return mid, low, flags

# ---------------- 6. costs ----------------
def sale_net(q, px, c):
    v = q * px
    return v - v * (c["commission"] + c["exchange"] + c["tax"] + c["slip"]), \
        dict(commission=v * c["commission"], exchange=v * c["exchange"], tax=v * c["tax"], slip=v * c["slip"])

# ---------------- 7. cash-flow-adjusted performance ----------------
def unit_series(eq_pre_flow, flows):
    """eq_pre_flow[t]=equity at close t BEFORE flow; flows[t]=deposit(+)/withdrawal(-) booked at close t."""
    nav = [1.0]; units = eq_pre_flow[0]; peak = 1.0; dd = [0.0]
    for t in range(1, len(eq_pre_flow)):
        u = eq_pre_flow[t] / units; nav.append(u)
        peak = max(peak, u); dd.append(1 - u / peak)
        f = flows.get(t, 0.0)
        if f: units += f / u
    return nav, dd


# ---------------- round-1: phase policy driver for exits ----------------
def exit_session(ex, led, i, bars, locks, px, allow_close_phase=False):
    """bars/locks: dict phase->bar/lock. OPEN is always tried. CLOSE only if allowed AND the OPEN was blocked by UNSETTLED
    (never as a fallback for a lock or a missing row)."""
    ex.step(led, i, OPEN, bars.get(OPEN), locks.get(OPEN, "NONE"), px)
    if allow_close_phase and ex.state == "BLOCKED_UNSETTLED" and ex.log and ex.log[-1][:2] == (i, OPEN):
        ex.step(led, i, CLOSE, bars.get(CLOSE), locks.get(CLOSE, "NONE"), px)
