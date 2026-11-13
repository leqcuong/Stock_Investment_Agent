"""Table-driven tests for sizing_ref.py. Expected values are derived by hand (comments) or by an independent brute-force oracle.
Run: python -m pytest -q test_sizing_ref.py   (from this folder)"""
import random
from fractions import Fraction as F
from math import ceil, floor
import pytest
from sizing_ref import (Config, Plan, Market, Account, Position, Pending, size_position, hypothetical, chain_shock,
                        tick, tick_up, tick_down, floor_to_lot, BIG)

CLEAN = Config(fee_buy_rate=F(0), fee_sell_rate=F(0), tax_rate=F(0), entry_slip_ticks=0, stop_slip_ticks=0)
M_BIG = Market(median20_turnover=100_000_000_000, turnover_kind="MATCHED")          # cap VND 100m: never binds
PL = Plan("FPT", entry_ref=100_000, stop=95_000, themes=("TECH",))
EMPTY = dict(settled_cash=None, unsettled=(), debt=0, positions=(), pending=())


def acct(E=500_000_000, cash=None, **kw):
    d = dict(equity=E, settled_cash=E if cash is None else cash, unsettled=(), debt=0, positions=(), pending=(), dd_multiplier=F(1))
    d.update(kw); return Account(**d)


def run(plan=PL, a=None, m=M_BIG, cfg=CLEAN):
    return size_position(plan, acct() if a is None else a, m, cfg)


# ------------------------------------------------------------------ helpers / tick / rounding
def test_chain_shock_matches_handoff():
    assert float(chain_shock("HOSE")) == pytest.approx(0.195643, abs=1e-6)       # 1-0.93^3
    assert float(chain_shock("HNX")) == pytest.approx(0.271, abs=1e-9)           # 1-0.9^3


@pytest.mark.parametrize("p,ex,t", [(9_990, "HOSE", 10), (10_000, "HOSE", 50), (49_950, "HOSE", 50), (50_000, "HOSE", 100), (30_000, "HNX", 100)])
def test_tick_tiers(p, ex, t):
    assert tick(p, ex) == t


def test_tick_rounding_is_adverse():
    assert tick_up(100_030) == 100_100 and tick_down(95_010) == 95_000
    assert tick_up(F(9_991)) == 10_000 and tick_down(F(10_049)) == 10_000        # tier boundary


def test_floor_to_lot_never_rounds_up_and_old_epsilon_did():
    old = lambda x, L=100: int(floor(x / L + 1e-12)) * L                      # r09 risk_sim.floor_lot
    assert old(299.99999999995) == 300                                       # the R09-found bug: rounds UP
    assert floor_to_lot(299, 100) == 200 and floor_to_lot(99, 100) == 0


# ------------------------------------------------------------------ table: each binding constraint + equity grid
# hand derivation (FPT 100,000 / stop 95,000, clean costs, shock 19.5657% -> stressed price 80,400, stress loss 19,600/sh):
#  E=500m: planned 2.5m/5,000=500; stress 5m/19,600=255->200; cash 5,000; name 50m/100k=500; sector 100m/100k=1000;
#          heat 7.5m/5,000=1500; joint 15m/19,600=765->700; liquidity cap 100m/100k=1000  => 200 (STRESS)
BIND_TABLE = [
    # id, equity, market turnover, expected q, expected binding
    ("E500m_stress", 500_000_000, 100_000_000_000, 200, ["STRESS"]),
    ("E500m_liquidity_gate10bn", 500_000_000, 10_000_000_000, 100, ["LIQUIDITY"]),     # 0.1% x 10bn = 10m -> 100 sh
    ("E2bn_liquidity", 2_000_000_000, 10_000_000_000, 100, ["LIQUIDITY"]),
    ("E2bn_stress_when_liquid", 2_000_000_000, 1_000_000_000_000, 1000, ["STRESS"]),   # 20m/19,600=1020 -> 1000
    ("E100m_sublot_zero", 100_000_000, 100_000_000_000, 0, ["STRESS"]),                # 1m/19,600 = 51 sh -> A18 zero
]


