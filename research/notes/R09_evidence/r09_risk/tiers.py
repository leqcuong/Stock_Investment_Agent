import pandas as pd, numpy as np
tr=pd.read_pickle(r"..\r09_rules\tr.pkl"); tr=tr[tr.exchange=='HOSE']
tol=.003; tr['ret']=tr.close/tr.prev_close-1
tr['fc']=(tr.gap_sess==1)&(tr.ret<=-.07+tol)
tr['t1']=tr.fc&(tr.open==tr.high)&(tr.high==tr.low)&(tr.low==tr.close)
tr['t2']=tr.fc&(tr.open<=tr.prev_close*(1-.07+tol))&~tr.t1     # open and close at floor, but range
tr['t3']=tr.fc&~tr.t1&~tr.t2
ev=pd.read_pickle('lock_events2.pkl'); ev=ev[(ev.ex=='HOSE')&(ev.med>=1e10)&~ev.cens]
m=ev.merge(tr[['symbol','sidx','t1','t2','t3']],left_on=['sym','t'],right_on=['symbol','sidx'],how='left')
for n in ('t1','t2','t3'):
    s=m[m[n]==True]
    print(n,"n",len(s),"P(k>=1)",round((s.k>=1).mean(),3),"P(k>=2)",round((s.k>=2).mean(),3),"P(k>=3)",round((s.k>=3).mean(),3),"dd95",round(s.dd_open.quantile(.95),3),"dd99",round(s.dd_open.quantile(.99),3))
