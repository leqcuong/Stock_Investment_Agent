import sys; sys.path.insert(0, r"C:/Users/admin/AppData/Local/Temp/claude/31a536ebb6530439/aaee311c-70ee-465d-80cf-c95d3cf3e118/scratchpad/r09_ca")
import pandas as pd, numpy as np
from recon import load_events, sy
from recon2 import fcurve2
for sym in ["FPT","HPG","VNM","STB"]:
    g,rows=fcurve2(sym,load_events(sym))
    g=g[g.volume>0].copy()
    g["yr"]=g.d.str[:4]
    g["m100"]=(g.volume%100==0); g["m10"]=(g.volume%10==0)
    g["rawvol"]=g.volume*g.f
    g["r100"]=np.abs(g.rawvol-np.round(g.rawvol/100)*100)<=np.maximum(1.5,g.volume*g.f*2e-4)
    print(sym,"vol multiple of 100 share by year:",g.groupby("yr").m100.mean().round(2).to_dict())
    print("   implied raw vol 2020-01-02..:",g.iloc[:3][["d","volume"]].assign(raw=g.rawvol.iloc[:3].round(0),f=g.f.iloc[:3].round(4)).values.tolist())
    # turnover invariance
    g["tv_adj"]=g.close*g.volume; g["tv_raw"]=(g.close/g.f)*(g.volume*g.f)
    print("   tv adj vs 'raw p x raw v' equal:",np.allclose(g.tv_adj,g.tv_raw))
