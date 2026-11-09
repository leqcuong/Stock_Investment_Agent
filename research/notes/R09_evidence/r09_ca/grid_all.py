import pandas as pd, numpy as np
df=pd.read_pickle("daily.pkl"); sy=pd.read_pickle("sym.pkl").set_index("symbol")
df=df[df.volume>0].merge(sy[["exchange"]],left_on="symbol",right_index=True)
ok=np.ones(len(df),bool)
for c in ["open","high","low","close"]:
    v=df[c].values*1000
    t=np.where(df.exchange.values=="HOSE", np.where(v<10000,10,np.where(v<50000,50,100)), 100.0)
    ok&=np.abs(v-np.round(v/t)*t)<=0.05
df["ok"]=ok; df["yr"]=df.d.str[:4]
print("traded rows",len(df),"on-grid share",ok.mean().round(4))
print(df.groupby("yr").ok.mean().round(3).to_dict())
g=df.groupby("symbol")
s=pd.DataFrame({"n":g.size(),"allok":g.ok.all(),"anyok":g.ok.any()})
last=df.sort_values("d").groupby("symbol").tail(10).groupby("symbol").ok.all()
s["last10ok"]=last
lastoff=df[~df.ok].groupby("symbol").d.max()
s["lastoff"]=lastoff
print("symbols",len(s),"never off-grid(f=1 throughout)",s.allok.sum(),"last10 on-grid",s.last10ok.sum())
print("symbols with off-grid rows",(~s.allok).sum())
sx=s[~s.allok & (s.n>=100)]
print("of those n>=100:",len(sx),"last10 on-grid:",sx.last10ok.sum())
print("last off-grid date by year (symbols):",sx.lastoff.str[:4].value_counts().sort_index().to_dict())
# liquid proxy: median adj turnover last year
df["tv"]=df.close*df.volume
liq=df[df.d>="2025-11-01"].groupby("symbol").tv.median()
liqs=liq[liq>=10e6].index   # thousand VND * shares => 10bn VND = 1e7 (thousand VND)
sl=s.loc[s.index.intersection(liqs)]
print("liquid (adj median TV>=10bn last yr):",len(sl),"never adjusted:",sl.allok.sum(), "off-grid rows share by year among liquid:")
dl=df[df.symbol.isin(liqs)]
print(dl.groupby("yr").ok.mean().round(3).to_dict())
s.to_pickle("gridsym.pkl")