@pytest.mark.parametrize("id_,E,turn,q,bind", BIND_TABLE, ids=[b[0] for b in BIND_TABLE])
def test_binding_table(id_, E, turn, q, bind):
    r = run(a=acct(E), m=Market(median20_turnover=turn, turnover_kind="MATCHED"))
    assert r.q_allowed == q and r.binding == bind


def test_A18_sublot_is_zero_with_reason_never_rounded_up():
    r = run(a=acct(100_000_000))
    assert r.status == "ZERO" and r.q_allowed == 0
    assert r.constraints["STRESS"].q_shares == 51                       # 51 shares fit, one lot does not
    assert "ZERO_SUBLOT:STRESS" in r.reasons


def test_planned_binds_with_wide_stop():
    r = run(plan=Plan("FPT", entry_ref=100_000, stop=70_000, themes=("TECH",)))   # 30% stop: planned 2.5m/30,000=83 sh
    assert r.constraints["PLANNED"].q_shares == 83 and r.q_allowed == 0         # also sub-lot
    r = run(plan=Plan("FPT", entry_ref=100_000, stop=85_000, themes=("TECH",)), a=acct(2_000_000_000))
    # planned 10m/15,000=666->600 ; stress 20m/19,600=1020->1000
    assert r.q_allowed == 600 and r.binding == ["PLANNED"]


def test_name_binds_when_stress_is_loosened():
    cfg = Config(**{**CLEAN.__dict__, "r_stress": F(1, 10), "joint_cap": F(1, 2), "heat_cap": F(1, 2), "r_trade": F(1, 10)})
    r = run(a=acct(500_000_000), cfg=cfg)                                # name 50m/100k = 500 ; sector 1000
    assert r.q_allowed == 500 and r.binding == ["NAME"]


def test_sector_binds_and_theme_overlap_uses_worst_theme():
    cfg = Config(**{**CLEAN.__dict__, "r_stress": F(1, 10), "joint_cap": F(1, 2), "heat_cap": F(1, 2), "r_trade": F(1, 10),
                    "name_cap": F(1, 2)})
    pos = (Position("ABC", 237, 50_000, 45_000, themes=("BANK", "RE")),)             # odd lot counts in exposure
    a = acct(500_000_000, positions=pos)
    r = run(plan=Plan("FPT", entry_ref=100_000, stop=95_000, themes=("TECH", "RE")), a=a, cfg=cfg)
    # RE exposure 237*50,000 = 11.85m ; cap 100m ; (100m-11.85m)/100k = 881 sh -> 800
    assert r.constraints["SECTOR"].q_shares == 881 and r.q_allowed == 800 and r.binding == ["SECTOR"]


def test_cash_binds_with_exact_integer_fit():
    r = run(a=acct(500_000_000, cash=15_000_000))                         # 15m/100k = 150 -> 100
    assert r.q_allowed == 100 and r.binding == ["CASH"]


def test_heat_binds_before_joint_and_planned_with_wide_new_stop():
    pos = (Position("AAA", 500, 100_000, 88_000, themes=("RE",)),)         # heat 500*12,000 = 6m ; stress 500*19,600 = 9.8m
    pl = Plan("FPT", entry_ref=100_000, stop=88_000, themes=("TECH",))
    r = run(plan=pl, a=acct(500_000_000, positions=pos))
    # heat (7.5m-6m)/12,000=125 ; planned 2.5m/12,000=208 ; stress 5m/19,600=255 ; joint (15m-9.8m)/19,600=265 -> 100
    assert (r.constraints["HEAT"].q_shares, r.constraints["JOINT"].q_shares) == (125, 265)
    assert r.q_allowed == 100 and r.binding == ["HEAT"]


