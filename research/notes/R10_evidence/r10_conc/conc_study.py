"""R10 concentration analyst: overlapping-theme methods vs realised co-movement.
Read-only on data/market_daily.sqlite (mode=ro). No vnstock calls. numpy/pandas only.
Run: ~/.venv/Scripts/python.exe conc_study.py
Prices are adjusted (ratios only). Liquidity gate uses adjusted close * unadjusted volume, a RANKING proxy only.
"""
import sqlite3, sys, json
import numpy as np, pandas as pd

DB = r"file:D:/AI/VN_Stock_Scanner/data/market_daily.sqlite?mode=ro"
rng = np.random.default_rng(20261113)
OUT = {}

c = sqlite3.connect(DB, uri=True)
sym = pd.read_sql("select symbol, exchange, icb_code_lv2 from symbols where exchange='HOSE'", c)
bars = pd.read_sql("select symbol,d,close,volume from daily_bars where d>='2024-06-01' and symbol in "
                   "(select symbol from symbols where exchange='HOSE')", c)
idx = pd.read_sql("select d from daily_bars where symbol='VNINDEX' order by d", c) if False else None
close = bars.pivot(index="d", columns="symbol", values="close").sort_index()
vol = bars.pivot(index="d", columns="symbol", values="volume").sort_index()
sessions = close.index[-500:]                      # last 500 HOSE sessions
close, vol = close.loc[sessions], vol.loc[sessions]
est, tst = sessions[:250], sessions[250:]
print("sessions", sessions[0], sessions[-1], "est", est[0], est[-1], "test", tst[0], tst[-1])

# liquid universe: median 60-session turnover >= 10bn VND (adjusted-price proxy), >=95% coverage both windows
turn = (close * 1000 * vol).iloc[-60:].median()
cov_e = close.loc[est].notna().mean(); cov_t = close.loc[tst].notna().mean()
uni = [s for s in close.columns if turn.get(s, 0) >= 1e10 and cov_e[s] >= .95 and cov_t[s] >= .95]
ICB = sym.set_index("symbol").icb_code_lv2.to_dict()
print("liquid universe", len(uni))
OUT["n_universe"] = len(uni)
OUT["icb_counts"] = pd.Series([ICB[s] for s in uni]).value_counts().to_dict()

ret = close[uni].pct_change(fill_method=None)
ew = ret.mean(axis=1)                               # equal-weight 'market'
res = ret.sub(ew, axis=0)                           # market-residual returns

def corr(df): return df.corr(min_periods=100).fillna(0.0).values

def avg_link(C, K):
    """Average-linkage agglomerative clustering on distance sqrt(2(1-rho)); returns labels (K clusters)."""
    n = C.shape[0]; D = np.sqrt(np.maximum(2 * (1 - C), 0)); np.fill_diagonal(D, 0)
    clus = {i: [i] for i in range(n)}
    Dm = {(i, j): D[i, j] for i in range(n) for j in range(i + 1, n)}
    while len(clus) > K:
        (a, b) = min(Dm, key=Dm.get)
        na, nb = len(clus[a]), len(clus[b])
        new = a
        for k in clus:
            if k in (a, b): continue
            dak = Dm[(min(a, k), max(a, k))]; dbk = Dm[(min(b, k), max(b, k))]
            Dm[(min(a, k), max(a, k))] = (na * dak + nb * dbk) / (na + nb)
        for k in list(clus):
            Dm.pop((min(b, k), max(b, k)), None)
        clus[a] += clus.pop(b)
    lab = np.zeros(n, int)
    for ci, (_, m) in enumerate(clus.items()):
        lab[m] = ci
    return lab

Ce = corr(res.loc[est]); Ct = corr(res.loc[tst])
n = len(uni)
K = 12
lab_e = avg_link(Ce, K)
lab_t = avg_link(Ct, 20)
OUT["cluster_sizes_est"] = sorted(np.bincount(lab_e).tolist(), reverse=True)
OUT["cluster_sizes_test"] = sorted(np.bincount(lab_t).tolist(), reverse=True)

# ICB purity vs correlation clusters (estimation window): adjusted Rand-ish via pair agreement
icb = np.array([ICB[s] for s in uni])
same_icb = icb[:, None] == icb[None, :]; same_e = lab_e[:, None] == lab_e[None, :]; same_t = lab_t[:, None] == lab_t[None, :]
iu = np.triu_indices(n, 1)
OUT["pairs_same_icb"] = int(same_icb[iu].sum())
OUT["P(same est cluster | same ICB)"] = float(same_e[iu][same_icb[iu]].mean())
OUT["P(same est cluster | diff ICB)"] = float(same_e[iu][~same_icb[iu]].mean())
OUT["P(same test cluster | same est cluster)"] = float(same_t[iu][same_e[iu]].mean())
OUT["P(same test cluster | diff est cluster)"] = float(same_t[iu][~same_e[iu]].mean())

