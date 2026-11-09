import sys, math
from datetime import date
sys.path.insert(0, r"C:\Users\admin\AppData\Local\Temp\claude\31a536ebb6530439\aaee311c-70ee-465d-80cf-c95d3cf3e118\scratchpad\r09_risk")
from risk_sim import *

PH = {OPEN: "open", CLOSE: "close"}
def hdr(t): print("\n=== " + t)

# plain synthetic weekday calendar; Tet 2026 closures (public VSDC notice) for the holiday case
plain = Cal(date(2022, 8, 1), date(2022, 9, 30))
tet = Cal(date(2026, 2, 2), date(2026, 3, 13), [date(2026, 2, d) for d in range(16, 21)])

hdr("A10 old settled lot + new unsettled lot (2026 calendar, t2_phase=CLOSE)")
cal = Cal(date(2026, 6, 1), date(2026, 6, 30)); L = Ledger(cal)
L.buy("XYZ", 200, date(2026, 6, 1)); L.buy("XYZ", 100, date(2026, 6, 9))
for d, ph in [(date(2026, 6, 9), CLOSE), (date(2026, 6, 10), OPEN), (date(2026, 6, 11), CLOSE), (date(2026, 6, 12), OPEN)]:
    i = cal.i(d); print(d, PH[ph], "total", L.total("XYZ"), "sellable", L.sellable("XYZ", i, ph),
                       "| broker cap 150 ->", L.sellable("XYZ", i, ph, 150))
s = L.sellable("XYZ", cal.i(date(2026, 6, 12)), OPEN, 150); print("cap150 -> round lots", floor_lot(s), "odd", s % 100)
L.sell_fifo("XYZ", 250, cal.i(date(2026, 6, 12)), OPEN); print("FIFO sell 250 left", [(l.lot_id, l.qty, l.status) for l in L.lots])

hdr("Regime cutover: trade 2022-08-24 vs 2022-08-25 (synthetic weekday calendar)")
for cph in ("CLOSE", "OPEN"):
    L = Ledger(plain, cph)
    for d in (date(2022, 8, 24), date(2022, 8, 25)):
        l = L.buy("S", 100, d); print("t2_phase", cph, "buy", d, "->earliest", plain.d(l.elig[0]), PH[l.elig[1]])

hdr("Settle date after a holiday week (Tet 2026: closed 16-20 Feb)")
for dd in (date(2026, 2, 12), date(2026, 2, 13)):
    l = Ledger(tet).buy("S", 100, dd); print("buy", dd, "T+2 session", tet.d(l.elig[0]), "earliest", PH[l.elig[1]],
        "| conservative T+3 open:", tet.d(Ledger(tet, "OPEN").buy("S", 100, dd).elig[0]))
c = Cash(0.0); c.sale(1_000_000, tet.i(date(2026, 2, 12)))
print("sale 2026-02-12 net 1,000,000: usable at open of", tet.d(c.queue[0][0]), "(published T+2 settle = 2026-02-23)")

hdr("A11 stop crossed while shares cannot be sold (bought d0 open; stop breach at close d1)")
cal = Cal(date(2026, 6, 1), date(2026, 6, 30))
bars = {5: dict(o=96, c=90), 6: dict(o=89, c=88), 7: dict(o=87.5, c=86)}   # d2=idx5.. (June 3 = idx 2)
def run_a11(t2, allow_close):
    L = Ledger(cal, t2); L.buy("S", 300, date(2026, 6, 4)); b = cal.i(date(2026, 6, 4))     # buy idx 3
    ex = Exit("S", 300, b + 1, stop=95.0)
    px = lambda bar, ph: (bar["o"] if ph == OPEN else bar["c"])
    for k in (2, 3):
        for ph in (OPEN, CLOSE):
            bar = dict(o=(88 if k == 2 else 86), c=(87 if k == 2 else 85))
            ex.step(L, b + k, ph, bar, "NONE", px, allow_close)
    return ex
for t2, ac in (("CLOSE", True), ("OPEN", False)):
    ex = run_a11(t2, ac)
    print(f"t2_phase={t2} allow_close={ac}: log={[(i, PH[p], s) for i, p, s in ex.log]}")
    print("   fills (idx,phase,qty,px)=", [(i, PH[p], q, x) for i, p, q, x in ex.fills], "stop was", ex.stop,
          "| warning kept:", ex.warning, "| fill==stop?", any(x == ex.stop for *_, x in ex.fills))

