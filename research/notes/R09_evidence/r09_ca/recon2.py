import sys; sys.path.insert(0, r"C:/Users/admin/AppData/Local/Temp/claude/31a536ebb6530439/aaee311c-70ee-465d-80cf-c95d3cf3e118/scratchpad/r09_ca")
import pandas as pd, numpy as np
from recon import load_events, df, sy, tick
def fcurve2(sym, ev, dp=4, start="2020-01-01", exch=None):
    exch=exch or sy.loc[sym,"exchange"]
    g=df[df.symbol==sym].sort_values("d").reset_index(drop=True)
    dates=g.d.values; adj=g.close.values
    f=np.ones(len(g)); fx=1.0; rows=[]
    for ex in sorted([x for x in ev if x>start], reverse=True):
        idx=np.searchsorted(dates, ex)
        if idx==0 or idx>=len(g): continue
        p=idx-1
        # use last traded row before ex (volume>0) as P base? adjusted close of row p is carried forward if no trade
        s,D=ev[ex]["s"],ev[ex]["D"]
        P=(D+(1+s)*adj[p]/fx)*1000
        t=tick(np.array([P]),exch)[0]; Ps=round(P/t)*t
        fac=round(((Ps/1000-D)/(1+s))/(Ps/1000),dp)
        f[:idx]*=fac; fx*=fac
        rows.append((ex,s,D,Ps,fac,round(P-Ps,1)))
    g["f"]=f; g["raw"]=g.close/g.f*1000
    return g,rows
def resid(g,exch):
    out=[]
    for c in ["open","high","low","close"]:
        raw=g[c].values/g.f.values*1000; t=tick(raw,exch)
        out.append(np.abs(raw-np.round(raw/t)*t)/t)
    return np.max(out,axis=0)   # max over OHLC of resid in ticks
if __name__=="__main__":
    sym=sys.argv[1]; ev=load_events(sym); exch=sy.loc[sym,"exchange"]
    g,rows=fcurve2(sym,ev,exch=exch)
    g["res"]=resid(g,exch); tr=g[g.volume>0]
    print(sym,"traded",len(tr),"max-OHLC resid<0.25tick:",(tr.res<0.25).mean().round(4),"<0.5tick:",(tr.res<0.5).mean().round(4))
    print(tr.groupby(tr.d.str[:4]).res.apply(lambda s:(s<0.25).mean()).round(3).to_dict())
    print("raw first close",round(g.raw.iloc[0],0),"adj first",g.close.iloc[0],"f0",round(g.f.iloc[0],5))