# ------------------------------------------------------------------ A16 unknown handling
def test_A16_missing_equity_is_unknown_not_zero():
    r = run(a=Account(equity=None, settled_cash=1, unsettled=(), debt=0, positions=(), pending=()))
    assert r.status == "CANNOT_ASSESS" and r.q_allowed is None and r.completeness == "UNAVAILABLE"
    assert r.q_allowed != 0
    assert r.valid["stop_dist_ratio"] == F(1, 20)                          # still valid without account state
    assert r.constraints["LIQUIDITY"].state == "KNOWN"                     # discovery-side input keeps working


def test_A16_no_account_object_at_all():
    r = size_position(PL, None, M_BIG, CLEAN)
    assert r.status == "CANNOT_ASSESS" and r.q_allowed is None


def test_declared_zero_equity_is_zero_not_cannot_assess():
    r = run(a=acct(0, cash=0))
    assert r.status == "ZERO" and r.q_allowed == 0


@pytest.mark.parametrize("kw,code", [
    (dict(debt=None), "DEBT_UNKNOWN"),
    (dict(age_days=10), "ACCOUNT_STALE"),
    (dict(positions=None), "HOLDINGS_NOT_IMPORTED"),
    (dict(pending=None), "HOLDINGS_NOT_IMPORTED"),
    (dict(settled_cash=None), "CASH_STATE_UNKNOWN"),
    (dict(dd_multiplier=None), "DRAWDOWN_STATE_UNKNOWN"),
])
def test_each_missing_account_field_gives_cannot_assess(kw, code):
    base = dict(equity=500_000_000, settled_cash=500_000_000, unsettled=(), debt=0, positions=(), pending=(), dd_multiplier=F(1))
    base.update(kw)
    r = run(a=Account(**base))
    assert r.status == "CANNOT_ASSESS" and r.q_allowed is None
    assert any(code in x for x in r.reasons), r.reasons


def test_known_zero_decides_despite_unknown_account():
    r = run(a=Account(equity=None), m=Market(median20_turnover=5_000_000_000, turnover_kind="MATCHED"))
    assert r.status == "ZERO" and "ZERO_DECIDED_DESPITE_UNKNOWN" in r.reasons and r.completeness == "UNAVAILABLE"


def test_declared_empty_book_vs_not_imported():
    assert run(a=acct(positions=())).status == "OK"
    assert run(a=acct(positions=None)).status == "CANNOT_ASSESS"


# ------------------------------------------------------------------ held name, pending orders, cash commitments
def test_held_name_gets_zero_one_position_per_name():
    r = run(a=acct(positions=(Position("FPT", 237, 100_000, 95_000, themes=("TECH",)),)))
    assert r.status == "ZERO" and "ZERO_EXHAUSTED:HELD_NAME" in r.reasons
    assert r.constraints["NAME"].q_shares >= 0                              # headroom still shown (display only)


def test_pending_buy_in_same_name_counts_as_held():
    r = run(a=acct(pending=(Pending("FPT", 100, 99_000),)))
    assert r.status == "ZERO" and "HELD_NAME" in r.binding


def test_pending_buy_other_name_reserves_cash_and_sector():
    a = acct(500_000_000, pending=(Pending("ABC", 1000, 50_000, 47_000, themes=("TECH",)),))   # 50m committed
    r = run(a=a)
    assert r.constraints["CASH"].q_shares == 4500                           # (500m-50m)/100k
    assert r.constraints["SECTOR"].q_shares == 500                          # (100m-50m)/100k


def test_unsettled_proceeds_by_exec_session():
    cash_only = dict(cash=5_000_000)                                        # 50 sh by cash alone
    r0 = run(a=acct(500_000_000, unsettled=((5, 50_000_000),), **cash_only), plan=Plan("FPT", entry_ref=100_000, stop=95_000, themes=("TECH",), exec_session=4))
    r1 = run(a=acct(500_000_000, unsettled=((5, 50_000_000),), **cash_only), plan=Plan("FPT", entry_ref=100_000, stop=95_000, themes=("TECH",), exec_session=5))
    r2 = run(a=acct(500_000_000, unsettled=((None, 50_000_000),), **cash_only))
    assert r0.constraints["CASH"].q_shares == 50                            # not yet usable
    assert r1.constraints["CASH"].q_shares == 550                           # usable at the buy session
    assert r2.constraints["CASH"].q_shares == 50 and "UNSETTLED_EXCLUDED" in r2.reasons