# ---- overlapping theme tags: ICB lv2 + own est-cluster + any other est-cluster whose mean corr with stock >= theta
def build_tags(theta):
    tags = []
    for i in range(n):
        T = {("ICB", icb[i]), ("CL", lab_e[i])}
        for k in range(K):
            if k == lab_e[i]: continue
            m = [j for j in np.where(lab_e == k)[0] if j != i]
            if m and Ce[i, m].mean() >= theta: T.add(("CL", k))
        tags.append(sorted(T, key=str))
    return tags

def loadings(tags):
    """Learned fractional weights: NNLS (projected, clipped) of est residual return on leave-one-out theme means, normalised to 1."""
    R = res.loc[est].fillna(0.0).values; W = []
    members = {}
    for i, T in enumerate(tags):
        for t in T: members.setdefault(t, []).append(i)
    for i, T in enumerate(tags):
        X = []
        for t in T:
            m = [j for j in members[t] if j != i]
            X.append(R[:, m].mean(axis=1) if m else np.zeros(R.shape[0]))
        X = np.array(X).T
        b = np.linalg.lstsq(X, R[:, i], rcond=None)[0]
        b = np.clip(b, 0, None)
        b = b / b.sum() if b.sum() > 0 else np.ones(len(T)) / len(T)
        W.append(dict(zip(T, b)))
    return W

def exposure(method, w, tags, learned=None, lam=0.5):
    E = {}
    for i, wi in w.items():
        T = tags[i]
        if method == "full":
            for t in T: E[t] = E.get(t, 0) + wi
        elif method == "equal_split":
            for t in T: E[t] = E.get(t, 0) + wi / len(T)
        elif method == "learned":
            for t in T: E[t] = E.get(t, 0) + wi * learned[i][t]
        elif method == "primary_only":
            t = ("ICB", icb[i]); E[t] = E.get(t, 0) + wi
        elif method == "primary_plus_half":
            for t in T: E[t] = E.get(t, 0) + wi * (1.0 if t[0] == "ICB" else lam)
        else: raise ValueError(method)
    return E

def U(method, w, tags, learned=None):
    E = exposure(method, w, tags, learned); return max(E.values()) if E else 0.0

Rt = res.loc[tst].fillna(0.0).values; Raw = ret.loc[tst].fillna(0.0).values

def realised(w):
    ids = list(w); wv = np.array([w[i] for i in ids])
    r = Rt[:, ids]; p = r @ wv
    var_ind = (wv ** 2 * r.var(axis=0, ddof=1)).sum()
    vif = p.var(ddof=1) / var_ind
    # independent clustering (test window): max cluster weight
    cw = {}
    for i, wi in w.items(): cw[lab_t[i]] = cw.get(lab_t[i], 0) + wi
    pr = Raw[:, ids] @ wv; k = int(np.ceil(0.05 * len(pr)))
    cvar5 = -np.sort(pr)[:k].mean()
    rcvar5 = -np.sort(p)[:k].mean()
    return dict(vif=vif, cl_max=max(cw.values()), cvar5=cvar5, rcvar5=rcvar5)

METHODS = ["primary_only", "full", "equal_split", "learned", "primary_plus_half"]
CAP, NAME, MAXN, NCAND = 0.20, 0.10, 10, 12

def fill(method, tags, learned, order):
    w = {}
    for i in order:
        if i in w or len(w) >= MAXN: continue
        w[i] = NAME
        if U(method, w, tags, learned) > CAP + 1e-12: del w[i]
    return w