hdr("A12 floor lock: no opposing liquidity for 3 sessions, position stays in equity/risk")
cfg = dict(part=0.001, z=1.64, lock_extra=2, stale_flag=5, fee=0.0003, tax=0.001, half_spread=0.002)
cal = Cal(date(2026, 6, 1), date(2026, 7, 15)); L = Ledger(cal); L.buy("LCK", 1000, date(2026, 6, 1))
ex = Exit("LCK", 1000, 7); px = lambda b, ph: b["c"]
price = 100.0; E_cash = 50_000.0
for k, d in enumerate(range(8, 12)):
    lock = "FLOOR" if k < 3 else "NONE"
    price0 = price; price = round(price * (0.93 if k < 3 else 0.97), 2)
    ex.step(L, d, OPEN, dict(c=price), lock, px)
    st = ex.state; q = L.total("LCK")
    mid, low, fl = mark(q, price0, 0, 0.03, st if st != "FILLED" else "NONE", 0.07, 5e9, cfg) if q else (0, 0, [])
    print(f"d{d} lock={lock:5} state={st:18} q_held={q:5} mid={mid:9.0f} low={low:9.0f} flags={fl}")

hdr("Stock stays locked beyond 10-session horizon (label censored, position persists)")
cal = Cal(date(2026, 6, 1), date(2026, 8, 31)); L = Ledger(cal); e0 = 0; L.buy("ZZZ", 2000, date(2026, 6, 1))
ex = Exit("ZZZ", 2000, e0 + 9); p = 100.0; rows = []
for d in range(e0 + 10, e0 + 26):
    p = round(p * 0.93, 2); ex.step(L, d, OPEN, dict(c=p), "FLOOR", px)
    if d in (e0 + 10, e0 + 15, e0 + 25):
        mid, low, fl = mark(L.total("ZZZ"), p, 0, 0.03, ex.state, 0.07, 5e9, cfg)
        rows.append((d, ex.state, L.total("ZZZ"), round(mid), round(low), fl))
for r in rows: print(r)
print("label status at horizon (entry+10):", ex.expire_label(), "| lots still open:", [(l.qty, l.status) for l in L.lots], "| filled:", ex.filled)
print("heat/stress input for blocked position uses q*(mark-P_low), not stop: per-share =", round(p - (p * (1 - 0.07) ** 2), 2), "vs stop distance n/a")

hdr("Stale marks: no-row / zero-volume days")
for age in (0, 1, 5, 20):
    mid, low, fl = mark(1000, 50.0, age, 0.025, "OPEN", 0.07, 5e9, cfg); print("age", age, "mid", mid, "low", round(low), fl)
print("delisted unresolved:", mark(1000, 50.0, 30, 0.025, "DELISTED_UNRESOLVED", 0.07, 5e9, cfg))

hdr("A17 zero commission: tax, exchange charge, slippage remain (sale 1,000 x 30,000)")
for name, c in (("zero-commission TCBS-like", dict(commission=0.0, exchange=0.0003, tax=0.001, slip=0.001)),
                ("naive 'zero cost'", dict(commission=0.0, exchange=0.0, tax=0.0, slip=0.0))):
    net, br = sale_net(1000, 30000, c); print(name, "net", round(net), {k: round(v) for k, v in br.items()})
print("check vs R03: 30,000,000 - 9,000 - 30,000 = 29,961,000 before slippage; minus slip 30,000 = 29,931,000")

hdr("A18 min permitted size below one lot (E=50m, loss/share 2,525 -> raw 99.01)")
raw = 0.005 * 50_000_000 / 2525; print("raw", round(raw, 3), "floor_lot ->", floor_lot(raw), "(never rounds up to 100)")
cfg_r = dict(fee=0.0003, tax=0.001, slip=0.001, r_trade=0.005, r_pos=0.01, shock=0.07, name=0.10, sector=0.20, part=0.001, heat=0.015, joint=0.03)
st = dict(cash=50e6, E=50e6, heat_used=0, joint_used=0, name={}, sector={})
P = 100_000; S = (1.0013 * P - 2525) / 0.9977
cand = [dict(sym="TNY", sec="X", score=1, res_px=P, stop=S, turnover=1e13, risk_per_vnd=(P - S) / P)]
iso = dict(cfg_r, r_pos=1.0, joint=1.0, name=1.0, sector=1.0, heat=1.0)
print("stop", round(S), "| result:", reserve(cand, st, iso, "2026-11-09"))
print("same with E=60m (raw>=100):", reserve(cand, dict(cash=60e6, E=60e6, heat_used=0, joint_used=0, name={}, sector={}), iso, "2026-11-09"))

hdr("A24 three simultaneous buys: cash (settled only), sector room, heat; sequential vs naive independent sizing")
def mk(sym, sec, score, px, stop, t=5e12): return dict(sym=sym, sec=sec, score=score, res_px=px, stop=stop, turnover=t, risk_per_vnd=(px - stop) / px)
cands = [mk("AAA", "BANK", .9, 50_000, 47_000, 5e12), mk("BBB", "BANK", .8, 40_000, 37_600, 5e12), mk("CCC", "TECH", .7, 30_000, 28_000, 5e12)]
def fresh():
    return dict(cash=120e6, E=1000e6, heat_used=2e6, joint_used=10.5e6, name={}, sector={"BANK": 130e6, "TECH": 20e6})
