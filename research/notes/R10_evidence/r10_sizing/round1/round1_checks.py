"""R10 round-1 checks for the sizing engineer. Run from r10_sizing: python round1/round1_checks.py"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fractions import Fraction as F
from math import floor
from sizing_ref import *

DEF = Config()                     # default tariff 0.15%/0.15%/0.1% tax, 1 tick slips, lot 100
PRICES = [10_000, 20_000, 30_000, 50_000, 80_000, 120_000, 200_000]     # I: stylised raw-price grid (no raw price series exists locally)
GRID = [100_000_000, 500_000_000, 2_000_000_000]

def stop_of(P, pct): return tick_down(F(P) * (100 - pct) / 100)

print("=== CHECK 1: stress shock size x equity grid (stop 5%, default tariff, cap = 0.1% x VND40bn = VND40m; entry 50,000 for the detail columns)")
variants = [("flat chain 19.56%", dict(), None), ("vol sigma=2.3% (m=4: 29.1%)", dict(vol_m=F(4)), F(23, 1000)),
            ("vol sigma=3.5% (m=4: 44.3%)", dict(vol_m=F(4)), F(35, 1000))]
mk = Market(median20_turnover=40_000_000_000, turnover_kind="MATCHED")
print(f"{'shock':<28}{'E':>7} {'q@50k':>6} {'pos%E':>6} {'binding':<18}{'max invested % (3% joint)':>26}{'ZERO share over price grid':>28}")
for name, kw, sg in variants:
    cfg = Config(**kw)
    for E in GRID:
        r = hypothetical(Plan("X", entry_ref=50_000, stop=stop_of(50_000, 5), themes=("T",), sigma20=sg), mk, cfg, E)
        pf = tick_up(50_000) + tick(tick_up(50_000))
        inv = r.constraints["JOINT"].q_shares * pf / E * 100
        zeros = 0
        for P in PRICES:
            rr = hypothetical(Plan("X", entry_ref=P, stop=stop_of(P, 5), themes=("T",), sigma20=sg), mk, cfg, E)
            zeros += rr.q_allowed == 0
        print(f"{name:<28}{E/1e6:>6.0f}m {r.q_allowed:>6} {r.q_allowed*pf/E*100:>6.2f} {'+'.join(r.binding):<18}{inv:>26.2f}{zeros:>20}/{len(PRICES)} = {zeros/len(PRICES)*100:.0f}%")
print("(max invested % = joint cap / stress loss per unit of value, i.e. how much of equity can be held across ALL names if every name is at the same shock, additive)")

print("\n=== CHECK 2: handoff example P=30,000 E=200m c=150 flat, stop 28,500 (5% below), stress 20%")
P, S, E, c = 30_000, 28_500, 200_000_000, 150
fl = lambda x: (x // 100) * 100
g = 750
rows = [("handoff (stop + c)", P - S + c), ("+ gap allowance 2.5% P (EOD-latched stop)", P - S + c + g)]
print("flat-c arithmetic (A: c = 150 as in handoff 20.3):")
for n, l in rows:
    print(f"  planned loss/sh {n:<44} {l:>6}  q_planned = {fl(1_000_000 // l)} (raw {1_000_000 // l})")
sl = int(P * 0.2) + c
print(f"  stress loss/sh (20% + c)                                     {sl:>6}  q_stress  = {fl(2_000_000 // sl)} (raw {2_000_000 // sl})  -> binds either way")
print("existing 300-sh lot of another name, mark 30,000, stop 28,500, exit cost 75/sh; heat cap 1.5% = 3,000,000; remaining q for the new name uses its planned loss/sh:")
M, n_ = 30_000, 300
states = [("OPEN sellable or unsettled, stop model", n_ * (M - S + 75)),
          ("OPEN, stop model + gap allowance 750", n_ * (M - S + 75 + g)),
          ("unsettled at stress (my round-0 G8: 20%)", n_ * (int(M * .2) + 75)),
          ("EXIT_TRIGGERED / BLOCKED (stress from mark)", n_ * (int(M * .2) + 75))]
for n, h in states:
    for ln, l in rows:
        rem = 3_000_000 - h
        print(f"  {n:<46} heat={h:>9,}  remaining={rem:>9,}  new-name q_heat ({ln[:12]}) = {fl(max(0, rem) // l)}")
print("\nImplementation, default tariff + 1 tick slips (real cost functions), same example, no existing book:")
for gap in (F(0), F(25, 1000)):
    cfg = Config(gap_allowance=gap)
    r = hypothetical(Plan("X", entry_ref=30_000, stop=28_500, shock=F(1, 5), themes=("T",)), Market(10**12, "MATCHED"), cfg, 200_000_000)
    print(f"  gap_allowance={float(gap):.3f}: PLANNED {r.constraints['PLANNED'].q_shares}->{r.constraints['PLANNED'].q_lot}, STRESS {r.constraints['STRESS'].q_shares}->{r.constraints['STRESS'].q_lot}, q_allowed={r.q_allowed} {r.binding}")

print("\n=== CHECK 3: joint stress aggregator (E=500m, new: P=100,000 stop 5%, chain shock; n existing names each q=200 sh, stress 3.92m = 0.78% E)")
print(f"{'existing':<26}{'additive q':>11}{'corr .5 q':>11}{'rho 0 q':>9}{'  J_add%':>8}{'J_corr%':>8}")
ex = lambda n, same: tuple(Position(f"S{i}", 200, 100_000, 95_000, themes=(f"T{i}",), group=("G" if same else f"G{i}")) for i in range(n))
base = dict(r_stress=F(1, 10), r_trade=F(1, 10), heat_cap=F(1, 2), name_cap=F(1, 2), sector_cap=F(1, 2))   # isolate JOINT
for n, same in [(0, False), (1, False), (2, False), (3, False), (3, True), (4, False)]:
    out = []
    for kw in (dict(joint_agg="ADDITIVE"), dict(joint_agg="CORR", rho_cross=F(1, 2)), dict(joint_agg="CORR", rho_cross=F(0))):
        a = Account(500_000_000, 0, 500_000_000, (), 0, ex(n, same), (), F(1))
        r = size_position(Plan("NEW", entry_ref=100_000, stop=95_000, themes=("TN",), group=("G" if same else "GN")), a, Market(10**12, "MATCHED"), Config(**base, **kw))
        out.append(r)
    ja = out[0].valid.get("joint_used_additive", 0) / 500e6 * 100
    jc = float(out[1].valid.get("joint_J2_corr", 0)) ** .5 / 500e6 * 100
    print(f"{n} names {'same' if same else 'distinct'} group{'':<8}{out[0].constraints['JOINT'].q_lot:>11}{out[1].constraints['JOINT'].q_lot:>11}{out[2].constraints['JOINT'].q_lot:>9}{ja:>8.2f}{jc:>8.2f}")
print("(JOINT constraint only, lot-floored. With full-size 1% stress positions the 3% cap admits 3 additive; see r10_stress s7 for 2.45% at n=3 corr.)")

print("\n=== CHECK 4: drawdown multiplier m on the binding quantities (entry 100,000, stop 5%, chain shock; liquidity not binding)")
print(f"{'E':>7} {'m':>4}  {'literal: scales planned only':<40} {'proposed: planned + per-trade stress':<40}")
for E in (500_000_000, 2_000_000_000):
    for m in (F(1), F(1, 2), F(0)):
        res = []
        for sc in (False, True):
            a = Account(E, 0, E, (), 0, (), (), m)
            r = size_position(Plan("X", entry_ref=100_000, stop=95_000, themes=("T",)), a, Market(10**12, "MATCHED"), Config(dd_scales_stress=sc))
            c = r.constraints
            res.append(f"q={r.q_allowed} {'+'.join(r.binding)} (plan {c['PLANNED'].q_shares}, stress {c['STRESS'].q_shares})")
        print(f"{E/1e6:>6.0f}m {float(m):>4}  {res[0]:<40} {res[1]:<40}")