def sim(theta, trials=1500, hot=9.0, label=""):
    tags = build_tags(theta); learned = loadings(tags)
    mm = [len(t) for t in tags]
    rows = []
    for _ in range(trials):
        seed = rng.integers(n); S = set(tags[seed])
        p = np.array([1 + hot * (len(S & set(tags[j])) > 0) for j in range(n)], float); p /= p.sum()
        order = rng.choice(n, size=NCAND, replace=False, p=p)
        for m in METHODS:
            w = fill(m, tags, learned, order)
            r = realised(w); r.update(method=m, gross=sum(w.values()), n=len(w),
                                      full_util=U("full", w, tags), split_util=U("equal_split", w, tags))
            rows.append(r)
    df = pd.DataFrame(rows)
    g = df.groupby("method").agg(gross=("gross", "mean"), names=("n", "mean"), vif=("vif", "mean"),
                                 cl_max=("cl_max", "mean"), p_cl_gt20=("cl_max", lambda x: (x > .2 + 1e-9).mean()),
                                 cvar5_eq=("cvar5", "mean"), rcvar5=("rcvar5", "mean"), full_util=("full_util", "mean"),
                                 p_full_gt20=("full_util", lambda x: (x > .2 + 1e-9).mean()),
                                 p_full_gt40=("full_util", lambda x: (x > .4 + 1e-9).mean()),
                                 split_util=("split_util", "mean")).round(4)
    g["rcvar5_per_gross"] = (g.rcvar5 / g.gross).round(4); g["cvar5_per_gross"] = (g.cvar5_eq / g.gross).round(4)
    print(f"\n== fill-to-cap sim, theta={theta}, hot={hot}, mean themes/stock={np.mean(mm):.2f} "
          f"(min {min(mm)}, max {max(mm)}), share multi-theme(>=3)={np.mean(np.array(mm)>=3):.2f}")
    print(g.loc[METHODS].to_string())
    return g, float(np.mean(mm))

def ranking(theta, trials=3000):
    """Which method's utilisation best ranks realised co-movement, for FIXED random 6-name x 8% books (hot-clustered)?"""
    tags = build_tags(theta); learned = loadings(tags); rows = []
    for _ in range(trials):
        seed = rng.integers(n); S = set(tags[seed])
        p = np.array([1 + 4 * (len(S & set(tags[j])) > 0) for j in range(n)], float); p /= p.sum()
        ids = rng.choice(n, size=6, replace=False, p=p); w = {int(i): 0.08 for i in ids}
        r = realised(w); r.update({m: U(m, w, tags, learned) for m in METHODS}); rows.append(r)
    df = pd.DataFrame(rows)
    out = {}
    for m in METHODS:
        out[m] = {"spearman_vs_vif": float(df[m].rank().corr(df.vif.rank())),
                  "spearman_vs_cl_max": float(df[m].rank().corr(df.cl_max.rank())),
                  "mean_util": float(df[m].mean()),
                  "share_util_le_cap_but_cl_gt_cap": float(((df[m] <= .2 + 1e-9) & (df.cl_max > .2 + 1e-9)).mean()),
                  "share_util_gt_cap": float((df[m] > .2 + 1e-9).mean())}
    print(f"\n== ranking, theta={theta}"); print(pd.DataFrame(out).T.round(3).to_string())
    return out

def pair_dose(theta):
    """In-sample shared-theme count vs OUT-OF-SAMPLE residual correlation and lower-tail co-exceedance."""
    tags = build_tags(theta); sets = [set(t) for t in tags]
    qr = np.nanquantile(Rt, 0.10, axis=0)
    low = Rt <= qr                                  # each stock's worst 10% test days
    rows = []
    for i in range(n):
        for j in range(i + 1, n):
            k = len(sets[i] & sets[j])
            # lower-tail co-exceedance: P(j in its worst10% | i in its worst10%)
            ci = low[:, i].sum()
            rows.append((k, Ct[i, j], (low[:, i] & low[:, j]).sum() / ci))
    d = pd.DataFrame(rows, columns=["shared", "corr_test", "coexc"])
    g = d.groupby(d.shared.clip(upper=3)).agg(pairs=("corr_test", "size"), mean_corr=("corr_test", "mean"),
                                              mean_coexc=("coexc", "mean")).round(4)
    print(f"\n== pair dose-response, theta={theta} (independence coexc = 0.10)"); print(g.to_string())
    return g

if __name__ == "__main__":
    res_out = {}
    for th in (0.04, 0.08, 0.12, 9.0):
        g, mt = sim(th); res_out[f"sim_theta{th}"] = {"mean_themes": mt, **json.loads(g.to_json(orient="index"))}
        res_out[f"rank_theta{th}"] = ranking(th)
        res_out[f"pair_theta{th}"] = json.loads(pair_dose(th).to_json(orient="index"))
    # ICB-only theme world (disjoint): all fullish methods coincide
    OUT.update(res_out)
    json.dump(OUT, open(r"C:/Users/admin/AppData/Local/Temp/claude/31a536ebb6530439/aaee311c-70ee-465d-80cf-c95d3cf3e118/scratchpad/r10_conc/conc_study_out.json", "w"), indent=1, default=str)
    print("\nbasic:", {k: v for k, v in OUT.items() if not k.startswith(("sim", "rank", "pair"))})
