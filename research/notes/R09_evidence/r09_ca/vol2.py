import pandas as pd, numpy as np
df=pd.read_pickle("daily.pkl"); df=df[(df.volume>0)&(df.d<"2020-12-31")]
for s in ["FPT","HPG","VNM","SSI","MWG","STB","ACB"]:
    v=df[df.symbol==s].volume
    print(s,len(v),"mult of 10:",round((v%10==0).mean(),2),"mult of 100:",round((v%100==0).mean(),2))
