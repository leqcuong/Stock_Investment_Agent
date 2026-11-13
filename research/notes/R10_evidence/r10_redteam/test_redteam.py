"""Red-team adversarial + property tests against r10_sizing/sizing_ref.py (unmodified). Run: python -m pytest -q test_redteam.py
Tests assert the DESIRED behaviour; a failing test means the claimed defect is real."""
import sys, random
sys.path.insert(0, r'../r10_sizing')
from fractions import Fraction as F
from math import floor
import pytest
from sizing_ref import *

CLEAN = Config(fee_buy_rate=F(0), fee_sell_rate=F(0), tax_rate=F(0), entry_slip_ticks=0, stop_slip_ticks=0)
DEF = Config()
M_BIG = Market(median20_turnover=10**12, turnover_kind="MATCHED", median20_volume=10**9)


def acct(E=500_000_000, **kw):
    d = dict(equity=E, settled_cash=E, unsettled=(), debt=0, positions=(), pending=(), dd_multiplier=F(1))
    d.update(kw)
    return Account(**d)


PL = Plan("FPT", entry_ref=100_000, stop=95_000, themes=("TECH",))


def run(plan=PL, a=None, m=M_BIG, cfg=CLEAN):
    return size_position(plan, acct() if a is None else a, m, cfg)


