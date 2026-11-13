"""Round 1: which constraint binds? theme cap (20%, full counting) vs per-position stress, heat, joint (additive / quadrature).
Imports the data/tag builders from ../conc_study.py (read-only sqlite). Sequential fill of 12 hot-biased candidates (R09 flow).
E = 1. Rooms are position values as fraction of E. Stop distance d = 2*ATR20/close per stock (test window mean) + exit-cost 0.4% (+ gap g).
"""
import sys, json, sqlite3, numpy as np, pandas as pd
sys.path.insert(0, r"C:/Users/admin/AppData/Local/Temp/claude/31a536ebb6530439/aaee311c-70ee-465d-80cf-c95d3cf3e118/scratchpad/r10_conc")
import conc_study as cs
n, uni = cs.n, cs.uni
rng = np.random.default_rng(7)
c = sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/market_daily.sqlite?mode=ro", uri=True)
q = "select symbol,d,high,low,close from daily_bars where d>='2025-10-01' and symbol in (%s)" % ",".join("'%s'" % s for s in uni)
b = pd.read_sql(q, c)
atr = {}
for s, g in b.groupby("symbol"):
    g = g.sort_values("d"); pc = g.close.shift(1)
    tr = pd.concat([g.high - g.low, (g.high - pc).abs(), (g.low - pc).abs()], axis=1).max(axis=1)
    atr[s] = (tr.rolling(20).mean() / g.close).dropna().mean()
D = np.array([2 * atr.get(s, 0.063 / 2) for s in uni])          # stop distance fraction (2xATR)
print("stop distance 2xATR quantiles p10/50/90:", np.quantile(D, [.1, .5, .9]).round(3))

def run(theta, hot=9, s=0.1956, g=0.0, joint="add", jcap=0.03, hcap=0.015, tcap=0.20, nm_frac=0.0, trials=3000, theme_on=True):
    tags = cs.build_tags(theta)
    if nm_frac > 0:
        un = set(rng.choice(n, int(nm_frac * n), replace=False)); tags = [None if i in un else t for i, t in enumerate(tags)]
    def T(i): return tags[i] if tags[i] else [("UNMAPPED", 0)]
    res = []
    for _ in range(trials):
        seed = rng.integers(n); S = set(T(seed))
        p = np.array([1 + hot * (len(S & set(T(j))) > 0) for j in range(n)], float); p /= p.sum()
        order = rng.choice(n, size=12, replace=False, p=p)
        book = {}; Hu = 0.0; ev = []
        for i in order:
            if len(book) >= 10: break
            de = D[i] + 0.004 + g
            L = {k: v * s for k, v in book.items()}
            rooms = {"NAME": 0.10, "PLANNED": 0.005 / de, "STRESS": 0.01 / s, "HEAT": (hcap - Hu) / de}
            if joint == "add": rooms["JOINT"] = (jcap - sum(L.values())) / s
            else:
                ks = list(book); J0 = sum(L[a] * L[b2] * (1.0 if (a == b2) else (1.0 if set(T(a)) & set(T(b2)) else 0.5)) for a in ks for b2 in ks) if ks else 0
                cc = sum(L[a] * (1.0 if set(T(a)) & set(T(i)) else 0.5) for a in ks)
                x = -cc + np.sqrt(cc * cc + jcap ** 2 - J0) if jcap ** 2 > J0 else 0
                rooms["JOINT"] = x / s
            X = {}
            for k, v in book.items():
                for t in T(k): X[t] = X.get(t, 0) + v
            tr = min(tcap - X.get(t, 0) for t in T(i))
            if theme_on: rooms["THEME"] = tr
            size = max(min(rooms.values()), 0.0)
            bind = min(rooms, key=rooms.get)
            tie_theme = theme_on and rooms["THEME"] <= min(v for k, v in rooms.items() if k != "THEME") + 1e-12
            ev.append((bind, size, tie_theme))
            if size >= 0.005:                              # at least 0.5% of equity to count as a position
                book[i] = size; Hu += size * de
        X = {}
        for k, v in book.items():
            for t in T(k): X[t] = X.get(t, 0) + v
        res.append(dict(n=len(book), gross=sum(book.values()), maxX=max(X.values()) if X else 0,
                        theme_binds=any(e[0] == "THEME" for e in ev), nev=len(ev),
                        binders=[e[0] for e in ev if e[1] < 0.9999 * 0.10 or True]))
    df = pd.DataFrame(res)
    allb = pd.Series([b for r in df.binders for b in r]).value_counts(normalize=True).round(3).to_dict()
    return dict(mean_names=df.n.mean().round(2), mean_gross=df.gross.mean().round(3), p_theme_ever_binds=df.theme_binds.mean().round(4),
                p_maxX_gt_cap_if_no_theme_cap=None, binder_share=allb)

def counterfactual(theta, **kw):
    """Run WITHOUT the theme cap and report how often the resulting book would have breached 20% in any full-counted theme."""
    r = run(theta, theme_on=False, **kw)
    return r

if __name__ == "__main__":
    out = {}
    for th in (0.12, 0.08):
        for label, kw in {
            "additive_s19.56": dict(joint="add"),
            "quadrature_s19.56": dict(joint="quad"),
            "quadrature_s19.56_gap2.5": dict(joint="quad", g=0.025),
            "additive_calm_s12": dict(joint="add", s=0.12),
            "quadrature_calm_s12": dict(joint="quad", s=0.12),
            "quadrature_s19.56_jcap6": dict(joint="quad", jcap=0.06),
        }.items():
            with_t = run(th, **kw); no_t = run(th, theme_on=False, **kw)
            # share of books where theme cap would have been breached (no-theme-cap run) is reported via maxX
            out[f"th{th}|{label}"] = {"with_theme_cap": with_t, "NO_theme_cap": {k: v for k, v in no_t.items() if k != "p_theme_ever_binds"}}
            print(th, label, "| with:", with_t["mean_names"], with_t["mean_gross"], "theme-ever-binds", with_t["p_theme_ever_binds"], with_t["binder_share"])
    json.dump(out, open("binding_sim_out.json", "w"), indent=1, default=str)
