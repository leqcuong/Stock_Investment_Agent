import sys; sys.path.insert(0, r"C:/Users/admin/AppData/Local/Temp/claude/31a536ebb6530439/aaee311c-70ee-465d-80cf-c95d3cf3e118/scratchpad/r09_ca")
import json, pandas as pd, numpy as np
from recon import load_events, sy, df, tick
from recon2 import fcurve2
print("== exact reconstructions (FPT,HPG,VNM)")
for sym in ["FPT","HPG","VNM"]:
    g,_=fcurve2(sym,load_events(sym)); g=g[g.volume>0].copy()
    g["raw"]=g.close/g.f*1000; g["adjv"]=g.close*1000
    ta=tick(g.adjv.values,"HOSE"); tr=tick(g.raw.values,"HOSE")
    g["tier_wrong"]=ta!=tr
    g["lot_val_adj"]=100*g.adjv; g["lot_val_raw"]=100*g.raw
    g["tv_adj"]=g.close*1000*g.volume; g["tv_raw"]=g.raw*g.volume
    g["yr"]=g.d.str[:4]
    print(sym,"tick tier wrong share (all days):",round(g.tier_wrong.mean(),3),"; by year",g.groupby("yr").tier_wrong.mean().round(2).to_dict())
    print("   median f by year",g.groupby("yr").f.median().round(3).to_dict())
    # gate on 2020-12-30: median 20-session TV
    w=g[g.d<="2020-12-30"].tail(20)
    print("   2020-12-30 20-session median turnover: adj %.1f bn vs raw %.1f bn VND (gate 10bn)"%(w.tv_adj.median()/1e9,w.tv_raw.median()/1e9))
    # 10 bn gate flips: count of days where adj TV20<10bn<=raw TV20
    g["tv20a"]=g.tv_adj.rolling(20).median(); g["tv20r"]=g.tv_raw.rolling(20).median()
    flip=((g.tv20a<1e10)&(g.tv20r>=1e10))
    print("   days where adjusted-gate fails but raw-gate passes:",int(flip.sum()),"of",int(g.tv20a.notna().sum()))
    # worst example
    i=g.f.idxmin(); print("   example:",g.d[i],"adj price %.0f VND vs raw %.0f VND (f=%.3f); tick adj %d vs raw %d; 100-share lot %.0f vs %.0f VND"%(g.adjv[i],g.raw[i],g.f[i],tick(np.array([g.adjv[i]]),'HOSE')[0],tick(np.array([g.raw[i]]),'HOSE')[0],g.lot_val_adj[i],g.lot_val_raw[i]))
print("== chain-estimated symbols (grid fit, every 12 sessions, W=5)")
import glob
for fn in sorted(glob.glob("chain_*.json")):
    r=json.load(open(fn))
    for s,v in r.items():
        if isinstance(v,str): continue
        w=[x for x in v if x["f"]]
        if not w: continue
        f0=w[0]["f"]; ex=sy.loc[s,"exchange"]
        # forward fill windows
        d=pd.DataFrame(w); 
        g=df[(df.symbol==s)&(df.volume>0)].sort_values("d")
        fs=pd.Series(d.f.values,index=d.d0.values).reindex(g.d.values,method="nearest") if False else None
        fa=np.interp(np.arange(len(g)), np.searchsorted(g.d.values,d.d0.values), d.f.values)
        raw=g.close.values*1000/fa; ta=tick(g.close.values*1000,ex); tr=tick(raw,ex)
        print(s,ex,"f_2020=%.3f"%f0,"unresolved windows",len(v)-len(w),"tick-tier wrong share %.2f"%(ta!=tr).mean() if ex=="HOSE" else "")
