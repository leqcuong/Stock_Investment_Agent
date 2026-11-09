import numpy as np, pandas as pd
cal,syms,P=pd.read_pickle("panel.pkl"); sy=pd.read_pickle("sy.pkl").set_index('symbol')
exch=sy.exchange.reindex(syms).values
O,H,L,C,V,M=[P[k].values for k in['open','high','low','close','volume','med20']]
traded=(V>0)&~np.isnan(C)&(H>=L)&(L>0)&(C<=H*(1+1e-9))&(C>=L*(1-1e-9))
k=3-2*np.sqrt(2)
with np.errstate(all='ignore'):
    H0,L0,H1,L1=H[:-1],L[:-1],H[1:],L[1:]
    beta=np.log(H0/L0)**2+np.log(H1/L1)**2
    gamma=np.log(np.maximum(H0,H1)/np.minimum(L0,L1))**2
    alpha=(np.sqrt(2*beta)-np.sqrt(beta))/k-np.sqrt(gamma/k)
    S=2*(np.exp(alpha)-1)/(1+np.exp(alpha))
    eta0=(np.log(H0)+np.log(L0))/2; eta1=(np.log(H1)+np.log(L1))/2; c0=np.log(C[:-1])
    AR=4*(c0-eta0)*(c0-eta1)
ok=traded[:-1]&traded[1:]&(H0>L0)&(H1>L1)
edges=[1e9,1e10,3e10,1e11,np.inf]; bl=['B0 1-10bn(ref)','B1 10-30bn','B2 30-100bn','B3 >=100bn']
ii,jj=np.where(ok)
d=pd.DataFrame({'i':ii,'j':jj,'cs':S[ii,jj],'ar':AR[ii,jj],'med':M[:-1][ii,jj],'ex':exch[jj]})
d['d']=cal[:-1][d.i]; d=d[d.med>=1e9]
d['b']=pd.cut(d.med,edges,labels=bl,right=False)
d['era']=np.where(d.d>=pd.Timestamp("2023-09-11"),'1m-era','pre')
for per,dd in [("ALL",d),("1m-era",d[d.era=='1m-era'])]:
    print("=====",per,"pairs",len(dd))
    # pooled mean of raw (unfloored) estimate by ex x bucket -> bps
    def a(x):
        ar=x.ar.mean()
        return pd.Series({'pairs':len(x),'CS_pooled_mean_bps':x.cs.mean()*1e4,'CS_pooled_median_pair_bps':x.cs.median()*1e4,'AR_pooled_sqrt_bps':(np.sqrt(ar)*1e4 if ar>0 else 0.0)})
    print(dd[dd.ex.isin(['HOSE','HNX','UPCOM'])].groupby(['ex','b'],observed=True).apply(a).round(1).to_string())
    print(dd.groupby('b',observed=True).apply(a).round(1).to_string())
    # per-symbol means (>=100 pairs in that bucket)
    gs=dd.groupby(['j','b'],observed=True).agg(n=('cs','size'),cs=('cs','mean'),ar=('ar','mean')).reset_index(); gs=gs[gs.n>=100]
    gs['arS']=np.sqrt(gs.ar.clip(lower=0))
    gs['ex']=exch[gs.j]
    def b(x): return pd.Series({'syms':len(x),'CS_med_bps':x.cs.median()*1e4,'CS_IQR':f"{x.cs.quantile(.25)*1e4:.0f}..{x.cs.quantile(.75)*1e4:.0f}",'AR_med_bps':x.arS.median()*1e4,'AR_IQR':f"{x.arS.quantile(.25)*1e4:.0f}..{x.arS.quantile(.75)*1e4:.0f}"})
    print("per-symbol (>=100 pairs in bucket):"); print(gs.groupby('b',observed=True).apply(b).round(1).to_string())
    print(gs[gs.ex.isin(['HOSE','HNX','UPCOM'])].groupby(['ex','b'],observed=True).apply(b).round(1).to_string())
# tick floor, recent window
print("\n=== tick / price (adjusted close proxy), sessions >=2025-07-01, gate-pass name-days")
m=(cal>=pd.Timestamp("2025-07-01"))
G=(M>=1e10)&~np.isnan(C)&m[:,None]
ti,tj=np.where(G); px=C[ti,tj]*1000; e=exch[tj]
tick=np.where(e=='HOSE',np.where(px<10000,10,np.where(px<50000,50,100)),100)
bps=tick/px*1e4
for ex in ['HOSE','HNX','UPCOM']:
    s=e==ex; print(ex,"N",s.sum(),"tick bps q25/50/75:",np.percentile(bps[s],[25,50,75]).round(1),"median px VND",np.median(px[s]))
print("ALL q25/50/75",np.percentile(bps,[25,50,75]).round(1))
