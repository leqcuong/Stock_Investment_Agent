import sys; sys.path.insert(0, r'../r10_stress/round1')
import numpy as np, pandas as pd
exec(open(r'../r10_stress/round1/common.py').read())
lr=np.log(C/C.shift(1)).where(consec&(V>0)&(V.shift(1)>0))
sig=lr.rolling(20,min_periods=15).std()
idx=P['idx_close']['VNINDEX']; sidx=np.log(idx/idx.shift(1)).rolling(20).std()
sidx_df=pd.DataFrame(np.repeat(sidx.values[:,None],len(syms),axis=1),index=cal,columns=syms)
chain=1-0.93**3
s=np.maximum(chain,3*np.maximum(sig,2*sidx_df)*np.sqrt(10))
m=(cal>=pd.Timestamp('2025-01-01'))
ok=sample.loc[m]
d=(s.diff().abs()/s.shift(1)).loc[m].where(ok&ok.shift(1,fill_value=False))
v=d.stack().dropna()
print('2025-26 liquid name-days',len(v),'median |ds/s| %.3f%%'%(100*v.median()),'p90 %.2f%%'%(100*v.quantile(.9)),'p99 %.2f%%'%(100*v.quantile(.99)))
print('share of days with |ds/s|>=5%%: %.1f%%, >=10%%: %.1f%%'%(100*(v>=.05).mean(),100*(v>=.10).mean()))
# 5-session change
d5=(s/s.shift(5)-1).loc[m].where(ok).stack().dropna()
print('5-session |ds/s| median %.1f%% p90 %.1f%%'%(100*d5.abs().median(),100*d5.abs().quantile(.9)))
print('sidx20 range 2025-26: min %.4f max %.4f ; floor-binding share (2*sidx*3*sqrt10 > chain): %.1f%%'%(sidx.loc[m].min(),sidx.loc[m].max(),100*(2*sidx.loc[m]*3*np.sqrt(10)>chain).mean()))
# in last 60 sessions, share of names where s is set by index floor
last=s.index[-1]; sg=np.maximum(sig.loc[last],2*sidx.loc[last]); print('last day: share of liquid names whose sigma_eff is the INDEX floor: %.0f%%'%(100*(2*sidx.loc[last]>=sig.loc[last])[sample.loc[last]].mean()))
