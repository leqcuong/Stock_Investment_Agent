import pandas as pd, numpy as np
df=pd.read_pickle("daily.pkl"); sy=pd.read_pickle("sym.pkl").set_index("symbol")
df=df.sort_values(["symbol","d"]).reset_index(drop=True)
df=df.merge(sy[["exchange"]],left_on="symbol",right_index=True,how="left")
print("rows",len(df),"symbols",df.symbol.nunique())
z=df.volume==0
flat=(df.open==df.high)&(df.high==df.low)&(df.low==df.close)
print("zero-vol",z.sum(),round(z.mean(),4),"; zero-vol & flat",(z&flat).sum(),"; zero-vol not flat",(z&~flat).sum(),"; traded & flat",((~z)&flat).sum())
df["prevclose"]=df.groupby("symbol").close.shift(1)
zz=df[z]
print("zero-vol rows with close==prev row close:",round((zz.close==zz.prevclose).mean(),4),"; first-row (no prev) count",zz.prevclose.isna().sum())
print("zero-vol flat rows with close==prevclose:",round((zz[flat[z]].close==zz[flat[z]].prevclose).mean(),4))
nz=zz[~flat[z]]
print("non-flat zero-vol sample:\n",nz.head(8)[["symbol","d","open","high","low","close","volume","prevclose"]].to_string())
print("non-flat zero-vol: share with all O,H,L==prevclose or close==prev:", round((nz.close==nz.prevclose).mean(),3))
print("by exchange zero-vol share:",(z.groupby(df.exchange).mean()).round(3).to_dict())
# sessions calendar
cal=np.sort(df[df.symbol.isin(["FPT","VNM","HPG"])].d.unique()); print("calendar sessions (FPT/VNM/HPG union)",len(cal),cal[0],cal[-1])
# liquid names zero-vol share
df["tv"]=df.close*df.volume
liq=df[df.d>="2025-11-01"].groupby("symbol").tv.median(); liqs=set(liq[liq>=1e7].index)
dl=df[df.symbol.isin(liqs)]
print("liquid names",len(liqs),"zero-vol share among them",round((dl.volume==0).mean(),4))
# missing bars: rows vs sessions in span
span=df.groupby("symbol").agg(first=("d","min"),last=("d","max"),n=("d","size"))
span["sess"]=span.apply(lambda r:((cal>=r["first"])&(cal<=r["last"])).sum(),axis=1)
span["miss"]=span.sess-span.n
print("symbols with missing sessions inside span:",(span.miss>0).sum(),"of",len(span),"; total missing bars",span.miss.sum())
span["traded"]=df[df.volume>0].groupby("symbol").size()
span["traded"]=span.traded.fillna(0)
span["nobar_or_zero"]=span.sess-span.traded
print("share of (symbol,session) in-span with a real trade:",round(span.traded.sum()/span.sess.sum(),4),"; no row at all:",round(span.miss.sum()/span.sess.sum(),4),"; zero-vol row:",round(z.sum()/span.sess.sum(),4))
span["tradedfrac"]=span.traded/span.sess
print("symbols traded on <50% of in-span sessions:",(span.tradedfrac<0.5).sum(),"; <90%:",(span.tradedfrac<0.9).sum(),"; liquid names min tradedfrac:",round(span.loc[list(liqs),"tradedfrac"].min(),3),"median",round(span.loc[list(liqs),"tradedfrac"].median(),3))
# rows outside calendar?
print("rows on dates outside calendar:",(~df.d.isin(cal)).sum())
# starts after 2020-01-02 -> listings; ends before 2026-11-05 -> delist/stop
print("symbols with last date < 2026-11-05:",(span["last"]<"2026-11-05").sum(),"; first date > 2020-01-02:",(span["first"]>"2020-01-02").sum())
span.to_pickle("span.pkl")
# inconsistent
tr=df[df.volume>0]
bad_hl=tr.high<tr.low; c_out=(tr.close>tr.high+1e-9)|(tr.close<tr.low-1e-9); o_out=(tr.open>tr.high+1e-9)|(tr.open<tr.low-1e-9); nonpos=(tr[["open","high","low","close"]]<=0).any(axis=1)
anybad=bad_hl|c_out|o_out|nonpos
print("traded rows",len(tr),"inconsistent",anybad.sum(),round(anybad.mean()*100,3),"%: high<low",bad_hl.sum(),"close outside",c_out.sum(),"open outside",o_out.sum(),"nonpos",nonpos.sum())
b=tr[anybad]
print("bad rows by exchange:",b.exchange.value_counts().to_dict(),"; by year:",b.d.str[:4].value_counts().sort_index().to_dict())
print("bad rows among liquid names:",b.symbol.isin(liqs).sum())
print(b.head(8)[["symbol","d","open","high","low","close","volume"]].to_string())
# zero-volume non-flat also inconsistent?
# daily return outliers at traded days
