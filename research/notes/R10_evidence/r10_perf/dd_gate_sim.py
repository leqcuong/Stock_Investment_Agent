"""Drawdown-gate quantitative check on LOCAL adjusted daily bars (ratios only; no VND levels).
Read-only DB. Run: ~/.venv/Scripts/python.exe dd_gate_sim.py
Strategy proxy: HOSE names (current listing), point-in-time top-100 by 20-session median of
adjusted close*volume (adjusted turnover is understated and survivor-biased: caveat), 20-session
momentum rank, 3 slots x 10% of E_mid, 10-session hold, <=1 entry/session, entry at next open,
exit at open after 10 sessions, skip ceiling-locked entry (>= +6.9% open vs prev close) and
floor-locked exit (<= -6.9%), costs per side: slip 0.10% + fee 0.15%, sale tax 0.10% (all A).
"""
import json, math, sys
import numpy as np, pandas as pd
from load_data import load

COST_BUY = 0.0010 + 0.0015
COST_SELL = 0.0010 + 0.0015 + 0.0010
HOLD, SLOTS, SLOT_PCT, N_LIQ, MOM = 10, 3, 0.10, 100, 20
HALF_AT, PAUSE_AT = 0.04, 0.06
Z, SELL_COST_LOW = 1.64, 0.0025


def build():
    sy, b, idx = load()
    b = b[(b.close > 0) & (b.open > 0) & (b.high >= b.low)].copy()
    px = {k: b.pivot(index="d", columns="symbol", values=k) for k in ("open", "close", "volume")}
    dates = px["close"].index
    return px, dates, idx


class Gate:
    """State machine. metric series fed each close; returns scale for NEW entries decided at this close.
    peak_mode: 'hwm' (never reset), 'review' (after cool-off sessions in PAUSE, peak := current), 'roll60'."""

    def __init__(self, enabled=True, peak_mode="hwm", cool=20, roll=60):
        self.on, self.mode, self.cool, self.roll = enabled, peak_mode, cool, roll
        self.peak, self.hist, self.paused_for, self.state, self.log = None, [], 0, "FULL", []
        self.flips = 0

    def step(self, u):
        self.hist.append(u)
        if self.peak is None:
            self.peak = u
        if self.mode == "roll60":
            self.peak = max(self.hist[-self.roll:])
        else:
            self.peak = max(self.peak, u)
        dd = 1 - u / self.peak
        if not self.on:
            return 1.0, dd, "FULL"
        new = "PAUSE" if dd >= PAUSE_AT else "HALF" if dd >= HALF_AT else "FULL"
        if new == "PAUSE":
            self.paused_for += 1
            if self.mode == "review" and self.paused_for >= self.cool:   # logged 'review': peak := current
                self.peak, new, self.paused_for = u, "FULL", 0
                self.log.append(len(self.hist))
        else:
            self.paused_for = 0
        if new != self.state:
            self.flips += 1
        self.state = new
        return {"FULL": 1.0, "HALF": 0.5, "PAUSE": 0.0}[new], dd, new


def run_strategy(px, dates, gate_metric="mid", gate_kw=None, enabled=True):
    O, C, V = px["open"].values, px["close"].values, px["volume"].values
    n, m = C.shape
    cf = pd.DataFrame(C).ffill(limit=5).values
    ret = np.full_like(cf, np.nan); ret[1:] = cf[1:] / cf[:-1] - 1
    sig = np.full_like(cf, np.nan); sig[MOM:] = cf[MOM:] / cf[:-MOM] - 1
    turn = pd.DataFrame(np.nan_to_num(C * V)).rolling(20, min_periods=10).median().values
    vol20 = pd.DataFrame(ret).rolling(20, min_periods=15).std().values
    gate = Gate(enabled, **(gate_kw or {}))
    gate_low = Gate(False)   # tracks E_low peak for reporting only
    cash, pos, trades = 1.0, [], []
    scale, state = 1.0, "FULL"
    rows = []
    start = 60
    pend = None
    for i in range(start, n):
        # ---- exits at the open of day i ----
        keep = []
        for p in pos:
            if i >= p["exit_i"]:
                o, pc, v = O[i, p["j"]], cf[i - 1, p["j"]], V[i, p["j"]]
                if not (v > 0 and np.isfinite(o)) or (o / pc - 1) <= -0.069:
                    keep.append(p); continue          # no trade / floor-locked: stays, in equity at the last close
                cash += p["sh"] * o * (1 - COST_SELL)
                trades.append((dates[p["entry_i"]], dates[i], p["j"], o / p["entry_px"] - 1))
            else:
                keep.append(p)
        pos = keep
        # ---- entry at the open of day i, signal and size from close i-1 ----
        if pend is not None and len(pos) < SLOTS:
            held = {p["j"] for p in pos}
            for j in pend["cands"]:
                if j in held:
                    continue
                o, pc, v = O[i, j], cf[i - 1, j], V[i, j]
                if not (v > 0 and np.isfinite(o)) or (o / pc - 1) >= 0.069:
                    continue
                alloc = min(pend["scale"] * SLOT_PCT * pend["E"], cash / (1 + COST_BUY))
                if alloc <= 0:
                    break
                cash -= alloc * (1 + COST_BUY)
                pos.append(dict(j=j, sh=alloc / o, exit_i=i + HOLD, last=o, entry_px=o, entry_i=i))
                break
        # ---- close i: mark, gate, next-entry decision ----
        for p in pos:
            if np.isfinite(C[i, p["j"]]) and V[i, p["j"]] > 0:
                p["last"] = C[i, p["j"]]
        mv = sum(p["sh"] * p["last"] for p in pos)
        e_mid = cash + mv
        hair = sum(p["sh"] * p["last"] * (Z * (vol20[i, p["j"]] if np.isfinite(vol20[i, p["j"]]) else 0.03) + SELL_COST_LOW) for p in pos)
        e_low = e_mid - hair
        g_in = e_mid if gate_metric == "mid" else e_low
        scale, dd, state = gate.step(g_in)
        gate_low.step(e_low)
        rows.append(dict(i=i, d=dates[i], e_mid=e_mid, e_low=e_low, expo=mv / e_mid, npos=len(pos), scale=scale,
                         state=state))
        # candidates
        t = turn[i]; ok = np.isfinite(t) & (V[i] > 0) & np.isfinite(sig[i])
        if ok.sum() >= N_LIQ:
            liq_thr = np.sort(t[ok])[-N_LIQ]
            cand = np.where(ok & (t >= liq_thr))[0]
            cand = cand[np.argsort(-sig[i, cand])][:10]
            pend = dict(cands=list(cand), scale=scale, E=e_mid)
        else:
            pend = None
    df = pd.DataFrame(rows).set_index("d")
    df.attrs["trades"] = trades
    return df, gate


