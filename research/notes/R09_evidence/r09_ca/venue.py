import pandas as pd, numpy as np
df=pd.read_pickle("daily.pkl").sort_values(["symbol","d"]); sy=pd.read_pickle("sym.pkl").set_index("symbol")
g=df[(df.symbol=="VND")&(df.volume>0)].copy(); g["ret"]=g.close.pct_change()
w=g[(g.d>="2021-03-01")&(g.d<="2021-10-15")]
big=w[w.ret.abs()>0.0705]
print("VND days in 2021-03..10 with |ret|>7.05%:",big[["d","ret"]].round(4).values.tolist())
print("VND all-time days |ret|>7.05% outside 2021-04-05..2021-09-03:",int(((g.ret.abs()>0.0705)&~g.d.between("2021-04-05","2021-09-03")).sum()),"inside:",int(((g.ret.abs()>0.0705)&g.d.between("2021-04-05","2021-09-03")).sum()),"; inside-window traded days",int(g.d.between("2021-04-05","2021-09-03").sum()))
# systemwide: for current-HOSE symbols, 'quarter' windows with |ret| in (7.05,10.05] and none >10.05, >=2 days
df["ret"]=df.groupby("symbol").close.pct_change()
t=df[df.volume>0].copy(); t["prevtraded"]=t.groupby("symbol").d.shift(1)
t["q"]=t.d.str[:4]+"Q"+((t.d.str[5:7].astype(int)-1)//3+1).astype(str)
t["ex"]=t.symbol.map(sy.exchange)
h=t[t.ex=="HOSE"]
a=h.groupby(["symbol","q"]).agg(nbig=("ret",lambda r:((r.abs()>0.0705)&(r.abs()<=0.1005)).sum()),nover=("ret",lambda r:(r.abs()>0.1005).sum()),n=("ret","size"))
c=a[(a.nbig>=2)&(a.nover==0)&(a.n>=40)]
print("current-HOSE symbol-quarters:",len(a),"; with >=2 days in (7%,10%] and none >10% (NOT_HOSE-by-band evidence):",len(c),"symbols:",c.index.get_level_values(0).nunique())
print(c.reset_index().groupby("symbol").q.agg(["min","max","count"]).sort_values("count",ascending=False).head(15).to_string())