print("setup: E=1,000m, settled cash 120m, receivable 700m (not spendable), BANK exposure 130m (room 70m)")
r = reserve(cands, fresh(), cfg_r, "2026-11-09"); [print(" seq ", x) for x in r]
naive = 0
for c in cands:
    rr = reserve([c], fresh(), cfg_r, "2026-11-09")[0]; naive += rr.get("value", 0)
print(" naive independent sizing would commit", round(naive / 1e6, 1), "m vs settled cash 120m and BANK room 70m")
print(" reverse priority:"); [print("  ", x) for x in reserve([dict(c, score=-c["score"]) for c in cands], fresh(), cfg_r, "2026-11-09")]

hdr("Two signals, lot-rounding conflict (cash 100m): A 70,000 vs B 25,000")
cfg2 = dict(cfg_r, shock=0.01, r_trade=0.5, r_pos=0.5, heat=1.0, joint=1.0, name=1.0, sector=1.0)   # relax risk caps: isolate cash+lot
def st2(): return dict(cash=100e6, E=1000e6, heat_used=0, joint_used=0, name={}, sector={})
A = mk("AAA", "S1", .9, 70_000, 69_000, 5e12); B = mk("BBB", "S2", .8, 25_000, 24_500, 5e12)
r = reserve([A, B], st2(), cfg2, "d"); [print(" A first ", x) for x in r]
r = reserve([dict(A, score=.1), B], st2(), cfg2, "d"); [print(" B first ", x) for x in r]
s = st2(); reserve([A, B], s, cfg2, "d"); print(" stranded cash after A-first:", round(s["cash"] / 1e6, 3), "m (B needs", round(100 * 25_000 * 1.0013 / 1e6, 3), "m for one lot)")

hdr("Tie-break determinism: equal scores, ordering by salted hash, not alphabet")
t = [mk(s, "S", .5, 50_000, 48_000, 1e10) for s in ("AAA", "BBB", "CCC")]
for dt in ("2026-11-09", "2026-11-10"): print(dt, [c["sym"] for c in sorted(t, key=lambda c: prio_key(c, dt))])

hdr("A23 deposit during a drawdown (deposit 100m booked at close of t=2 after valuation)")
mkt = [None, -.05, -.0526315789, .02, -.03, .04]
pre = [100.0]; bal = [100.0]; flows = {2: 100.0}; level = 100.0
for t in range(1, 6):
    level *= (1 + mkt[t]); pre.append(level); bal.append(level)
    if t in flows: level += flows[t]; bal[-1] = level if False else bal[-1]
# naive balance series = equity AFTER flow booked at that close
naive = []; lvl = 100.0
for t in range(0, 6):
    if t > 0: lvl *= (1 + mkt[t])
    naive.append(lvl)
    if t in flows: lvl += flows[t]; naive[-1] = lvl
nav, dd = unit_series(pre, flows)
peak = 0; nd = []
for b in naive: peak = max(peak, b); nd.append(1 - b / peak)
print("t  naive_balance  naive_DD   unit_NAV  TWR_DD")
for t in range(6): print(f"{t}  {naive[t]:12.2f}  {nd[t]*100:7.2f}%  {nav[t]:8.4f}  {dd[t]*100:6.2f}%")
print("4%/6% rule at t=2 close: TWR DD", round(dd[2]*100, 2), "% -> halve risk (>=4) and pause (>=6)? ", dd[2] >= .06)
print("t=3: naive DD", round(nd[3]*100, 2), "% (false all-clear after deposit); TWR DD", round(dd[3]*100, 2), "%")
nav2, dd2 = unit_series([100.0, 100.0, 100.0], {1: -50.0})
print("withdrawal 50m in a flat market: naive balance 100->50 (naive DD 50%), TWR DD =", round(max(dd2) * 100, 2), "%")
def irr(cfs):
    f = lambda r: sum(a / (1 + r) ** t for t, a in cfs); lo, hi = -0.99, 1.0
    for _ in range(200):
        m = (lo + hi) / 2
        if f(m) > 0: lo = m
        else: hi = m
    return m
final = pre[-1] + 100.0 * 0 + (naive[-1] - pre[-1])
r = irr([(0, -100.0), (2, -100.0), (5, naive[-1])])
print(f"final balance {naive[-1]:.2f}; naive total return {naive[-1]/100-1:+.2%} (wrong: counts deposit as gain);"
      f" TWR {nav[-1]-1:+.2%}; money-weighted 5-day equivalent {(1+r)**5-1:+.2%}")
