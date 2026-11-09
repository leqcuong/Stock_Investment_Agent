import pandas as pd, numpy as np, sys
df=pd.read_pickle("daily.pkl")
def est_f(prices, lo=0.05, hi=1.0, step=1e-6, tol=0.6):
    # prices in thousand VND; find f s.t. prices/f*1000 near multiple of 10 VND
    p=np.asarray(prices)*1000.0
    best=(0,None)
    cands=np.arange(lo,hi+step,step)
    scores=np.zeros(len(cands))
    for i in range(0,len(cands),100000):
        c=cands[i:i+100000][:,None]
        raw=p[None,:]/c
        resid=np.abs(raw-np.round(raw/10)*10)
        scores[i:i+100000]=(resid<=tol).mean(axis=1)
    return cands, scores
def best_f(prices, **kw):
    c,s=est_f(prices, **kw)
    m=s.max()
    idx=np.where(s>=m-1e-9)[0]
    return m, c[idx][-1], len(idx)   # largest f among ties (c ascending => [-1])
if __name__=="__main__":
    sym=sys.argv[1]
    g=df[(df.symbol==sym)&(df.volume>0)].sort_values("d").reset_index(drop=True)
    W=10
    out=[]
    for s in range(0,len(g)-W+1,W):
        w=g.iloc[s:s+W]
        pr=w[["open","high","low","close"]].values.ravel()
        m,f,n=best_f(pr)
        out.append((w.d.iloc[0],w.d.iloc[-1],round(m,3),round(f,6),n, round(w.close.iloc[-1]/f,3) if f else None))
    for o in out[:3]+out[-3:]: print(o)