# ---------------- property tests (random) ----------------
def rand_plan(r):
    px = r.choice([4_560, 9_990, 10_000, 13_100, 22_300, 49_950, 50_000, 87_400, 152_000])
    t = tick(px)
    px = (px // t) * t
    stop = int(px * (1 - r.choice([0.02, 0.03, 0.06, 0.09, 0.12])))
    return Plan("X", "HOSE", px, stop, "RAW", 0, ("A",), 0, None, F(r.choice([0, 5, 10, 20, 35, 60]), 1000))


def test_P1_monotone_in_equity():
    r = random.Random(1)
    bad = []
    cfg = Config(vol_m=F(3), gap_allowance=F(25, 1000))
    for _ in range(300):
        pl = rand_plan(r)
        E1 = r.randrange(10**7, 3 * 10**9)
        E2 = E1 + r.randrange(0, 10**9)
        q1 = size_position(pl, acct(E1), M_BIG, cfg).q_allowed
        q2 = size_position(pl, acct(E2), M_BIG, cfg).q_allowed
        if q1 is not None and q2 is not None and q2 < q1:
            bad.append((pl, E1, E2, q1, q2))
    assert not bad, bad[:2]


def test_P1b_monotone_with_min_fee():
    r = random.Random(2)
    bad = []
    cfg = Config(min_fee_buy=100_000, min_fee_sell=100_000)
    for _ in range(300):
        pl = rand_plan(r)
        E1 = r.randrange(10**7, 3 * 10**9)
        E2 = E1 + r.randrange(0, 10**9)
        q1 = size_position(pl, acct(E1), M_BIG, cfg).q_allowed
        q2 = size_position(pl, acct(E2), M_BIG, cfg).q_allowed
        if q2 < q1:
            bad.append((E1, E2, q1, q2))
    assert not bad, bad[:2]


def test_P2_never_round_up_and_never_exceed_any_constraint():
    r = random.Random(3)
    cfg = Config(vol_m=F(3), gap_allowance=F(25, 1000))
    for _ in range(400):
        pl = rand_plan(r)
        E = r.randrange(5 * 10**7, 3 * 10**9)
        res = size_position(pl, acct(E), M_BIG, cfg)
        if res.status == "OK":
            assert res.q_allowed % 100 == 0
            for c in res.constraints.values():
                if c.state == "KNOWN":
                    assert res.q_allowed <= c.q_shares, (pl, E, c)


def test_P3_independent_recompute_of_stress_budget():
    r = random.Random(4)
    for _ in range(200):
        pl = rand_plan(r)
        pl = Plan(pl.sym, "HOSE", pl.entry_ref, pl.stop, "RAW", 0, ("A",), 0, None, None)
        E = r.randrange(10**8, 3 * 10**9)
        res = size_position(pl, acct(E), M_BIG, DEF)
        if res.status != "OK":
            continue
        q = res.q_allowed
        Pf = tick_up(pl.entry_ref) + tick(tick_up(pl.entry_ref))
        Ss = tick_down(F(Pf) * (1 - chain_shock("HOSE")))
        cl = lambda x: -((-x) // 1)
        loss = q * (Pf - Ss) + cl(F(15, 10000) * q * Pf) + cl(F(15, 10000) * q * Ss) + cl(F(1, 1000) * q * Ss)
        assert loss <= floor(F(1, 100) * E), (pl, E, q)


def test_P4_cannot_assess_never_numeric():
    r = random.Random(5)
    for _ in range(300):
        pl = rand_plan(r)
        kw = dict(equity=r.choice([None, 10**9]), debt=r.choice([None, 0]), settled_cash=r.choice([None, 10**9]),
                  unsettled=r.choice([None, ()]), positions=r.choice([None, ()]), pending=r.choice([None, ()]),
                  dd_multiplier=r.choice([None, F(1)]))
        res = size_position(pl, Account(**kw), M_BIG, DEF)
        if res.status == "CANNOT_ASSESS":
            assert res.q_allowed is None
        if res.q_allowed is None:
            assert res.status == "CANNOT_ASSESS"
        if res.status == "OK":
            assert all(v is not None for v in kw.values())


# ---------------- adversarial cases ----------------
def test_A01_shock_negative_is_rejected():
    res = run(Plan("X", "HOSE", 100_000, 95_000, "RAW", 0, ("A",), 0, F(-1, 10)), acct(10**9))
    assert res.q_allowed is None or res.q_allowed <= 10**9 // 100_000 * 2, f"q={res.q_allowed} for shock -10%"


def test_A02_shock_zero_one_above_one():
    for sh in (F(0), F(1), F(3, 2)):
        res = run(Plan("X", "HOSE", 100_000, 95_000, "RAW", 0, ("A",), 0, sh), acct(10**9))
        assert res.q_allowed is not None and res.q_allowed <= 10**9 // 100_000


def test_A03_empty_theme_tuple_does_not_crash():
    res = run(Plan("X", "HOSE", 100_000, 95_000, "RAW", 0, (), 0))
    assert res.status in ("OK", "CANNOT_ASSESS", "ZERO")


def test_A04_float_dd_multiplier_never_rounds_up():
    bad = None
    for E in range(10**8, 10**8 + 20000):
        exact = floor(F(5, 1000) * F(7, 10) * E)
        fl = floor(F(5, 1000) * 0.7 * E)
        if fl > exact:
            bad = (E, exact, fl)
            break
    assert bad is None, f"float multiplier rounds the budget UP at E={bad}"


def test_A05_float_sigma_boundary_flip():
    pl_f = lambda s: Plan("X", "HOSE", 30_000, 28_500, "RAW", 0, ("A",), 0, None, s)
    cfg = Config(vol_m=F(3))
    diffs = 0
    tried = 0
    for k in range(10000, 30000, 7):
        sd = F(k, 1_000_000)
        a = size_position(pl_f(sd), acct(200_000_000), M_BIG, cfg).q_allowed
        b = size_position(pl_f(float(sd)), acct(200_000_000), M_BIG, cfg).q_allowed
        tried += 1
        diffs += (a != b)
    assert diffs == 0, f"{diffs}/{tried} sigma values give different q as Fraction vs float"


def test_A06_one_tick_stop_bounded():
    res = run(Plan("X", "HOSE", 100_000, 99_900, "RAW", 0, ("A",), 0), acct(10**9), cfg=CLEAN)
    assert res.status == "OK" and res.q_allowed * 100_000 <= 10**8


def test_A07_stale_mark_of_one_halted_name_does_not_disable_every_candidate():
    held = Position("HALT", 1000, 20_000, stop=18_000, themes=("B",), mark_age=6)
    res = run(PL, acct(10**9, positions=(held,)))
    assert res.q_allowed is not None, res.reasons[:3]


def test_A08_unmapped_holding_does_not_disable_every_candidate():
    held = Position("NEWCO", 1000, 20_000, stop=18_000, themes=None)
    res = run(PL, acct(10**9, positions=(held,)))
    assert res.q_allowed is not None, res.reasons[:3]


def test_A09_unsettled_receivable_boundary_documented():
    a = acct(10**9, settled_cash=0, unsettled=((5, 10**9),))
    res_eq = run(Plan("X", "HOSE", 100_000, 95_000, "RAW", 0, ("A",), 5), a)
    res_before = run(Plan("X", "HOSE", 100_000, 95_000, "RAW", 0, ("A",), 4), a)
    # desired (conservative for an evening-placed ATO order): cash usable AT the exec open is NOT counted
    assert res_eq.constraints["CASH"].q_shares == 0 and res_before.constraints["CASH"].q_shares == 0


def test_A10_negative_sellable_qty_does_not_make_heat_negative():
    held = Position("H", 1000, 20_000, stop=18_000, themes=("B",), sellable_qty=-500)
    cfg = Config(unsellable_uses_stress=True)
    res = size_position(PL, acct(10**9, positions=(held,)), M_BIG, cfg)
    assert res.constraints["HEAT"].q_shares <= floor(cfg.heat_cap * 10**9) // 5000


def test_A11_dd_multiplier_out_of_range_rejected():
    base = run(PL, acct(10**9)).q_allowed
    for m in (F(2), F(-1, 2)):
        res = run(PL, acct(10**9, dd_multiplier=m))
        assert res.q_allowed is None or res.q_allowed <= base, f"mult {m} enlarges size"


def test_A12_stop_slip_one_tick_at_tier_boundary():
    cfg = Config(stop_slip_ticks=1)
    assert stop_exit(50_000, "HOSE", cfg) == 49_950      # one tick below 50,000 is 49,950


def test_A13_design_never_larger_than_literal_for_planned_and_stress():
    r = random.Random(7)
    viol = []
    des = Config(vol_m=F(3), gap_allowance=F(25, 1000))
    for _ in range(300):
        pl = rand_plan(r)
        E = r.randrange(5 * 10**7, 3 * 10**9)
        a = size_position(Plan(pl.sym, "HOSE", pl.entry_ref, pl.stop, "RAW", 0, ("A",), 0), acct(E), M_BIG, CLEAN).q_allowed
        b = size_position(pl, acct(E), M_BIG, des).q_allowed
        if b > a:
            viol.append((pl.entry_ref, pl.stop, pl.sigma20, E, a, b))
    assert not viol, viol[:3]


@pytest.mark.parametrize("agg", ["ADDITIVE", "CORR"])
def test_A14_joint_realised_simultaneous_shock_within_cap(agg):
    E = 500_000_000
    pos = tuple(Position(f"S{i}", 250, 100_000, stop=95_000, themes=(f"T{i}",), group=f"G{i}") for i in range(3))
    cfg = Config(joint_agg=agg, fee_buy_rate=F(0), fee_sell_rate=F(0), tax_rate=F(0), entry_slip_ticks=0,
                 stop_slip_ticks=0, sector_cap=None)
    pl = Plan("N", "HOSE", 100_000, 95_000, "RAW", 0, ("TN",), 0, None, None, "GN")
    res = size_position(pl, acct(E, positions=pos), M_BIG, cfg)
    q = res.constraints["JOINT"].q_shares
    per = 100_000 - tick_down(F(100_000) * (1 - chain_shock("HOSE")))
    sim_loss = 3 * 250 * per + q * per
    assert sim_loss <= floor(F(3, 100) * E), f"{agg}: simultaneous-shock loss {sim_loss} > cap {floor(F(3, 100) * E)} (q={q})"


def test_A15_zero_equity_and_negative_equity():
    assert run(PL, acct(0)).q_allowed == 0
    assert run(PL, acct(-10**6, settled_cash=0)).q_allowed == 0


def test_A16_any_shared_tag_rho_matrix_is_psd():
    # 3x3 determinant test of leading minors (no numpy): R=[[1,1,.5],[1,1,1],[.5,1,1]]
    R = [[1, 1, .5], [1, 1, 1], [.5, 1, 1]]
    det = (R[0][0]*(R[1][1]*R[2][2]-R[1][2]*R[2][1]) - R[0][1]*(R[1][0]*R[2][2]-R[1][2]*R[2][0]) + R[0][2]*(R[1][0]*R[2][1]-R[1][1]*R[2][0]))
    assert det >= -1e-12, f"det {det} (negative => not PSD)"


def test_A17_multi_tag_group_supported_in_ref():
    assert 'Tuple' in str(Position.__dataclass_fields__['group'].type) or 'Set' in str(Position.__dataclass_fields__['group'].type)


def test_A18_adjusted_price_hypothetical_gives_no_number():
    res = hypothetical(Plan("X", "HOSE", 100_000, 95_000, "ADJ_PROXY", 0, ("A",), 0), M_BIG, CLEAN, 10**9)
    assert res.q_allowed is None


def test_A19_zero_volume_liquidity_decides_zero():
    res = run(PL, acct(10**9), Market(median20_turnover=0, turnover_kind="MATCHED", median20_volume=0))
    assert res.status == "ZERO"


def test_A20_cash_field_semantics_not_double_subtracted():
    pend = (Pending("OTH", 1000, 50_000, 47_500, ("Z",)),)
    a_total = acct(10**9, settled_cash=10**9, pending=pend)
    a_avail = acct(10**9, settled_cash=10**9 - 50_000_000, pending=pend)
    q1 = run(PL, a_total).constraints["CASH"].q_shares
    q2 = run(PL, a_avail).constraints["CASH"].q_shares
    # if the field meant 'available cash (already net of pending)', the two must not differ by the commitment
    assert q1 == q2, (q1, q2)


def test_M01_budget_is_floored_not_rounded_up():
    # 0.5% x 999,999,999 = 4,999,999.995 -> floor 4,999,999 -> 999 shares at 5,000/share (a ceil mutant gives 1000)
    a = acct(999_999_999)
    assert run(PL, a).constraints["PLANNED"].q_shares == 999
