import sys; sys.path.insert(0, r"C:/Users/admin/AppData/Local/Temp/claude/31a536ebb6530439/aaee311c-70ee-465d-80cf-c95d3cf3e118/scratchpad/r09_ca")
import pandas as pd, numpy as np
df=pd.read_pickle("daily.pkl"); sy=pd.read_pickle("sym.pkl").set_index("symbol")
def load_events(sym):
    e=pd.read_csv(f"probe/events_{sym}.csv")
    e=e[e.exright_date.notna()].copy(); e["ex"]=e.exright_date.str[:10]
    ev={}
    for _,r in e.iterrows():
        if r.event_code=="DIV" and r.value_per_share>0:
            ev.setdefault(r.ex,{"s":0.0,"D":0.0})["D"]+=r.value_per_share/1000.0
        elif r.event_code=="ISS" and r.issue_type in("stock_dividend","bonus_share") and r.exercise_ratio>0 or (r.event_code=="ISS" and r.issue_type in("stock_dividend","bonus_share") and r.get("exercise_ratio",0)>0):
            ev.setdefault(r.ex,{"s":0.0,"D":0.0})["s"]+=r.exercise_ratio
    return ev
def fcurve(sym, ev, start="2020-01-01"):
    g=df[df.symbol==sym].sort_values("d").reset_index(drop=True)
    dates=g.d.values; adj=g.close.values
    f=np.ones(len(g)); fx=1.0
    # process events in descending ex date
    rows=[]
    for ex in sorted([x for x in ev if x>start], reverse=True):
        idx=np.searchsorted(dates, ex)   # first row with d>=ex
        if idx==0 or idx>=len(g) and False: continue
        p=idx-1
        s,D=ev[ex]["s"],ev[ex]["D"]
        # reconstruct raw prev close
        P=D+(1+s)*adj[p]/fx
        fac=(P-D)/(P*(1+s))
        # rows with index <= p get f *= fac
        f[:idx]*=fac; fx*=fac
        rows.append((ex,s,D,round(P,3),round(fac,5), "gap_ex_missing" if (idx<len(g) and dates[idx]!=ex) else ""))
    g["f"]=f; g["raw"]=g.close/g.f
    return g, rows
def tick(raw_vnd, ex):
    return np.where(raw_vnd<10000,10,np.where(raw_vnd<50000,50,100)) if ex=="HOSE" else np.full_like(raw_vnd,100.0)
def gridfrac(g, ex, tol=0.5):
    cols=["open","high","low","close"]; ok=np.ones(len(g),bool)
    for c in cols:
        raw=g[c].values/g.f.values*1000
        t=tick(raw,ex)
        ok&=np.abs(raw-np.round(raw/t)*t)<=tol
    return ok
if __name__=="__main__":
    sym=sys.argv[1]; ev=load_events(sym); g,rows=fcurve(sym,ev)
    for r in rows[::-1]: print(r)
    ex=sy.loc[sym,"exchange"]; ok=gridfrac(g,ex); g["ok"]=ok
    tr=g[g.volume>0]
    print("traded rows",len(tr),"on-grid frac",tr.ok.mean().round(4), "by year:", tr.groupby(tr.d.str[:4]).ok.mean().round(3).to_dict())
    print("first raw close", g.raw.iloc[0], "f0", g.f.iloc[0])