def stats(eq, expo=None, state=None):
    u = eq / eq.iloc[0]
    peak = u.cummax(); dd = 1 - u / peak
    yrs = (len(u)) / 252
    underwater = (u < peak).astype(int)
    # longest underwater run
    run = best = 0
    for x in underwater.values:
        run = run + 1 if x else 0; best = max(best, run)
    out = dict(total_return=float(u.iloc[-1] - 1), cagr=float(u.iloc[-1] ** (1 / yrs) - 1), max_dd=float(dd.max()),
               longest_underwater_sessions=int(best), sessions=int(len(u)))
    out["calmar"] = out["cagr"] / out["max_dd"] if out["max_dd"] > 0 else None
    if expo is not None:
        out["mean_exposure"] = float(expo.mean()); out["share_sessions_invested"] = float((expo > 0).mean())
    if state is not None:
        s = state.values
        out["share_FULL"], out["share_HALF"], out["share_PAUSE"] = [float((s == k).mean()) for k in ("FULL", "HALF", "PAUSE")]
        out["state_changes"] = int((s[1:] != s[:-1]).sum())
        out["pause_entries"] = int(((s[1:] == "PAUSE") & (s[:-1] != "PAUSE")).sum())
        out["pause_exits"] = int(((s[1:] != "PAUSE") & (s[:-1] == "PAUSE")).sum())
        # longest consecutive PAUSE
        run = best = 0
        for x in s:
            run = run + 1 if x == "PAUSE" else 0; best = max(best, run)
        out["longest_pause_sessions"] = int(best)
    return out


# ---------------- overlay (exposure scaling of a base return stream), for the index and bootstrap ----------------
def overlay(base_ret, enabled=True, peak_mode="hwm", cool=20, cost_per_unit=0.002, start_u=1.0):
    g = Gate(enabled, peak_mode=peak_mode, cool=cool)
    u = start_u; prev_scale = 1.0; us = np.empty(len(base_ret)); sc = np.empty(len(base_ret), dtype=object)
    scale = 1.0
    for t, r in enumerate(base_ret):
        # scale decided at the previous close applies to today's return
        u *= 1 + scale * r - cost_per_unit * abs(scale - prev_scale)
        prev_scale = scale
        scale, dd, state = g.step(u)
        us[t] = u; sc[t] = state
    return us, sc, g


def dd_max(u):
    u = np.asarray(u); return float((1 - u / np.maximum.accumulate(u)).max())


