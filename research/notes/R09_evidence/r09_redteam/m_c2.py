import numpy as np, pandas as pd
cal,syms,P=pd.read_pickle('../r09_exec/panel.pkl')
sy=pd.read_pickle('../r09_exec/sy.pkl').set_index('symbol'); ex=sy.exchange.reindex(syms).values
O,H,L,C,V,M=[P[k].values for k in['open','high','low','close','volume','med20']]
n,m=C.shape
tr=(V>0)&np.isfinite(C)
Cf=pd.DataFrame(np.where(tr,C,np.nan)).ffill(limit=5).values
pc=np.vstack([np.full((1,m),np.nan),Cf[:-1]])
ret=C/pc-1
lr=np.log(Cf/np.vstack([np.full((1,m),np.nan),Cf[:-1]]))
sig=pd.DataFrame(lr).rolling(20,min_periods=15).std().shift(1).values
TOL=0.0675
liq=(M>=1e10)&(ex=='HOSE')[None,:]
fl=tr&(ret<=-TOL)&liq
lockfl=fl&(H==L)   # rigid
rows=[]
for j in np.where(fl.any(0))[0]:
    for i in np.where(fl[:,j])[0]:
        if i<1 or i+12>=n: continue
        if fl[i-1,j]: continue   # first floor-close of a run
        # find first session s>i with trade and open not at floor (open/prev_close > -TOL) 
        s=None
        for k in range(i+1,i+11):
            if tr[k,j] and (O[k,j]/Cf[k-1,j]-1)>-TOL: s=k;break
        # exit at open s ; also at close s
        sg=sig[i,j]
        run=1
        while i+run<n and fl[i+run,j]: run+=1
        rows.append((cal[i],sg,run,O[s,j]/C[i,j]-1 if s else np.nan, C[s,j]/C[i,j]-1 if s else np.nan, s-i if s else np.nan, C[i,j]/Cf[i-1,j]-1, lockfl[i,j]))
r=pd.DataFrame(rows,columns=['d','sig','run','x_open','x_close','sess','r_first','rigid'])
print("first-floor-close events (HOSE liquid):",len(r),"rigid:",r.rigid.sum())
for nm,x in (('all floor-close',r),('rigid (H==L) first day',r[r.rigid])):
    xx=x.dropna(subset=['x_open'])
    print(f"-- {nm}: n={len(x)}; no unlocked open in 10 sessions: {x.x_open.isna().mean():.3f}; sessions to first unlocked open: {x.sess.value_counts(normalize=True).sort_index().round(3).to_dict()}")
    band=(1-0.07)**2-1
    el=-1.64*xx.sig*np.sqrt(1+2)   # days_liq 1 + blocked 2
    elow=np.minimum(el,band)
    print(f"   realized x_open from locked close: mean {xx.x_open.mean():.3f}, p10 {xx.x_open.quantile(.1):.3f}, p5 {xx.x_open.quantile(.05):.3f}, p1 {xx.x_open.quantile(.01):.3f}; E_low floor-chain band={band:.3f}; share realized worse than E_low band: {(xx.x_open<elow).mean():.3f}; worse than -13.5%: {(xx.x_open<band).mean():.3f}")
    print("   (mean sigma20 %.3f; mean formula band %.3f)"%(xx.sig.mean(),el.mean()))
    # path: close-based loss to first unlocked close
    print("   x_close p5 %.3f p1 %.3f mean %.3f"%(xx.x_close.quantile(.05),xx.x_close.quantile(.01),xx.x_close.mean()))
print("run length dist (floor close runs, liquid HOSE):", r.run.value_counts(normalize=True).sort_index().head(8).round(3).to_dict(), " rigid first-day:", r[r.rigid].run.value_counts(normalize=True).sort_index().head(8).round(3).to_dict())
r['yr']=r.d.dt.year
print(r.groupby('yr').agg(n=('run','size'),run_ge3=('run',lambda s:(s>=3).mean()),x_open_p5=('x_open',lambda s:s.quantile(.05))).round(3))
