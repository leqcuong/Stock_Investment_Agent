import pandas as pd, numpy as np
df=pd.read_pickle("daily.pkl").sort_values(["symbol","d"]); sy=pd.read_pickle("sym.pkl").set_index("symbol"); span=pd.read_pickle("span.pkl")
cal=np.sort(df[df.symbol.isin(["FPT","VNM","HPG"])].d.unique()); cidx={d:i for i,d in enumerate(cal)}
dl=sy[sy.exchange=="DELISTED"].index
nopr=[s for s in dl if s not in span.index]
print("delisted in universe",len(dl),"with prices",len(dl)-len(nopr),"without",len(nopr), nopr[:25])
# trailing zero-vol rows & last traded
tr=df[df.volume>0].groupby("symbol").d.max(); last=df.groupby("symbol").d.max()
d=pd.DataFrame({"last_row":last,"last_trade":tr}).loc[[s for s in dl if s in span.index]]
d["gap_sessions"]=[cidx[a]-cidx[b] if isinstance(b,str) else np.nan for a,b in zip(d.last_row,d.last_trade)]
print("delisted w/ prices:",len(d),"last row is zero-vol (stale tail):",(d.gap_sessions>0).sum(),"median stale-tail sessions among those",d.gap_sessions[d.gap_sessions>0].median(),"max",d.gap_sessions.max())
print("delisted last-row year:",d.last_row.str[:4].value_counts().sort_index().to_dict())
# terminal drawdown: last traded close vs max close over prior 250 sessions
res=[]
for s in d.index:
    g=df[(df.symbol==s)&(df.volume>0)]
    if len(g)<30: continue
    lastc=g.close.iloc[-1]; mx=g.close.iloc[-250:].max()
    res.append(lastc/mx)
res=np.array(res); print("delisted terminal adj close / trailing-250-trade high: median %.2f, p25 %.2f, share<0.5: %.2f (n=%d)"%(np.median(res),np.quantile(res,.25),(res<0.5).mean(),len(res)))
# non-delisted symbols whose data end early
live=span[~span.index.isin(dl)&(span.index.isin(sy[sy.exchange.isin(["HOSE","HNX","UPCOM"])].index))]
early=live[live["last"]<"2026-11-05"]
print("live-listed symbols (current snapshot):",len(live),"whose last row < 2026-11-05:",len(early), "by exch:",sy.loc[early.index,"exchange"].value_counts().to_dict())
print("   of those, last row older than 2026-06-30:",(early["last"]<"2026-06-30").sum())
# missing trailing: thin stock no bar for >=25 sessions
# long gaps between traded days (suspension/thin proxy) and resume return
rows=[]
for s,g in df[df.volume>0].groupby("symbol"):
    ix=np.array([cidx[x] for x in g.d]); gap=np.diff(ix); c=g.close.values
    for k in np.where(gap>=26)[0]:
        rows.append((s,g.d.values[k],g.d.values[k+1],gap[k]-1,c[k+1]/c[k]-1))
r=pd.DataFrame(rows,columns=["sym","last_before","resume","gap","ret"]); r["ex"]=r.sym.map(sy.exchange)
print("gaps >=25 sessions between traded days:",len(r),"in",r.sym.nunique(),"symbols; by exchange",r.ex.value_counts().to_dict())
band={"HOSE":.07,"HNX":.10,"UPCOM":.15}; r["band"]=r.ex.map(band)
r["beyond_normal_band"]=r.ret.abs()>r.band+0.0005
print("resume-day |ret| > normal band:",r.beyond_normal_band.mean().round(3),"; > 20/30/40% first-day band:",(r.ret.abs()>r.ex.map({"HOSE":.2,"HNX":.3,"UPCOM":.4})+0.0005).mean().round(3))
print(r.groupby("ex").ret.apply(lambda x:x.abs().median()).round(3).to_dict())
# gaps between 3 and 25 sessions for liquid? count liquid names with any gap >=5
df["tv"]=df.close*df.volume
liq=df[df.d>="2025-11-01"].groupby("symbol").tv.median(); liqs=set(liq[liq>=1e7].index)
rl=r[r.sym.isin(liqs)]
print("liquid names w/ >=25-session no-trade gap:",rl.sym.nunique(),rl.head(10).to_string())
