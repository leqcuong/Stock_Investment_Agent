import pandas as pd, numpy as np, sys
df=pd.read_pickle("daily.pkl"); sy=pd.read_pickle("sym.pkl").set_index("symbol")
def tick_of(raw_vnd, ex):
    if ex=="HOSE":
        return np.where(raw_vnd<10000,10,np.where(raw_vnd<50000,50,100))
    return np.full_like(raw_vnd,100.0)
def est(prices, ex, lo=0.1, hi=1.0001, step=1.5e-6, tol=0.35):
    p=np.asarray(prices)*1000.0
    cands=np.arange(lo,hi,step); sc=np.zeros(len(cands))
    for i in range(0,len(cands),60000):
        c=cands[i:i+60000][:,None]
        raw=p[None,:]/c
        t=tick_of(raw,ex)
        resid=np.abs(raw-np.round(raw/t)*t)
        sc[i:i+60000]=(resid<=tol).mean(axis=1)
    m=sc.max(); idx=np.where(sc>=m-1e-9)[0]
    return m,cands[idx],cands
def run(sym, every=15, W=3, ex=None):
    ex=ex or sy.loc[sym,"exchange"]
    g=df[(df.symbol==sym)&(df.volume>0)].sort_values("d").reset_index(drop=True)
    rows=[]
    for s in list(range(0,len(g)-W,every))+[len(g)-W]:
        w=g.iloc[s:s+W]
        m,fs,_=est(w[["open","high","low","close"]].values.ravel(),ex)
        rows.append((w.d.iloc[0],round(m,2),len(fs),round(fs[0],5),round(fs[-1],5),round(w.close.iloc[-1],3)))
    return rows
if __name__=="__main__":
    for r in run(sys.argv[1],every=int(sys.argv[2]) if len(sys.argv)>2 else 60): print(r)
