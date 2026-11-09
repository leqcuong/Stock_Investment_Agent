import sys; sys.path.insert(0, r"C:/Users/admin/AppData/Local/Temp/claude/31a536ebb6530439/aaee311c-70ee-465d-80cf-c95d3cf3e118/scratchpad/r09_ca")
import pandas as pd, numpy as np
from recon import load_events
from recon2 import fcurve2
for sym in ["FPT","HPG","VNM"]:
    ev=load_events(sym); g,rows=fcurve2(sym,ev)
    cash=np.prod([1-(r[2]*1000)/r[3] for r in rows if r[2]>0]); stock=np.prod([1/(1+r[1]) for r in rows])
    n=len(g); exidx=[np.searchsorted(g.d.values,r[0]) for r in rows]
    exs=set(exidx); exs_stock=set(np.searchsorted(g.d.values,r[0]) for r in rows if r[1]>0); exs_cash=set(np.searchsorted(g.d.values,r[0]) for r in rows if r[2]>0)
    def share(S): # windows: entry at open of day e (signal prior), exit open of e+10; ex-date in (e, e+10] i.e. returns spanning
        w=[any(e<k<=e+10 for k in S) for e in range(0,n-11)]; return np.mean(w)
    print(sym,"events",len(rows),"cumulative cash-only factor",round(cash,4),"=> cash dividends embedded in adj history: +%.1f%% of 2020-start price"%((1/cash-1)*100),"stock-only factor",round(stock,4),
          "| share of 10-session windows spanning any ex-date: %.1f%%, stock/bonus: %.1f%%, cash: %.1f%%"%(100*share(exs),100*share(exs_stock),100*share(exs_cash)))