# ------------------------------------------------------------------ costs (not a per-share constant) and tick-rounded stop
def oracle_max_shares(budget, P, S, buy_rate, sell_rate, tax_rate, min_buy, min_sell):
    """Independent brute force: largest q with exact ceiled loss <= budget."""
    def loss(q):
        bf = max(min_buy, ceil(buy_rate * q * P)); sc = max(min_sell, ceil(sell_rate * q * S)) + ceil(tax_rate * q * S)
        return q * (P - S) + bf + sc
    q = budget // (P - S) + 1
    while q > 0 and loss(q) > budget: q -= 1
    return q


@pytest.mark.parametrize("min_fee", [0, 100_000, 1_000_000])
def test_planned_matches_bruteforce_with_nonlinear_fees(min_fee):
    cfg = Config(fee_buy_rate=F(15, 10000), fee_sell_rate=F(15, 10000), tax_rate=F(1, 1000), min_fee_buy=min_fee,
                 min_fee_sell=min_fee, entry_slip_ticks=0, stop_slip_ticks=0)
    pl = Plan("FPT", entry_ref=100_000, stop=85_000, themes=("TECH",))
    r = run(plan=pl, a=acct(2_000_000_000), cfg=cfg)
    want = oracle_max_shares(10_000_000, 100_000, 85_000, F(15, 10000), F(15, 10000), F(1, 1000), min_fee, min_fee)
    assert r.constraints["PLANNED"].q_shares == want


def test_min_fee_shrinks_size_versus_constant_c():
    base = dict(fee_buy_rate=F(15, 10000), fee_sell_rate=F(15, 10000), tax_rate=F(1, 1000), entry_slip_ticks=0, stop_slip_ticks=0)
    pl = Plan("FPT", entry_ref=100_000, stop=85_000, themes=("TECH",))
    a = acct(2_000_000_000)
    q0 = run(plan=pl, a=a, cfg=Config(**base)).constraints["PLANNED"].q_shares
    q1 = run(plan=pl, a=a, cfg=Config(**base, min_fee_buy=1_000_000, min_fee_sell=1_000_000)).constraints["PLANNED"].q_shares
    assert q1 < q0


def test_sale_tax_applies_at_stop_exit_and_costs_never_increase_size():
    pl = Plan("FPT", entry_ref=100_000, stop=85_000, themes=("TECH",))
    a = acct(2_000_000_000)
    q_nocost = run(plan=pl, a=a).constraints["PLANNED"].q_shares
    q_tax = run(plan=pl, a=a, cfg=Config(**{**CLEAN.__dict__, "tax_rate": F(1, 1000)})).constraints["PLANNED"].q_shares
    assert q_tax < q_nocost                                                 # 10m/15,000=666 vs 10m/15,085=662


def test_stop_slip_ticks_reduce_size():
    pl = Plan("FPT", entry_ref=100_000, stop=85_000, themes=("TECH",))
    a = acct(2_000_000_000)
    q0 = run(plan=pl, a=a).constraints["PLANNED"].q_shares
    q2 = run(plan=pl, a=a, cfg=Config(**{**CLEAN.__dict__, "stop_slip_ticks": 2})).constraints["PLANNED"].q_shares
    assert q2 < q0 and q2 == 10_000_000 // 15_200                          # stop exit 84,800 -> 15,200/sh


def test_entry_and_stop_rounded_adversely_to_tick():
    pl = Plan("FPT", entry_ref=100_030, stop=95_010, themes=("TECH",))      # entry -> 100,100 ; stop -> 95,000
    r = run(plan=pl, a=acct(2_000_000_000))
    assert r.valid["risk_per_share_price_only"] == 5_100


