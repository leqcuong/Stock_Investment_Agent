import pandas as pd, numpy as np
df=pd.read_pickle("daily.pkl"); sy=pd.read_pickle("sym.pkl").set_index("symbol")
df["tv"]=df.close*df.volume*1000   # VND
dates=["2020-12-30","2021-12-30","2022-12-30","2023-12-29","2024-12-31","2025-12-31"]
res={}
for dt in dates:
    w=df[(df.d<=dt)].sort_values("d").groupby("symbol").tail(20)
    m=w.groupby("symbol").tv.median(); n=w.groupby("symbol").size()
    m=m[n>=15]
    res[dt]=m
    print(dt,"adj gate pass",(m>=1e10).sum(),"adj TV in [2,10)bn",((m>=2e9)&(m<1e10)).sum())
S=set()
for dt in dates[:5]:
    m=res[dt]; S|=set(m[m>=2e9].index)
print("union symbols",len(S))
pd.Series(sorted(S)).to_csv("gateset.csv",index=False,header=False)
