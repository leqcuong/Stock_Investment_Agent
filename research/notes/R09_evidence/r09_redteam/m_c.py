import numpy as np, pandas as pd
cal,syms,P=pd.read_pickle('../r09_exec/panel.pkl')
sy=pd.read_pickle('../r09_exec/sy.pkl').set_index('symbol'); ex=sy.exchange.reindex(syms).values
O,H,L,C,V,M=[P[k].values for k in['open','high','low','close','volume','med20']]
n,m=C.shape
tr=(V>0)&np.isfinite(C)
Cf=pd.DataFrame(np.where(tr,C,np.nan)).ffill(limit=5).values
r20=Cf/np.roll(Cf,20,axis=0)-1; r20[:20]=np.nan
hi20=pd.DataFrame(Cf).rolling(20,min_periods=15).max().values
vavg=pd.DataFrame(np.where(tr,V,np.nan)).rolling(20,min_periods=15).mean().values
sma50=pd.DataFrame(Cf).rolling(50,min_periods=40).mean().values
gate=(M>=1e10)&(ex=='HOSE')[None,:]&tr
rows=[]
for i in range(60,n-12):
    e=i+1
    g=np.where(gate[i])[0]
    if len(g)<20: continue
    rk=pd.Series(r20[i,g]).rank(pct=True).values
    for jj,j in enumerate(g):
        if not (O[e,j]>0): continue
        sigA = rk[jj]>=0.9 and Cf[i,j]>sma50[i,j]
        sigB = Cf[i,j]>=hi20[i,j]*0.9999 and V[i,j]>=1.5*vavg[i,j]
        if not (sigA or sigB): continue
        pc=C[i,j]
        gap=O[e,j]/pc-1
        # fwd return from entry open to open e+10 (if the e+10 row missing, nan)
        o10=O[e+10,j] if V[e+10,j]>0 else np.nan
        # next-day close at ceiling?
        cl=C[e,j]/pc-1
        rows.append((cal[i],sigA,sigB,gap,O[e,j],o10/O[e,j]-1 if np.isfinite(o10) else np.nan,V[e,j]>0,cl, (H[e,j]==L[e,j]), C[i,j]/Cf[i-1,j]-1 if i>0 else np.nan))
r=pd.DataFrame(rows,columns=['d','A','B','gap','o','r10','trd','cl','rigid','ret_t'])
r['yr']=r.d.dt.year
print(len(r), r.A.sum(), r.B.sum())
CEIL=0.0675
for name,mask in (('A top-decile RS + >SMA50',r.A),('B 20d breakout + vol surge',r.B)):
    x=r[mask]
    print('==',name,len(x))
    print(' P(open traded)',x.trd.mean().round(3))
    xt=x[x.trd]
    out=[]
    out.append(('all signals (no skip)',len(xt),xt.r10.mean(),xt.r10.median()))
    ceil=xt.gap>=CEIL
    out.append(('open at/near ceiling (locked buy)',ceil.sum(),xt[ceil].r10.mean(),xt[ceil].r10.median()))
    for w in (0.01,0.02,0.03):
        up=xt.gap>w; dn=xt.gap<-w; ins=~(up|dn)
        out.append((f'gap>+{int(w*100)}% (skip high)',up.sum(),xt[up].r10.mean(),xt[up].r10.median()))
        out.append((f'gap<-{int(w*100)}% (skip low)',dn.sum(),xt[dn].r10.mean(),xt[dn].r10.median()))
        out.append((f'inside +-{int(w*100)}% (filled)',ins.sum(),xt[ins].r10.mean(),xt[ins].r10.median()))
    for o in out: print(f'  {o[0]:38s} n={o[1]:6d} share={o[1]/len(xt):.3f} mean r10={o[2]*100:6.2f}% med={o[3]*100:6.2f}%')
    # ceiling-open next-day close rigid share
    cc=xt[ceil]; print('  ceiling-open: share rigid (H==L) day',cc.rigid.mean().round(3),' by year n',cc.groupby('yr').size().to_dict())
    print('  by year mean r10 all vs filled(+-2%):', {y:(round(g.r10.mean()*100,2), round(g[(g.gap.abs()<=0.02)].r10.mean()*100,2)) for y,g in xt.groupby('yr')})
r.to_pickle('sigset.pkl')