def test_handoff_example_20_3_reproduced():
    pl = Plan("X", entry_ref=30_000, stop=28_500, shock=F(1, 5), themes=("T",))
    r = run(plan=pl, a=acct(200_000_000, cash=200_000_000), m=M_BIG)
    assert r.constraints["PLANNED"].q_lot == 600 and r.constraints["STRESS"].q_lot == 300


# ------------------------------------------------------------------ plan validity (P > S)
@pytest.mark.parametrize("stop", [100_000, 101_000])
def test_stop_not_below_entry_is_invalid_plan(stop):
    r = run(plan=Plan("FPT", entry_ref=100_000, stop=stop, themes=("TECH",)))
    assert r.status == "INVALID_PLAN" and r.q_allowed == 0 and "STOP_NOT_BELOW_ENTRY" in r.reasons


def test_missing_stop_is_cannot_assess_not_zero():
    r = run(plan=Plan("FPT", entry_ref=100_000, stop=None, themes=("TECH",)))
    assert r.status == "CANNOT_ASSESS" and r.q_allowed is None


def test_stop_one_tick_below_entry_with_slip_still_positive_loss_and_capped():
    r = run(plan=Plan("FPT", entry_ref=100_000, stop=99_900, themes=("TECH",)), cfg=Config(**{**CLEAN.__dict__, "stop_slip_ticks": 1}))
    assert r.valid["risk_per_share_price_only"] == 200 and r.q_allowed == 200  # stress still bounds it


# ------------------------------------------------------------------ price basis and staleness (R09 4.5)
def test_adjusted_price_trap_never_gives_a_vnd_size():
    adj = Plan("FPT", entry_ref=31_000, stop=29_450, price_basis="ADJ_PROXY", themes=("TECH",))     # adjusted = 0.31 x raw
    r = run(plan=adj)
    assert r.status == "CANNOT_ASSESS" and r.q_allowed is None
    assert r.valid["stop_dist_ratio"] == F(5, 100)                          # ratio stays valid
    naive = run(plan=Plan("FPT", entry_ref=31_000, stop=29_450, themes=("TECH",)))                 # what the trap would do
    assert naive.q_allowed > run().q_allowed                                # adjusted price would oversize


def test_adjusted_basis_still_allows_price_free_volume_cap():
    adj = Plan("FPT", entry_ref=31_000, stop=29_450, price_basis="ADJ_PROXY", themes=("TECH",))
    r = size_position(adj, acct(), Market(median20_volume=1_000_000, turnover_kind="MATCHED"), CLEAN)
    assert r.constraints["LIQUIDITY"].q_shares == 1_000                     # 0.1% x raw volume, price-free


def test_stale_entry_price_is_cannot_assess():
    r = run(plan=Plan("FPT", entry_ref=100_000, stop=95_000, price_age=3, themes=("TECH",)))
    assert r.status == "CANNOT_ASSESS" and any("STALE" in x for x in r.reasons)


def test_stale_existing_mark_is_cannot_assess():
    r = run(a=acct(positions=(Position("AAA", 100, 50_000, 45_000, themes=("X",), mark_age=9),)))
    assert r.status == "CANNOT_ASSESS" and any("STALE_MARK" in x for x in r.reasons)


# ------------------------------------------------------------------ liquidity basis
def test_total_turnover_is_provisional_not_matched():
    r = run(m=Market(median20_turnover=100_000_000_000, turnover_kind="TOTAL"))
    assert r.status == "OK" and r.completeness == "PROVISIONAL" and "LIQ_BASIS_NOT_MATCHED_TURNOVER" in r.reasons


def test_no_turnover_at_all_is_cannot_assess():
    r = run(m=Market())
    assert r.status == "CANNOT_ASSESS" and any("LIQUIDITY" in x for x in r.reasons)


# ------------------------------------------------------------------ drawdown multiplier
def test_drawdown_halves_planned_and_pause_zeroes():
    pl = Plan("FPT", entry_ref=100_000, stop=85_000, themes=("TECH",))
    full = run(plan=pl, a=acct(2_000_000_000)).constraints["PLANNED"].q_shares
    half = run(plan=pl, a=acct(2_000_000_000, dd_multiplier=F(1, 2))).constraints["PLANNED"].q_shares
    assert half == 5_000_000 // 15_000 and half < full
    r = run(plan=pl, a=acct(2_000_000_000, dd_multiplier=F(0)))
    assert r.status == "ZERO" and "PLANNED" in r.binding