def bootstrap(base_ret, n_paths=1000, block=20, seed=7, **kw):
    rng = np.random.default_rng(seed)
    N = len(base_ret); res = []
    for _ in range(n_paths):
        starts = rng.integers(0, N - block, size=N // block + 1)
        path = np.concatenate([base_ret[s:s + block] for s in starts])[:N]
        u0, _, _ = overlay(path, enabled=False)
        u1, s1, g1 = overlay(path, **kw)
        res.append((dd_max(u0), dd_max(u1), u0[-1] - 1, u1[-1] - 1, g1.flips, float(np.mean(s1 == "PAUSE")),
                    float(np.mean(np.abs(np.diff(np.where(s1 == 'PAUSE', 1, 0))))) ))
    a = np.array(res)
    return dict(paths=n_paths, block=block,
                median_maxdd_base=float(np.median(a[:, 0])), median_maxdd_rule=float(np.median(a[:, 1])),
                share_paths_maxdd_lower=float(np.mean(a[:, 1] < a[:, 0])),
                median_ret_base=float(np.median(a[:, 2])), median_ret_rule=float(np.median(a[:, 3])),
                share_paths_ret_higher=float(np.mean(a[:, 3] > a[:, 2])),
                median_state_changes=float(np.median(a[:, 4])), median_share_pause=float(np.median(a[:, 5])))


def conditional_stats(base_ret):
    """Kaminski-Lo style: does the base stream do better or worse after being >= 4% below its own peak?"""
    u = np.cumprod(1 + base_ret); dd = 1 - u / np.maximum.accumulate(u)
    prev_dd = np.r_[0, dd[:-1]]
    m = prev_dd >= HALF_AT
    ac1 = float(np.corrcoef(base_ret[1:], base_ret[:-1])[0, 1])
    fwd10 = pd.Series(base_ret).rolling(10).sum().shift(-10).values   # sum of next-10-day returns from t+1
    return dict(lag1_autocorr=ac1, mean_daily_ret_if_prev_dd_ge4=float(base_ret[m].mean()) if m.any() else None,
                mean_daily_ret_otherwise=float(base_ret[~m].mean()), share_days_prev_dd_ge4=float(m.mean()),
                n_days_dd_ge4=int(m.sum()))


if __name__ == "__main__":
    px, dates, idx = build()
    out = {}
    variants = {
        "V0_no_rule": dict(enabled=False),
        "V1_Emid_hwm_no_reset": dict(gate_metric="mid", gate_kw=dict(peak_mode="hwm")),
        "V2_Emid_review20_peak_reset": dict(gate_metric="mid", gate_kw=dict(peak_mode="review", cool=20)),
        "V3_Emid_rolling60_peak": dict(gate_metric="mid", gate_kw=dict(peak_mode="roll60")),
        "V4_Elow_hwm_no_reset": dict(gate_metric="low", gate_kw=dict(peak_mode="hwm")),
        "V5_Elow_review20_peak_reset": dict(gate_metric="low", gate_kw=dict(peak_mode="review", cool=20)),
    }
    frames = {}
    for k, kw in variants.items():
        df, g = run_strategy(px, dates, **kw)
        frames[k] = df
        s = stats(df.e_mid, df.expo, df.state)
        s["review_resets"] = len(g.log)
        # E_low drawdown of the same account, for reference
        s["max_dd_Elow_basis"] = stats(df.e_low)["max_dd"]
        out[k] = s
        print(k, json.dumps({a: (round(b, 4) if isinstance(b, float) else b) for a, b in s.items()}))
    base = frames["V0_no_rule"]
    # E_low haircut at 30% exposure: percentage points of equity
    hair_pp = ((base.e_mid - base.e_low) / base.e_mid)
    out["Elow_haircut_pp_of_equity"] = dict(mean_when_invested=float(hair_pp[base.expo > 0].mean() * 100),
                                            median_when_invested=float(hair_pp[base.expo > 0].median() * 100),
                                            p90=float(hair_pp[base.expo > 0].quantile(.9) * 100),
                                            mean_exposure_when_invested=float(base.expo[base.expo > 0].mean()))
    print("haircut", out["Elow_haircut_pp_of_equity"])
    # base daily return stream (no rule) for conditional stats and bootstrap
    r0 = base.e_mid.pct_change().dropna().values
    out["conditional_strategy"] = conditional_stats(r0)
    # index overlay
    ix = idx[idx.symbol == "VNINDEX"].set_index("d").close
    rix = ix.pct_change().dropna().values
    out["index_conditional"] = conditional_stats(rix)
    for name, kw in {"idx_no_rule": dict(enabled=False), "idx_hwm": dict(peak_mode="hwm"),
                     "idx_review20": dict(peak_mode="review", cool=20), "idx_roll60": dict(peak_mode="roll60")}.items():
        u, s, g = overlay(rix, **kw)
        st = stats(pd.Series(u), None, pd.Series(s))
        st["share_PAUSE"] = float(np.mean(s == "PAUSE")); st["review_resets"] = len(g.log)
        out[name] = st
        print(name, json.dumps({a: (round(b, 4) if isinstance(b, float) else b) for a, b in st.items()}))
    # bootstrap (block 20) on the strategy base stream and on the index
    for tag, stream in (("strategy_base", r0),
                        ("index", rix)):
        for mode, kw in (("hwm", dict(peak_mode="hwm")), ("review20", dict(peak_mode="review", cool=20)),
                         ("roll60", dict(peak_mode="roll60"))):
            b = bootstrap(stream, n_paths=500, **kw)
            out[f"bootstrap_{tag}_{mode}"] = b
            print("boot", tag, mode, json.dumps({a: round(v, 4) for a, v in b.items()}))
    base[["e_mid", "e_low", "expo", "state"]].to_csv("sim_v0_path.csv")
    json.dump(out, open("dd_gate_results.json", "w"), indent=1, default=float)
