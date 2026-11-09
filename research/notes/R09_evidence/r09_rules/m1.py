import sqlite3, pandas as pd, numpy as np, time
tr=pd.read_pickle('tr3.pkl')
tr=tr[tr.d>='2023-09-11'].copy()
def tk(p,ex):
    t=np.where(p<10000,10,np.where(p<50000,50,100))
    return np.where(ex=='HOSE',t,100)
tick_rel=tk(tr.close_v.values,tr.exchange.values)/tr.prev_close_v.values
gridok=(tr.grid&(tr.gap_sess==1)).values
ref=tr.prev_close.values
c_thr=np.where(gridok,tr.ceil.values/1000-1e-6, ref*(1+tr.b.values-tick_rel)-1e-6*ref)
f_thr=np.where(gridok,tr.flo.values/1000+1e-6, ref*(1-tr.b.values+tick_rel)+1e-6*ref)
tr['c_thr']=c_thr; tr['f_thr']=f_thr
tr['dkey']=tr.d.dt.strftime('%Y-%m-%d')
cols=['symbol','dkey','exchange','liq','grid','gap_sess','prev_close','c_thr','f_thr','lock_c','lock_f','volume','open','high','low','close','med20','b']
tr=tr[cols]
con=sqlite3.connect("file:D:/AI/VN_Stock_Scanner/data/intraday_1m.sqlite?mode=ro",uri=True)
syms=sorted(tr.symbol.unique())
out=[]
t0=time.time()
def eff(m):  # minutes since 09:00 w/o lunch
    return np.where(m<11*60+30+1, m-540, np.where(m<13*60, 11*60+30-540, m-540-90))
for i,s in enumerate(syms):
    b=pd.read_sql("select ts,open,high,low,close,volume from bars_1m where symbol=?",con,params=(s,))
    if b.empty: continue
    lt=b.ts.values+7*3600
    b['dkey']=pd.to_datetime(lt,unit='s').strftime('%Y-%m-%d')
    b['m']=(lt%86400)//60
    b['e']=eff(b.m.values)
    day=tr[tr.symbol==s]
    b=b.merge(day[['dkey','c_thr','f_thr']],on='dkey',how='inner')
    if b.empty: continue
    b['at_c']=b.high>=b.c_thr; b['full_c']=b.low>=b.c_thr; b['dep_c']=b.low<b.c_thr
    b['at_f']=b.low<=b.f_thr; b['full_f']=b.high<=b.f_thr; b['dep_f']=b.high>b.f_thr
    b['pv']=b.close*b.volume
    g=b.groupby('dkey')
    r=pd.DataFrame({'nbar':g.size(),'vol1m':g.volume.sum(),'pv':g.pv.sum(),'hi1m':g.high.max(),'lo1m':g.low.min(),
                    'first_e':g.e.min(),'last_e':g.e.max()})
    for k in ['c','f']:
        t=b[b['at_'+k]].groupby('dkey').e.min().rename('ft_'+k)
        r=r.join(t)
        bb=b.join(t,on='dkey')
        dep=bb[bb['dep_'+k]&(bb.e>bb['ft_'+k])&bb['ft_'+k].notna()].groupby('dkey').e.min().rename('dep_'+k)
        r=r.join(dep)
        r['volfull_'+k]=b[b['full_'+k]].groupby('dkey').volume.sum()
        r['voltouch_'+k]=b[b['at_'+k]].groupby('dkey').volume.sum()
        r['nfull_'+k]=b[b['full_'+k]].groupby('dkey').size()
    r['symbol']=s
    out.append(r.reset_index())
    if i%100==0: print(i,len(syms),time.time()-t0,flush=True)
res=pd.concat(out)
res=res.merge(tr,on=['symbol','dkey'],how='right')
res.to_pickle('m1res.pkl')
print('done',res.shape,time.time()-t0)
