import sys; sys.path.insert(0, r"C:/Users/admin/AppData/Local/Temp/claude/31a536ebb6530439/aaee311c-70ee-465d-80cf-c95d3cf3e118/scratchpad/r09_ca")
import pandas as pd, numpy as np
from recon import load_events, sy
from recon2 import fcurve2
tot=0;rawbreach=0;adjbreach=0;rows=[]
for sym in ["FPT","HPG","VNM"]:
    ev=load_events(sym); g,_=fcurve2(sym,ev)
    for ex in sorted(x for x in ev if x>"2020-01-10"):
        i=np.searchsorted(g.d.values,ex)
        if i<1 or i>=len(g) or g.d.values[i]!=ex or g.volume.iloc[i]==0: continue
        s,D=ev[ex]["s"],ev[ex]["D"]
        rr=g.raw.iloc[i]/g.raw.iloc[i-1]-1; ar=g.close.iloc[i]/g.close.iloc[i-1]-1
        rows.append((sym,ex,s,D*1000,round(rr*100,2),round(ar*100,2)))
r=pd.DataFrame(rows,columns=["sym","ex","s","D","raw_ret%","adj_ret%"])
r["raw_breach"]=r["raw_ret%"]<-7.05; r["adj_breach"]=r["adj_ret%"].abs()>7.05
r["type"]=np.where(r.s>0,"stock/bonus","cash-only")
print(r.groupby("type").agg(n=("sym","count"),raw_breach=("raw_breach","sum"),adj_breach=("adj_breach","sum"),min_raw=("raw_ret%","min"),max_adj_abs=("adj_ret%",lambda x:x.abs().max())))
print(r[r.raw_breach|r.adj_breach].to_string())
