"""Round 1: what must the drawdown multiplier scale? Sizing-engineer budgets inside the proxy.
Budgets (A, from handoff 11): planned 0.5% of E, stress 1% at shock 19.56%, heat 1.5%, joint 3%, name 10%.
Stop distance s = clip(2*sigma20, 3%, 12%) (A) checked at the close, exit at next open (EOD stop). Costs 0.5% round trip in risk/share.
Multiplier m in {1, 1/2, 0} from the gate (E_mid unit value). (a) scales planned only; (b) scales planned, stress, heat, joint.
"""
import sys, json, numpy as np, pandas as pd
sys.path.insert(0, r"..")
import dd_gate_sim as S
from dd_gate_sim import Gate, stats, HOLD, MOM, N_LIQ, COST_BUY, COST_SELL

SLOTS = 5; SHOCK = 0.1956; C_RT = 0.005
B_PLAN, B_STRESS, B_HEAT, B_JOINT, B_NAME = 0.005, 0.01, 0.015, 0.03, 0.10


def run(px, dates, scope="none", peak_mode="review", cool=20):
    O, C, V = px["open"].values, px["close"].values, px["volume"].values
    n, m_ = C.shape
    cf = pd.DataFrame(C).ffill(limit=5).values
    ret = np.full_like(cf, np.nan); ret[1:] = cf[1:] / cf[:-1] - 1
    sig = np.full_like(cf, np.nan); sig[MOM:] = cf[MOM:] / cf[:-MOM] - 1
    turn = pd.DataFrame(np.nan_to_num(C * V)).rolling(20, min_periods=10).median().values
    vol20 = pd.DataFrame(ret).rolling(20, min_periods=15).std().values
    gate = Gate(scope != "none", peak_mode=peak_mode, cool=cool)
    cash, pos, rows, pend = 1.0, [], [], None
    bind = {"plan": 0, "stress": 0, "heat": 0, "joint": 0, "name": 0, "cash": 0}
    nent = 0
    for i in range(60, n):
        keep = []
        for p in pos:
            if i >= p["exit_i"]:
                o, pc, v = O[i, p["j"]], cf[i - 1, p["j"]], V[i, p["j"]]
                if not (v > 0 and np.isfinite(o)) or (o / pc - 1) <= -0.069:
                    keep.append(p); continue
                cash += p["sh"] * o * (1 - COST_SELL)
            else:
                keep.append(p)
        pos = keep
        if pend is not None and len(pos) < SLOTS and pend["mult"] > 0:
            held = {p["j"] for p in pos}
            E = pend["E"]; mult = pend["mult"]
            mp = mult
            ms = mult if scope == "all" else 1.0
            for j in pend["cands"]:
                if j in held:
                    continue
                o, pc, v = O[i, j], cf[i - 1, j], V[i, j]
                if not (v > 0 and np.isfinite(o)) or (o / pc - 1) >= 0.069:
                    continue
                s = float(np.clip(2 * (vol20[i - 1, j] if np.isfinite(vol20[i - 1, j]) else 0.03), 0.03, 0.12))
                used_heat = sum(p["sh"] * p["last"] * p["rk"] for p in pos)
                used_joint = sum(p["sh"] * p["last"] * (SHOCK + 0.005) for p in pos)
                caps = {"plan": B_PLAN * mp * E / (s + C_RT),
                        "stress": B_STRESS * ms * E / (SHOCK + C_RT),
                        "heat": max(0.0, B_HEAT * ms * E - used_heat) / (s + C_RT),
                        "joint": max(0.0, B_JOINT * ms * E - used_joint) / (SHOCK + C_RT),
                        "name": B_NAME * E,
                        "cash": cash / (1 + COST_BUY)}
                k = min(caps, key=caps.get); alloc = caps[k]
                if alloc <= 0.0005 * E:
                    bind[k] += 1; break
                bind[k] += 1; nent += 1
                cash -= alloc * (1 + COST_BUY)
                pos.append(dict(j=j, sh=alloc / o, exit_i=i + HOLD, last=o, stop=o * (1 - s), rk=s + C_RT))
                break
        for p in pos:
            if np.isfinite(C[i, p["j"]]) and V[i, p["j"]] > 0:
                p["last"] = C[i, p["j"]]
                if p["last"] <= p["stop"] and p["exit_i"] > i + 1:
                    p["exit_i"] = i + 1
        mv = sum(p["sh"] * p["last"] for p in pos)
        e_mid = cash + mv
        mult, dd, state = gate.step(e_mid)
        rows.append(dict(d=dates[i], e_mid=e_mid, expo=mv / e_mid, state=state, npos=len(pos)))
        t = turn[i]; ok = np.isfinite(t) & (V[i] > 0) & np.isfinite(sig[i])
        if ok.sum() >= N_LIQ:
            thr = np.sort(t[ok])[-N_LIQ]
            cand = np.where(ok & (t >= thr))[0]; cand = cand[np.argsort(-sig[i, cand])][:10]
            pend = dict(cands=list(cand), mult=mult, E=e_mid)
        else:
            pend = None
    df = pd.DataFrame(rows).set_index("d")
    return df, gate, bind, nent


if __name__ == "__main__":
    px, dates, idx = S.build()
    out = {}
    for name, scope, pm in [("none", "none", "review"), ("a_planned_only_review20", "planned", "review"),
                            ("b_all_budgets_review20", "all", "review"),
                            ("a_planned_only_hwm", "planned", "hwm"), ("b_all_budgets_hwm", "all", "hwm")]:
        df, g, bind, nent = run(px, dates, scope, pm)
        st = stats(df.e_mid, df.expo, df.state)
        st["entries"] = nent; st["binding_counts"] = bind
        out[name] = st
        print(name, json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in st.items()}))
    json.dump(out, open("sim_sized_results.json", "w"), indent=1, default=float)
