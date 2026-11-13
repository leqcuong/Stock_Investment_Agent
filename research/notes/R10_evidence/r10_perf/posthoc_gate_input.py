"""Apples-to-apples: same V0 account path (no rule), gate evaluated post hoc on E_mid vs E_low."""
import json, numpy as np, pandas as pd
from dd_gate_sim import Gate
p = pd.read_csv("sim_v0_path.csv", index_col=0)
out = {}
for mode, kw in (("hwm", dict(peak_mode="hwm")), ("review20", dict(peak_mode="review", cool=20)), ("roll60", dict(peak_mode="roll60"))):
    for col in ("e_mid", "e_low"):
        g = Gate(True, **kw); st = []
        for v in p[col].values:
            st.append(g.step(v)[2])
        s = np.array(st)
        out[f"{mode}_{col}"] = dict(share_HALF=float((s=="HALF").mean()), share_PAUSE=float((s=="PAUSE").mean()),
            share_FULL=float((s=="FULL").mean()), state_changes=int((s[1:]!=s[:-1]).sum()),
            first_non_full_idx=int(np.argmax(s!="FULL")) if (s!="FULL").any() else None)
# first trigger date per metric under hwm
for col in ("e_mid","e_low"):
    g = Gate(True, peak_mode="hwm"); first = {}
    for d, v in zip(p.index, p[col].values):
        st = g.step(v)[2]
        for k in ("HALF","PAUSE"):
            if st==k or (k=="HALF" and st=="PAUSE"):
                first.setdefault(k, d)
    out[f"first_trigger_{col}"] = first
# unit value difference E_low vs E_mid at start (first 5 invested sessions)
out["start_gap_pp_first_invested_days"] = [round(float((p.e_mid.iloc[i]-p.e_low.iloc[i])/p.e_mid.iloc[i]*100),2) for i in range(1,6)]
# "false triggers": sessions where E_low gate is HALF/PAUSE but the E_mid drawdown from its own peak is < 4%
g1, g2 = Gate(True, peak_mode="hwm"), Gate(True, peak_mode="hwm"); fm=[]; 
dm=[];dl=[]
for a,b in zip(p.e_mid.values,p.e_low.values):
    dm.append(g1.step(a)[1]); dl.append(g2.step(b)[1])
dm,dl=np.array(dm),np.array(dl)
out["share_sessions_Elow_dd_ge4_while_Emid_dd_lt4"]=float(((dl>=.04)&(dm<.04)).mean())
out["mean_dd_gap_pp_(low_minus_mid)"]=float((dl-dm).mean()*100)
json.dump(out, open("posthoc_gate_input.json","w"), indent=1)
print(json.dumps(out, indent=1))
