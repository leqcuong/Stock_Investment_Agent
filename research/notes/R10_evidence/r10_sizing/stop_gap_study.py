"""R10 sizing: stop gap-through / realised-loss multiple study + ATR stop distance. READ-ONLY on the local DB.
Ratio quantities only (adjusted prices are fine for ratios, R09 R-PX-1). Liquidity ranking is an ADJ_PROXY.
Run: ~/.venv/Scripts/python.exe stop_gap_study.py
"""
import sqlite3, numpy as np, pandas as pd, json, sys
DB = r"file:D:/AI/VN_Stock_Scanner/data/market_daily.sqlite?mode=ro"
c = sqlite3.connect(DB, uri=True)
sy = pd.read_sql("select symbol from symbols where exchange='HOSE'", c).symbol.tolist()
df = pd.read_sql("select symbol,d,open,high,low,close,volume from daily_bars where d>='2022-01-01' and symbol in (%s)"
                 % ",".join("'%s'" % s for s in sy), c)
df["d"] = pd.to_datetime(df.d)
df = df[df.volume > 0].sort_values(["symbol", "d"])
df["tv"] = df.close * 1000 * df.volume
liq = df[df.d >= "2025-01-01"].groupby("symbol").tv.median().sort_values(ascending=False)
univ = liq.head(120).index.tolist()
print("universe", len(univ), "median adj turnover of 120th", float(liq.iloc[119]))
STOPS = [0.03, 0.05, 0.07, "ATR2"]
H = 20
res = {str(s): dict(n=0, trig=0, gap=0, R=[], pre=0, pre_gap=0, dist=[], trig_late=0, gap_late=0, R_late=[], gap_all_entries=0) for s in STOPS}
for sym in univ:
    g = df[df.symbol == sym].reset_index(drop=True)
    o, h, l, cl, d = g.open.values, g.high.values, g.low.values, g.close.values, g.d.values
    pc = np.r_[np.nan, cl[:-1]]
    tr = np.maximum.reduce([h - l, np.abs(h - pc), np.abs(l - pc)])
    atr = pd.Series(tr).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean().values  # Wilder
    n = len(g)
    for t in range(15, n - H - 4):
        if d[t] < np.datetime64("2022-09-01") or d[t] > np.datetime64("2026-09-30"): continue
        e = t + 1
        if (d[e + 3 + H - 1] - d[e]) / np.timedelta64(1, "D") > 45: continue   # gap in data
        P = o[e]
        if not P > 0: continue
        for s in STOPS:
            x = 2 * atr[t] / cl[t] if s == "ATR2" else s
            if not np.isfinite(x) or x <= 0.005 or x >= 0.4: continue
            S = P * (1 - x)
            r = res[str(s)]; r["n"] += 1
            if s == "ATR2": r["dist"].append(x)
            pre_breach = l[e:e + 3].min() <= S             # touched while the lot is not yet sellable
            fill = None; gap = False
            for j in range(e + 3, e + 3 + H):
                if o[j] <= S: fill, gap = o[j], True; break
                if l[j] <= S: fill = S; break
            if pre_breach: r["pre"] += 1
            if fill is not None:
                r["trig"] += 1
                if gap: r["gap"] += 1
                if pre_breach and gap and j == e + 3: r["pre_gap"] += 1
                r["R"].append((P - fill) / (P - S))
                if gap: r["gap_all_entries"] += 1
                if j > e + 3:
                    r["trig_late"] += 1; r["gap_late"] += int(gap); r["R_late"].append((P - fill) / (P - S))
out = {}
for k, r in res.items():
    R = np.array(r["R"]); n = r["n"]
    out[k] = dict(n=n, p_trigger_20=round(r["trig"] / n, 4), p_gap_given_trigger=round(r["gap"] / max(r["trig"], 1), 4),
                  R_mean=round(float(R.mean()), 3), R_p90=round(float(np.percentile(R, 90)), 3),
                  R_p99=round(float(np.percentile(R, 99)), 3), share_R_gt_1_5=round(float((R > 1.5).mean()), 4),
                  share_R_gt_2=round(float((R > 2).mean()), 4),
                  pre_window_breach=round(r["pre"] / n, 4), pre_window_breach_then_gap_e3=round(r["pre_gap"] / max(r["trig"], 1), 4))
    RL = np.array(r["R_late"])
    out[k].update(p_gap_given_trigger_after_e3=round(r["gap_late"] / max(r["trig_late"], 1), 4),
                  gap_share_of_all_entries=round(r["gap_all_entries"] / n, 4),
                  R_mean_after_e3=round(float(RL.mean()), 3), R_p99_after_e3=round(float(np.percentile(RL, 99)), 3),
                  share_R_gt_1_5_after_e3=round(float((RL > 1.5).mean()), 4))
    if r["dist"]:
        dd = np.array(r["dist"]); out[k]["stop_dist_pct_p10_p50_p90"] = [round(float(np.percentile(dd, q)) * 100, 2) for q in (10, 50, 90)]
print(json.dumps(out, indent=1))
json.dump(out, open(r"C:\Users\admin\AppData\Local\Temp\claude\31a536ebb6530439\aaee311c-70ee-465d-80cf-c95d3cf3e118\scratchpad\r10_sizing\stop_gap_results.json", "w"), indent=1)
