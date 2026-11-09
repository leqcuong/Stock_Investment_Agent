import sys; sys.path.insert(0, r"C:/Users/admin/AppData/Local/Temp/claude/31a536ebb6530439/aaee311c-70ee-465d-80cf-c95d3cf3e118/scratchpad/r09_ca")
sys.stdout.reconfigure(encoding="utf-8")
import numpy as np, pandas as pd
from fest2 import est
from recon import df, sy
sym=sys.argv[1]; ex_=sy.loc[sym,"exchange"]
e=pd.read_csv(f"probe/events_{sym}.csv"); e=e[e.exright_date.notna()&(e.exright_date>="2020-01-10")].copy(); e["ex"]=e.exright_date.str[:10]
ev={}
for _,r in e.iterrows():
    d=ev.setdefault(r.ex,{"s":0.0,"D":0.0,"r":0.0,"types":[]})
    if r.event_code=="DIV" and r.value_per_share>0: d["D"]+=r.value_per_share/1000
    elif r.event_code=="ISS" and r.issue_type in("stock_dividend","bonus_share"): d["s"]+=r.exercise_ratio; d["types"].append(r.issue_type)
    elif r.event_code=="ISS" and r.issue_type=="rights_issue": d["r"]+=r.exercise_ratio; d["types"].append("rights")
ev={k:v for k,v in ev.items() if v["s"] or v["D"] or v["r"]}
gt=df[(df.symbol==sym)&(df.volume>0)].sort_values("d").reset_index(drop=True)
def fwin(rows,hi):
    m,fs,_=est(rows[["open","high","low","close"]].values.ravel(),ex_,hi=hi); return (m,fs[-1]) if m>=0.999 else (m,np.nan)
fprev=1.0001; out=[]
for x in sorted(ev,reverse=True):
    i=np.searchsorted(gt.d.values,x)
    if i>=len(gt)-1 or i<6: print(x,"edge"); continue
    mA,fA=fwin(gt.iloc[i:i+5],fprev+1e-5)
    mB,fB=fwin(gt.iloc[i-5:i],(fA if not np.isnan(fA) else fprev)+1e-5)
    v=ev[x]
    if np.isnan(fA) or np.isnan(fB): out.append((x,v,"UNRESOLVED",round(mA,2),round(mB,2))); continue
    step=fB/fA; P=gt.close[i-1]/fB*1000
    # (P - D + r K)/(1+s+r)/P = step  => K
    K=None
    if v["r"]>0:
        K=((step*P*(1+v["s"]+v["r"]))-(P-v["D"]*1000))/v["r"]
    out.append((x,v["types"],f"s={v['s']:.3f} D={v['D']*1000:.0f} r={v['r']:.3f}",round(step,5),round(P,0),None if K is None else round(K,0)))
    fprev=fB
for o in out[::-1]: print(o)
