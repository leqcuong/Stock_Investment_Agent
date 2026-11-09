import json, glob, pandas as pd, numpy as np
df=pd.read_pickle("daily.pkl"); sy=pd.read_pickle("sym.pkl").set_index("symbol")
df["tv"]=df.close*df.volume*1000
F={}
for f in glob.glob("gate_*.json"):
    for s,v in json.load(open(f)).items():
        if isinstance(v,list): F[s]=[(x["d0"],x["f"]) for x in v if x["f"]]
dates=["2020-12-30","2021-12-30","2022-12-30","2023-12-29","2024-12-31","2025-12-31"]
print("symbols with f resolved:",len(F))
sub=df[df.symbol.isin(F)]
out=[]
for dt in dates:
    w=sub[sub.d<=dt].sort_values("d").groupby("symbol").tail(20)
    n=w.groupby("symbol").size(); m=w.groupby("symbol").tv.median(); m=m[n>=15]
    rows=[]
    for s,tva in m.items():
        fl=[f for d0,f in F[s] if d0>=dt]
        f=fl[0] if fl else 1.0
        rows.append((s,tva,f,tva/f))
    r=pd.DataFrame(rows,columns=["s","adj","f","raw"])
    pa=(r.adj>=1e10); pr=(r.raw>=1e10)
    out.append((dt,len(r),int(pa.sum()),int(pr.sum()),int((pr&~pa).sum()),round(r.f[pa].median(),3) if pa.any() else None, round((r.raw[pa]/r.adj[pa]).median(),2) if pa.any() else None))
print("date, sampled n, adj-gate pass, raw-gate pass, raw-pass-but-adj-fail, median f of adj passers, median raw/adj TV of adj-passers")
for o in out: print(o)
