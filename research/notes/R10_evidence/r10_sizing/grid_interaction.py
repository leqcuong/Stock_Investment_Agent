"""How the 0.1% cap, 10% name cap, 0.5% risk budget and 1% stress budget interact over the equity grid (reference impl, default costs)."""
from fractions import Fraction as F
from sizing_ref import *
cfg = Config()
P = 50_000
caps = {"gate10bn(cap VND10m)": 10_000_000_000, "median(cap VND40m)": 40_000_000_000}
print("entry", P, "default tariff 0.15%/0.15%/tax0.1%, 1 tick entry+stop slip, lot 100, no other positions")
for cn, turn in caps.items():
    print("\n==", cn)
    print("equity   stop%  q_allowed  binding           planned stress  name  liq   (shares, un-floored)")
    for E in (100_000_000, 200_000_000, 500_000_000, 1_000_000_000, 2_000_000_000):
        for sp in (3, 5, 7, 10, 15):
            stop = tick_down(F(P) * (100 - sp) / 100)
            r = hypothetical(Plan("X", entry_ref=P, stop=stop, themes=("T",)), Market(median20_turnover=turn, turnover_kind="MATCHED"), cfg, E)
            c = r.constraints
            print(f"{E/1e6:>6.0f}m {sp:>5}  {r.q_allowed:>8}  {'+'.join(r.binding):<16}  {c['PLANNED'].q_shares:>7} {c['STRESS'].q_shares:>6} {c['NAME'].q_shares:>5} {c['LIQUIDITY'].q_shares:>5}")
# break-even equity at which the liquidity cap overtakes the stress budget (value terms, stop 5%)
for cn, turn in caps.items():
    for sp in (5, 10):
        lo = None
        for E in range(10_000_000, 4_000_000_001, 5_000_000):
            stop = tick_down(F(P) * (100 - sp) / 100)
            r = hypothetical(Plan("X", entry_ref=P, stop=stop, themes=("T",)), Market(median20_turnover=turn, turnover_kind="MATCHED"), cfg, E)
            if "LIQUIDITY" in r.binding: lo = E; break
        print(cn, "stop", sp, "% : liquidity first binds at equity ~", lo and lo / 1e6, "m VND")
