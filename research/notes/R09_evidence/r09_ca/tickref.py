import sys; sys.path.insert(0, r"C:/Users/admin/AppData/Local/Temp/claude/31a536ebb6530439/aaee311c-70ee-465d-80cf-c95d3cf3e118/scratchpad/r09_ca")
import pandas as pd, numpy as np
from recon import load_events, tick
from recon2 import fcurve2
rows=[]; ex_rows=[]
for sym in ["FPT","HPG","VNM"]:
    ev=load_events(sym); g,evrows=fcurve2(sym,ev); t=g[g.volume>0].copy()
    t["raw"]=t.close/t.f*1000; t["adjp"]=t.close*1000
    t["bps_raw"]=tick(t.raw.values,"HOSE")/t.raw*1e4; t["bps_adj"]=tick(t.adjp.values,"HOSE")/t.adjp*1e4
    t["yr"]=t.d.str[:4]; t["sym"]=sym; rows.append(t[["sym","yr","bps_raw","bps_adj"]])
    # ex-date ceiling/floor: vendor unrounded ref vs tick-rounded ref
    for ex,s,D,P,fac,_ in evrows:
        Pk=P; R=(Pk-D*1000)/(1+s); tk=tick(np.array([R]),"HOSE")[0]
        Rr=round(R/tk)*tk
        # ceiling = floor_tick(ref*1.07), floor = ceil_tick(ref*0.93)
        def ceil_(x): t_=tick(np.array([x]),"HOSE")[0]; return np.floor(x*1.07/t_)*t_
        def floor_(x): t_=tick(np.array([x]),"HOSE")[0]; return np.ceil(x*0.93/t_)*t_
        ex_rows.append((sym,ex,round(R,1),Rr,ceil_(R)-ceil_(Rr),floor_(R)-floor_(Rr),tk))
r=pd.concat(rows)
print("tick/price in bps, raw vs adjusted-proxy, by year (median over FPT,HPG,VNM):")
print(r.groupby("yr")[["bps_raw","bps_adj"]].median().round(1).T.to_string())
r["err"]=r.bps_adj/r.bps_raw-1
print("share of traded days where adjusted-proxy half-spread is off by >20%:",round((r.err.abs()>0.2).mean(),3),"; median ratio adj/raw",round((r.bps_adj/r.bps_raw).median(),2),"; by year",r.groupby("yr").err.apply(lambda x:(x.abs()>0.2).mean()).round(2).to_dict())
e=pd.DataFrame(ex_rows,columns=["sym","ex","R_unrounded","R_tickrounded","ceil_diff","floor_diff","tick"])
e["ceil_diff_ticks"]=e.ceil_diff/e.tick; e["floor_diff_ticks"]=e.floor_diff/e.tick
print("ex-dates",len(e),"; ceiling differs by >=1 tick when ref is tick-rounded vs unrounded:",int((e.ceil_diff_ticks.abs()>=1).sum()),"; floor:",int((e.floor_diff_ticks.abs()>=1).sum()),"; max |ref rounding| as % of ref:",round((abs(e.R_unrounded-e.R_tickrounded)/e.R_unrounded*100).max(),3))
