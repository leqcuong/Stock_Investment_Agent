import numpy as np, pandas as pd
r=pd.read_pickle("atc_rows.pkl")
r['ret']=r.dc/r.pc-1
r['cl_ceil']=r.ret>=r.band-0.0015; r['cl_floor']=r.ret<=-(r.band-0.0015)
r['has_atc']=r.atc_vol>0
r['atc_share']=r.atc_vol/r.tot
r['ord_atc']=r.cap/r.atc_turn.replace(0,np.nan)
r['d_vwpre']=(r.dc/r.vw_pre-1)*1e4; r['d_vw5']=(r.dc/r.vw5-1)*1e4
for ex,g in r.groupby('ex'):
    if ex=='DELISTED': continue
    ga=g[g.has_atc]
    print(f"== {ex} n={len(g)} last-bar minute mode {g.last_hm.value_counts().head(2).to_dict()} has ATC-bar(>=14:45) share {g.has_atc.mean():.3f}")
    print("  close at ceiling edge %.4f floor edge %.4f"%(g.cl_ceil.mean(),g.cl_floor.mean()))
    print("  ATC share of day volume q10/50/90",ga.atc_share.quantile([.1,.5,.9]).round(4).tolist() if len(ga) else None)
    print("  order(cap)/ATC turnover q50/75/90/95, share>25%, >100%:",ga.ord_atc.quantile([.5,.75,.9,.95]).round(3).tolist(), round(float((ga.ord_atc>.25).mean()),3), round(float((ga.ord_atc>1).mean()),3))
    print("  daily close==last 1m price:",round(float(np.isclose(g.dc,g.lastp,rtol=1e-6).mean()),4))
    x=g.dropna(subset=['d_vwpre']); y=g.dropna(subset=['d_vw5'])
    print("  close vs VWAP(14:15-14:44) bps mean/median/MAE/p90abs: %.1f %.1f %.1f %.1f (n=%d)"%(x.d_vwpre.mean(),x.d_vwpre.median(),x.d_vwpre.abs().mean(),x.d_vwpre.abs().quantile(.9),len(x)))
    print("  close vs VWAP(14:40-14:44) bps mean/median/MAE: %.1f %.1f %.1f (n=%d)"%(y.d_vw5.mean(),y.d_vw5.median(),y.d_vw5.abs().mean(),len(y)))
    # excluding limit closes
    z=x[~(x.cl_ceil|x.cl_floor)]
    print("  excl. limit closes: mean/MAE %.1f %.1f"%(z.d_vwpre.mean(),z.d_vwpre.abs().mean()))
    # limit closes: ATC volume share and ATC bar existence
    for nm in ['cl_ceil','cl_floor']:
        s=ga[ga[nm]]
        print(f"  {nm}: n={int(g[nm].sum())}, with ATC bar {len(s)}, ATC share median {s.atc_share.median() if len(s) else np.nan:.3f}, order/ATC turnover median {s.ord_atc.median() if len(s) else np.nan:.3f}")
# HOSE close-at-limit and open at limit same day
h=r[r.ex=='HOSE']
print("HOSE close ceiling & open ceiling:",np.mean(h.cl_ceil&(h.op/h.pc-1>=h.band-0.0015)),"close floor & high==low:",np.mean(h.cl_floor&(h.hi==h.lo)))