# ------------------------------------------------------------------ pending exits, unsettled lots, stops that are not exit prices
def heat_used(r): return int(r.constraints["HEAT"].why.split("=")[1])


def test_unsettled_lot_stop_model_by_default_stress_only_by_option():
    P = lambda **kw: Position("AAA", 500, 100_000, 95_000, themes=("RE",), **kw)
    ok = run(a=acct(positions=(P(),)))
    new = run(a=acct(positions=(P(sellable_qty=0),)))                       # bought today/yesterday: cannot be sold yet
    assert heat_used(ok) == 500 * 5_000 and heat_used(new) == 500 * 5_000   # round-1 default: stop model; joint carries the window
    opt = run(a=acct(positions=(P(sellable_qty=0),)), cfg=Config(**{**CLEAN.__dict__, "unsellable_uses_stress": True}))
    assert heat_used(opt) == 500 * 19_600


def test_exit_pending_position_below_stop_is_risked_at_stress():
    pos = Position("AAA", 500, 93_000, 95_000, themes=("RE",), state="EXIT_TRIGGERED")   # mark already through the stop
    assert heat_used(run(a=acct(positions=(pos,)))) == 500 * (93_000 - tick_down(F(93_000) * (1 - chain_shock("HOSE"))))


def test_existing_position_without_stop_blocks_heat_unless_stress_substituted():
    pos = (Position("AAA", 500, 100_000, None, themes=("RE",)),)
    assert run(a=acct(positions=pos)).status == "CANNOT_ASSESS"
    r = run(a=acct(positions=pos), cfg=Config(**{**CLEAN.__dict__, "heat_missing_stop": "STRESS"}))
    assert r.constraints["HEAT"].state == "KNOWN"


def test_sector_disabled_is_not_applicable_and_does_not_block():
    r = run(cfg=Config(**{**CLEAN.__dict__, "sector_cap": None}))
    assert r.constraints["SECTOR"].state == "NOT_APPLICABLE" and r.status == "OK"


def test_sector_theme_map_missing_is_cannot_assess():
    r = run(plan=Plan("FPT", entry_ref=100_000, stop=95_000, themes=None))
    assert r.status == "CANNOT_ASSESS" and any("THEME_MAP_MISSING" in x for x in r.reasons)


# ------------------------------------------------------------------ hypothetical sizing at a reference equity
@pytest.mark.parametrize("E,q", [(100_000_000, 0), (500_000_000, 200), (2_000_000_000, 1000)])
def test_hypothetical_equity_grid(E, q):
    r = hypothetical(PL, Market(median20_turnover=1_000_000_000_000, turnover_kind="MATCHED"), CLEAN, E)
    assert r.q_allowed == q and r.completeness == "HYPOTHETICAL"


