import numpy as np, pandas as pd
cal,syms,P=pd.read_pickle("panel.pkl"); sy=pd.read_pickle("sy.pkl").set_index('symbol')
exch=sy.exchange.reindex(syms).values
O,H,L,C,V,M=[P[k].values for k in['open','high','low','close','volume','med20']]
traded=(V>0)&~np.isnan(C)&(H>=L)&(L>0)&(C<=H*(1+1e-9))&(C>=L*(1-1e-9))
k=3-2*np.sqrt(2)
def cs(H0,L0,H1,L1):
    beta=np.log(H0/L0)**2+np.log(H1/L1)**2
    gamma=np.log(np.maximum(H0,H1)/np.minimum(L0,L1))**2
    alpha=(np.sqrt(2*beta)-np.sqrt(beta))/k-np.sqrt(gamma/k)
    return 2*(np.exp(alpha)-1)/(1+np.exp(alpha))
with np.errstate(all='ignore'):
    H0,L0,H1,L1=H[:-1],L[:-1],H[1:],L[1:]
    S=cs(H0,L0,H1,L1)
    eta0=(np.log(H0)+np.log(L0))/2; eta1=(np.log(H1)+np.log(L1))/2; c0=np.log(C[:-1])
    AR=4*(c0-eta0)*(c0-eta1)          # squared-spread estimate pair term (c_t - eta_t)(c_t - eta_t+1)
pair_ok=traded[:-1]&traded[1:]
rngpos=(H0>L0)&(H1>L1)
bucket_edges=[1e9,1e10,3e10,1e11,np.inf]; bl=['B0 1-10bn(ref,below gate)','B1 10-30bn','B2 30-100bn','B3 >=100bn']
Mt=M[:-1]
rows=[]
dates=cal[:-1]
ym=(dates.year*100+dates.month).values
for variant,mask in [("range>0 both days",pair_ok&rngpos),("traded both days incl. H==L",pair_ok)]:
    jj,ii=np.where(mask.T)  # symbol j, time i
    # arrays
    d=pd.DataFrame({'j':np.where(mask)[1],'i':np.where(mask)[0]})
    d['cs']=S[d.i,d.j]; d['ar']=AR[d.i,d.j]; d['med']=Mt[d.i,d.j]; d['ym']=ym[d.i]; d['ex']=exch[d.j]
    d=d[d.med>=1e9]
    d['b']=pd.cut(d.med,bucket_edges,labels=bl,right=False)
    d['p1m']=dates[d.i]>=pd.Timestamp("2023-09-11")
    d['cs0']=d.cs.clip(lower=0)
    # pooled median two-day estimates (neg->0)
    print("\n###",variant,"pairs",len(d))
    # per symbol-month aggregates with >=10 pairs
    g=d.groupby(['j','ym','b','ex'],observed=True).agg(n=('cs','size'),cs_raw=('cs','mean'),cs_z=('cs0','mean'),ar=('ar','mean')).reset_index()
    g=g[g.n>=10]
    g['cs_raw']=g.cs_raw.clip(lower=0)*1e4  # bps, floor at 0 of the raw monthly mean
    g['cs_z']=g.cs_z*1e4
    g['ar_s']=np.sqrt(g.ar.clip(lower=0))*1e4
    g['ar_neg']=(g.ar<0)
    for per,gg in [("ALL",g),("1m-era (month>=202309)",g[g.ym>=202309])]:
        print("-- period",per,"symbol-months",len(gg))
        def agg(x): 
            return pd.Series({'N':len(x),'CS_raw_med':x.cs_raw.median(),'CS_raw_IQR':f"{x.cs_raw.quantile(.25):.0f}-{x.cs_raw.quantile(.75):.0f}",'CS_negz_med':x.cs_z.median(),'CS_negz_IQR':f"{x.cs_z.quantile(.25):.0f}-{x.cs_z.quantile(.75):.0f}",'AR_med':x.ar_s.median(),'AR_IQR':f"{x.ar_s.quantile(.25):.0f}-{x.ar_s.quantile(.75):.0f}",'AR_floor0_share':x.ar_neg.mean()})
        r=gg[gg.ex.isin(['HOSE','HNX','UPCOM'])].groupby(['ex','b'],observed=True).apply(agg)
        print(r.round(3).to_string())
        print(gg.groupby('b',observed=True).apply(agg).round(3).to_string())
