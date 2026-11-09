import sys; sys.path.insert(0, r"C:/Users/admin/AppData/Local/Temp/claude/31a536ebb6530439/aaee311c-70ee-465d-80cf-c95d3cf3e118/scratchpad/r09_ca")
import numpy as np, pandas as pd
from fest2 import est
from recon import load_events, df, sy
sym=sys.argv[1]; ev=load_events(sym); ex_=sy.loc[sym,"exchange"]
g=df[(df.symbol==sym)].sort_values("d").reset_index(drop=True)
gt=g[g.volume>0].reset_index(drop=True)
def fwin(rows, hi):
    m,fs,_=est(rows[["open","high","low","close"]].values.ravel(),ex_,hi=hi)
    return (m, fs[-1]) if m>=0.999 else (m,np.nan)
exs=sorted([x for x in ev if x>"2020-01-10"], reverse=True)
fprev=1.0001
out=[]
for x in exs:
    i=np.searchsorted(gt.d.values,x)
    if i>=len(gt)-1 or i<6: continue
    # after window: i..i+4, before window: i-5..i-1
    mA,fA=fwin(gt.iloc[i:i+5],fprev+1e-5)
    mB,fB=fwin(gt.iloc[i-5:i],(fA if not np.isnan(fA) else fprev)+1e-5)
    s,D=ev[x]["s"],ev[x]["D"]
    if np.isnan(fA) or np.isnan(fB): out.append((x,"unres",mA,mB)); continue
    P=gt.close[i-1]/fB; Rv=gt.close[i-1]/fB*fB/fA*0  # placeholder
    step=fB/fA; Pex=P*step
    out.append((x,s,D,round(step,6),round(P*1000,1),round(Pex*1000,1),round((P-D)/(1+s)*1000,1),round(gt.close[i]/fA*1000,1)))
    fprev=fB
print("ex, s, D, vendor_step, rawPrevClose, vendorRefAdj, formulaRef, rawExClose")
for o in out[::-1]: print(o)