# ------------------------------------------------------------------ property / fuzz: never round up, unknown never becomes a number
def test_fuzz_invariants():
    rnd = random.Random(20261113)
    for _ in range(400):
        E = rnd.choice([None, 50_000_000, 100_000_000, 500_000_000, 2_000_000_000])
        entry = rnd.choice([9_000, 25_050, 49_950, 50_000, 100_000, 215_500])
        stop = int(entry * rnd.choice([0.97, 0.95, 0.9, 0.8, 1.0, 1.02]))
        cfg = Config(fee_buy_rate=F(15, 10000), fee_sell_rate=F(15, 10000), tax_rate=F(1, 1000),
                     min_fee_buy=rnd.choice([0, 50_000]), min_fee_sell=rnd.choice([0, 50_000]),
                     entry_slip_ticks=rnd.choice([0, 1, 2]), stop_slip_ticks=rnd.choice([0, 1, 3]))
        a = Account(equity=E, settled_cash=rnd.choice([None, 10_000_000, E or 0]), unsettled=(), debt=rnd.choice([None, 0]),
                    positions=rnd.choice([None, ()]), pending=(), dd_multiplier=rnd.choice([F(1), F(1, 2), None]))
        m = Market(median20_turnover=rnd.choice([None, 5 * 10**9, 10**10, 10**11]), turnover_kind=rnd.choice(["MATCHED", "TOTAL", "UNKNOWN"]))
        r = size_position(Plan("ZZZ", entry_ref=entry, stop=stop, themes=("T",)), a, m, cfg)
        if r.status == "OK":
            assert r.q_allowed % 100 == 0 and r.q_allowed > 0
            for c in r.constraints.values():
                if c.state == "KNOWN": assert r.q_allowed <= c.q_shares and r.q_allowed <= c.q_lot
            assert E is not None and a.debt is not None and a.positions is not None and a.settled_cash is not None
        if r.status == "CANNOT_ASSESS": assert r.q_allowed is None
        if E is None: assert r.status != "OK"
        if stop >= entry: assert r.status == "INVALID_PLAN"


# ------------------------------------------------------------------ A24 sequential reservation uses the same constraints
def test_sequential_reservation_exhausts_joint_stress():
    from sizing_ref import reserve_all
    plans = [Plan(s, entry_ref=100_000, stop=95_000, themes=(f"T{i}",)) for i, s in enumerate(["A", "B", "C", "D"])]
    mk = {s: Market(median20_turnover=10**12, turnover_kind="MATCHED") for s in "ABCD"}
    out = reserve_all(plans, acct(2_000_000_000), mk, CLEAN)
    assert [r.q_allowed for r in out] == [1000, 1000, 1000, 0]              # 3 x 19.6m = 58.8m of the 60m joint cap
    assert out[3].reasons[0] == "ZERO_SUBLOT:JOINT" and out[3].constraints["JOINT"].q_shares == 61


def test_A17_sale_net_has_no_second_slippage_deduction():
    from sizing_ref import Costs
    c = Costs(Config(fee_sell_rate=F(0), tax_rate=F(1, 1000)))
    assert 30_000_000 - c.sell_cost(30_000_000) == 29_970_000                # R09's corrected A17 figure, not 29,931,000


# ------------------------------------------------------------------ round-1 additions
def cfgx(**kw): return Config(**{**CLEAN.__dict__, **kw})


def test_vol_based_stress_floor_is_chain_and_rises_with_sigma():
    pl = lambda sg: Plan("FPT", entry_ref=100_000, stop=95_000, themes=("TECH",), sigma20=sg)
    c = cfgx(vol_m=F(4))
    lo = run(plan=pl(F(14, 1000)), a=acct(2_000_000_000), cfg=c)           # 4*1.4%*3.1623 = 17.7% < chain 19.56%
    mid = run(plan=pl(F(23, 1000)), a=acct(2_000_000_000), cfg=c)          # 29.1%
    hi = run(plan=pl(F(35, 1000)), a=acct(2_000_000_000), cfg=c)           # 44.3%
    assert lo.constraints["STRESS"].q_shares == run(a=acct(2_000_000_000)).constraints["STRESS"].q_shares
    assert lo.constraints["STRESS"].q_shares > mid.constraints["STRESS"].q_shares > hi.constraints["STRESS"].q_shares
    assert run(plan=pl(None), a=acct(2_000_000_000), cfg=c).completeness == "PROVISIONAL"   # STRESS_VOL_UNKNOWN


def test_gap_allowance_lowers_planned_size_and_is_in_the_price():
    pl = Plan("X", entry_ref=30_000, stop=28_500, themes=("T",))
    a = acct(200_000_000)
    q0 = run(plan=pl, a=a).constraints["PLANNED"].q_shares
    q1 = run(plan=pl, a=a, cfg=cfgx(gap_allowance=F(25, 1000))).constraints["PLANNED"].q_shares
    assert q0 == 666 and q1 == 1_000_000 // 2_250                           # exit 27,750 -> 2,250/sh (stop 28,500 - 750)


