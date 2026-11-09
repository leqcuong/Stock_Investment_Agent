import pandas as pd, numpy as np
df=pd.read_pickle("daily.pkl"); sy=pd.read_pickle("sym.pkl").set_index("symbol")
cal=np.sort(df[df.symbol.isin(["FPT","VNM","HPG"])].d.unique()); ci={d:i for i,d in enumerate(cal)}
df["tv"]=df.close*df.volume
liq=df[df.d>="2025-11-01"].groupby("symbol").tv.median(); L=sorted(liq[liq>=1e7].index)
tr=df[(df.volume>0)&df.symbol.isin(L)]
runs=[]
for s,g in tr.groupby("symbol"):
    ix=np.array([ci[d] for d in g.d]); gap=np.diff(ix)-1
    # leading/trailing
    runs+= [(s,int(x),g.d.values[k],g.close.values[k+1]/g.close.values[k]-1) for k,x in enumerate(gap) if x>0]
r=pd.DataFrame(runs,columns=["s","len","after","ret"])
print("liquid names",len(L),"no-trade runs inside span:",len(r))
print("run-length dist:",r.len.clip(upper=10).value_counts().sort_index().to_dict())
for lo,hi in [(1,1),(2,2),(3,4),(5,9),(10,999)]:
    x=r[(r.len>=lo)&(r.len<=hi)]
    print(f" runs {lo}-{hi}: n={len(x)} median |resume ret|={x.ret.abs().median():.3f} share>7%: {(x.ret.abs()>0.0705).mean():.2f}")
# long runs that are suspensions? list liquid names with run>=5 and dates
print(r[r.len>=5].sort_values("len",ascending=False).head(12).to_string())
# outage detection: per session, share of liquid names with a traded row
cnt=tr.groupby("d").symbol.nunique().reindex(cal).fillna(0)
n_alive=pd.Series({d:0 for d in cal})
print("per-session count of liquid names traded: min",int(cnt.min()),"p1",cnt.quantile(.01),"median",cnt.median(),"; sessions < 90% of median:",int((cnt<0.9*cnt.median()).sum()), "dates:",list(cnt[cnt<0.9*cnt.median()].index[:10]))
# trailing: liquid names last row date
print("liquid names with last traded < 2026-11-05:",int((tr.groupby('symbol').d.max()<'2026-11-05').sum()))
