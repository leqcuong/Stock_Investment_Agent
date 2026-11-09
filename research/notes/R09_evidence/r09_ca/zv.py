import pandas as pd, numpy as np
df=pd.read_pickle("daily.pkl").sort_values(["symbol","d"]).reset_index(drop=True)
df["pc"]=df.groupby("symbol").close.shift(1); df["pv"]=df.groupby("symbol").volume.shift(1)
z=df[(df.volume==0)&df.pc.notna()]
d=z[z.close!=z.pc]
print("zero-vol rows with prev",len(z),"close!=prev",len(d),"share",round(len(d)/len(z),4))
rel=(d.close/d.pc-1)
print("rel diff quantiles",rel.quantile([.01,.1,.5,.9,.99]).round(4).to_dict(),"share |rel|<0.2%:",round((rel.abs()<0.002).mean(),3))
print("prev row was traded:",round((d.pv>0).mean(),3))
# zero-vol close == prev close but prev traded close? and 'open' on zero rows equals close?
print("zero-vol rows where open==close:",round(((df.volume==0)&(df.open==df.close)).sum()/(df.volume==0).sum(),4))
# traded rows with flat bar (O=H=L=C) share, liquid names
tr=df[df.volume>0]; print("traded flat bars",round(((tr.open==tr.high)&(tr.high==tr.low)&(tr.low==tr.close)).mean(),4))