def test_joint_corr_admits_more_than_additive_and_unknown_group_gets_no_credit():
    def mk(group_new, group_old):
        pos = (Position("AAA", 500, 100_000, 95_000, themes=("RE",), group=group_old),)
        return run(plan=Plan("FPT", entry_ref=100_000, stop=95_000, themes=("TECH",), group=group_new), a=acct(500_000_000, positions=pos), cfg=cfgx(r_stress=F(1, 10), r_trade=F(1, 10), heat_cap=F(1, 2), name_cap=F(1, 2), sector_cap=F(1, 2)))
    add = mk("TECH", "RE"); 
    cor = run(plan=Plan("FPT", entry_ref=100_000, stop=95_000, themes=("TECH",), group="TECH"),
              a=acct(500_000_000, positions=(Position("AAA", 500, 100_000, 95_000, themes=("RE",), group="RE"),)),
              cfg=cfgx(r_stress=F(1, 10), r_trade=F(1, 10), heat_cap=F(1, 2), name_cap=F(1, 2), sector_cap=F(1, 2), joint_agg="CORR"))
    assert cor.constraints["JOINT"].q_shares > add.constraints["JOINT"].q_shares
    unk = mk(None, "RE")                                                   # group unknown -> rho = 1 -> equals additive
    assert unk.constraints["JOINT"].q_shares == add.constraints["JOINT"].q_shares


def test_joint_corr_with_rho_one_equals_additive_exactly():
    pos = (Position("AAA", 500, 100_000, 95_000, themes=("RE",), group="RE"),)
    base = dict(r_stress=F(1, 10), r_trade=F(1, 10), heat_cap=F(1, 2), name_cap=F(1, 2), sector_cap=F(1, 2))
    pl = Plan("FPT", entry_ref=100_000, stop=95_000, themes=("TECH",), group="TECH")
    a = run(plan=pl, a=acct(500_000_000, positions=pos), cfg=cfgx(**base))
    c = run(plan=pl, a=acct(500_000_000, positions=pos), cfg=cfgx(**base, joint_agg="CORR", rho_cross=F(1)))
    assert a.constraints["JOINT"].q_shares == c.constraints["JOINT"].q_shares


def test_drawdown_multiplier_scales_stress_budget_so_it_is_not_dormant():
    q = lambda m, **k: run(a=acct(500_000_000, dd_multiplier=m), cfg=cfgx(**k)).q_allowed
    assert q(F(1)) == 200 and q(F(1, 2)) == 100 and q(F(0)) == 0
    assert q(F(1, 2), dd_scales_stress=False) == 200                         # handoff literal reading: multiplier dormant


def test_equity_includes_receivable_but_cash_excludes_it_until_usable():
    # equity 500m = 100m cash + 400m receivable; buy session before settlement: only 100m is spendable
    a = acct(500_000_000, cash=100_000_000, unsettled=((9, 400_000_000),))
    r = run(a=a, plan=Plan("FPT", entry_ref=100_000, stop=95_000, themes=("TECH",), exec_session=4))
    assert r.constraints["CASH"].q_shares == 1_000 and "EQUITY_COMPONENT_MISMATCH" not in r.reasons
    assert r.q_allowed == 200                                                # risk % uses E=500m incl. receivable
    bad = run(a=acct(500_000_000, cash=100_000_000, unsettled=()))           # receivable forgotten: equity cannot be reconciled
    assert "EQUITY_COMPONENT_MISMATCH" in bad.reasons and bad.completeness == "PROVISIONAL"


def test_missing_stop_does_not_truncate_joint_sum():
    pos = (Position("AAA", 300, 100_000, None, themes=("RE",)), Position("BBB", 300, 100_000, 95_000, themes=("RE",)))
    r = run(a=acct(500_000_000, positions=pos))
    assert r.status == "CANNOT_ASSESS" and r.constraints["JOINT"].why == "used=%d" % (2 * 300 * 19_600)
