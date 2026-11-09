import numpy as np, pandas as pd
cal,syms,P=pd.read_pickle('../r09_exec/panel.pkl')
sy=pd.read_pickle('../r09_exec/sy.pkl').set_index('symbol'); ex=sy.exchange.reindex(syms).values
O,H,L,C,V,M=[P[k].values for k in['open','high','low','close','volume','med20']]
n,m=C.shape
tr=(V>0)&np.isfinite(C)
Cf=pd.DataFrame(np.where(tr,C,np.nan)).ffill(limit=5).values
lr=np.log(Cf/np.vstack([np.full((1,m),np.nan),Cf[:-1]]))
sig=pd.DataFrame(lr).rolling(20,min_periods=15).std().values
gate=(M>=1e10)&(ex=='HOSE')[None,:]&tr
r20=Cf/np.roll(Cf,20,axis=0)-1
rows=[]
for i in range(60,n):
    g=np.where(gate[i])[0]
    if len(g)<20: continue
    rk=pd.Series(r20[i,g]).rank(pct=True).values
    s=sig[i,g]
    rows.append((cal[i],np.nanmedian(s),np.nanmedian(s[rk>=0.9])))
d=pd.DataFrame(rows,columns=['d','all','top']).set_index('d')
print("median sigma20 gate names: all",d['all'].median().round(4),"top-RS decile",d['top'].median().round(4))
mo=d.resample('ME').mean()
print("monthly cross-sectional median sigma20 : min %.4f (%s) max %.4f (%s)"%(mo['all'].min(),mo['all'].idxmin().date(),mo['all'].max(),mo['all'].idxmax().date()))
for per in ('2022-04','2022-11','2023-06','2025-04'):
    print(per, mo.loc[per,'all'].round(4).values, mo.loc[per,'top'].round(4).values)
for expo in (0.3,0.5):
    for s in (0.016,0.025,0.035):
        print(f"exposure {expo:.0%} sigma {s:.1%}: E_low haircut (z1.64,n=1) = {expo*1.64*s:.2%} of equity; plus 2x(0.03%fee+0.1%tax half)... ")
