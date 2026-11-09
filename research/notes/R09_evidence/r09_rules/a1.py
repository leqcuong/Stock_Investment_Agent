import pandas as pd, numpy as np
tr=pd.read_pickle('tr.pkl')
def tick_vnd(p_vnd, ex):
    p=np.asarray(p_vnd)
    t=np.where(p<10000,10,np.where(p<50000,50,100))
    return np.where(ex=='HOSE',t,100)
ex=tr.exchange.values
for col in ['open','high','low','close','prev_close']:
    tr[col+'_v']=tr[col]*1000
def on_grid(col):
    v=tr[col+'_v'].values
    tk=tick_vnd(v,ex)
    r=np.abs(v/tk-np.round(v/tk))
    return r<2e-3
g=np.ones(len(tr),bool)
for col in ['open','high','low','close','prev_close']:
    g&=on_grid(col)
tr['grid']=g
tr['year']=tr.d.dt.year
print(tr.groupby('year').grid.mean())
print(tr.groupby(['exchange']).grid.mean())
tr.to_pickle('tr2.pkl')
