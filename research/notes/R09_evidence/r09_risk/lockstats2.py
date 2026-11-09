import pandas as pd, numpy as np
tr=pd.read_pickle(r"..\r09_rules\tr.pkl")
print(tr.columns.tolist(), len(tr))
band={'HOSE':.07,'HNX':.10,'UPCOM':.15}
tr=tr[tr.exchange.isin(band)].copy()
tr['band']=tr.exchange.map(band)
tr['ret']=tr.close/tr.prev_close-1
tr['lr']=np.log(tr.close/tr.prev_close)
tol=0.003
tr['floor_close']=(tr.gap_sess==1)&(tr.ret<=-tr.band+tol)
tr['rigid']=tr.floor_close&(tr.open==tr.high)&(tr.high==tr.low)&(tr.low==tr.close)
tr=tr.sort_values(['symbol','sidx']).reset_index(drop=True)
# sigma20 of log returns over previous 20 traded rows (lagged 1)
tr['sig']=tr.groupby('symbol').lr.transform(lambda s:s.shift(1).rolling(20,min_periods=15).std())
liq=tr.med20>=1e10
print("liquid rows",liq.sum(),"floor_close liquid by venue:\n",tr[liq&tr.floor_close].groupby('exchange').size())
# --- events: floor-close day t; blocked = no row or all trading at/below floor. exit possible at first session with row and high>prev_close*(1-band)*(1+tol)
out=[]
for sym,g in tr.groupby('symbol',sort=False):
    s=g.sidx.values; ix={v:i for i,v in enumerate(s)}
    fc=np.where(g.floor_close.values)[0]
    if len(fc)==0: continue
    close=g.close.values; opn=g.open.values; high=g.high.values; low=g.low.values; pc=g.prev_close.values
    for i in fc:
        t=s[i]; P0=close[i]; k=0; j=i+1; last_floor=P0; unresolved=True; nrows_missing=0
        while True:
            sess=t+1+k
            if j<len(s) and s[j]==sess:   # row exists
                flo=pc[j]*(1-g.band.values[j])
                if opn[j]>flo*(1+tol):
                    out.append((sym,t,g.exchange.values[i],g.med20.values[i],k,1-opn[j]/P0,1-low[j]/P0,False)); break
                k+=1; j+=1; last_floor=close[j-1]
            else:
                if j<len(s) and s[j]>sess: k+=1; nrows_missing+=1   # missing session counts as blocked
                else:                      # past end of data
                    out.append((sym,t,g.exchange.values[i],g.med20.values[i],k,np.nan,np.nan,True)); break
            if k>40: out.append((sym,t,g.exchange.values[i],g.med20.values[i],k,np.nan,np.nan,True)); break
ev=pd.DataFrame(out,columns=['sym','t','ex','med','k','dd_open','dd_low','cens'])
ev.to_pickle('lock_events2.pkl')
def summ(e,name):
    e=e[~e.cens]
    print(f"\n{name}: n={len(e)}")
    print(" extra blocked sessions k after floor-close day: P(k>=1,2,3,5,10)=",[round((e.k>=x).mean(),3) for x in (1,2,3,5,10)],"mean",round(e.k.mean(),2),"p90",e.k.quantile(.9),"p99",e.k.quantile(.99),"max",e.k.max())
    d=e.dd_open.dropna()
    print(" extra drawdown 1-open_exit/close_t: q50,75,90,95,99 =",[round(d.quantile(q),3) for q in (.5,.75,.9,.95,.99)],"share>0",round((d>0).mean(),3))
    return e
L=ev[(ev.med>=1e10)]
for ex in ('HOSE','HNX','UPCOM'):
    summ(L[L.ex==ex],"liquid "+ex)
H=L[L.ex=='HOSE']; H=H[~H.cens]
b=.07
for kk in (1,2,3,5):
    sub=H[H.k==kk] if kk<5 else H[H.k>=5]
    print("k",kk,"n",len(sub),"median extra dd",round(sub.dd_open.median(),3),"compounded band model",round(1-(1-b)**kk,3)) 
cov={k:round((H.dd_open<=1-(1-b)**k).mean(),3) for k in (1,2,3,4,5)}
print("coverage of liquid HOSE extra drawdown by (1-band)^k:",cov)

tr2=tr.set_index(['symbol','sidx'])
fcs=set(zip(tr[tr.floor_close].symbol,tr[tr.floor_close].sidx))
H2=H.copy(); H2['prevfloor']=[(a,b-1) in fcs for a,b in zip(H2.sym,H2.t)]
R=H2[~H2.prevfloor]
print("run-start events: n",len(R),"P(k>=1,2,3,5,10)=",[round((R.k>=x).mean(),3) for x in (1,2,3,5,10)],"max",R.k.max())
print("dd quantiles run-start:",[round(R.dd_open.quantile(q),3) for q in (.5,.75,.9,.95,.99)])
print("censored liquid HOSE:",int(L[L.ex=='HOSE'].cens.sum()))
cal=pd.read_pickle(r"..\r09_rules\cal.pkl")
H2['yr']=pd.DatetimeIndex(cal.values[H2.t.values]).year
print(H2.groupby('yr').agg(n=('k','size'),p_k1=('k',lambda x:(x>=1).mean()),p_k3=('k',lambda x:(x>=3).mean()),dd95=('dd_open',lambda x:x.quantile(.95))).round(3))
