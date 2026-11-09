import sys; sys.path.insert(0, r"C:/Users/admin/AppData/Local/Temp/claude/31a536ebb6530439/aaee311c-70ee-465d-80cf-c95d3cf3e118/scratchpad/r09_ca")
import pandas as pd, numpy as np, sys, json
from fest2 import est, df, sy
def chain(sym, every=10, W=5, ex=None):
    ex=ex or sy.loc[sym,"exchange"]
    g=df[(df.symbol==sym)&(df.volume>0)].sort_values("d").reset_index(drop=True)
    starts=list(range(len(g)-W,-1,-every))
    fprev=1.0001; out=[]
    for s in starts:
        w=g.iloc[s:s+W]
        m,fs,_=est(w[["open","high","low","close"]].values.ravel(),ex,hi=fprev+1e-5)
        ok=m>=0.999
        f=fs[-1] if ok else np.nan
        out.append(dict(i0=s,d0=w.d.iloc[0],d1=w.d.iloc[-1],score=round(m,3),f=f,close=w.close.iloc[-1]))
        if ok: fprev=f
    return g,out
if __name__=="__main__":
    sym=sys.argv[1]
    g,out=chain(sym)
    prev=None
    for o in reversed(out):
        print(o["d0"],o["score"],None if np.isnan(o["f"]) else round(o["f"],5), round(o["close"]/o["f"],2) if not np.isnan(o["f"]) else "")
