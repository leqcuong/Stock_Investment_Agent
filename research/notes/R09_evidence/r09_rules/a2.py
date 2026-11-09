import pandas as pd, numpy as np
pd.set_option('display.width',200); pd.set_option('display.max_columns',50)
tr=pd.read_pickle('tr2.pkl')
tr=tr[tr.exchange.isin(['HOSE','HNX','UPCOM'])&tr.prev_close.notna()].copy()
B={'HOSE':.07,'HNX':.10,'UPCOM':.15}
tr['b']=tr.exchange.map(B)
def tk(p,ex):
    t=np.where(p<10000,10,np.where(p<50000,50,100))
    return np.where(ex=='HOSE',t,100)
ref=tr.prev_close_v.values; ex=tr.exchange.values; b=tr.b.values
raw_c=ref*(1+b); t_c=tk(raw_c,ex); ceil=np.floor(raw_c/t_c+1e-9)*t_c
raw_f=ref*(1-b); t_f=tk(raw_f,ex); flo=np.ceil(raw_f/t_f-1e-9)*t_f
ceil_n=np.round(raw_c/t_c)*t_c; flo_n=np.round(raw_f/t_f)*t_f
tr['ceil']=ceil; tr['flo']=flo
cl=tr.close_v.values
g=tr.grid.values&(tr.gap_sess.values==1)
print('grid&consecutive rows',g.sum())
# rounding-direction test on grid rows: closes above floor-rounded ceiling?
m=g&(ex!='UPCOM')
print('HOSE/HNX grid: close>ceil(floor-round)', (cl[m]>ceil[m]+1).sum(), ' close==ceil',(np.abs(cl[m]-ceil[m])<1).sum(),' ceil_nearest!=ceil',(np.abs(ceil_n[m]-ceil[m])>1).sum(),' close==ceil_nearest where differs',(((np.abs(ceil_n[m]-ceil[m])>1)&(np.abs(cl[m]-ceil_n[m])<1))).sum())
print('close<flo',(cl[m]<flo[m]-1).sum(),' close==flo',(np.abs(cl[m]-flo[m])<1).sum(),' flo_nearest!=flo',(np.abs(flo_n[m]-flo[m])>1).sum(),' close==flo_nearest where differs',(((np.abs(flo_n[m]-flo[m])>1)&(np.abs(cl[m]-flo_n[m])<1))).sum())
for e in ['HOSE','HNX','UPCOM']:
    mm=g&(ex==e)
    print(e,'grid rows',mm.sum(),'close>ceil',(cl[mm]>ceil[mm]+1).sum(),'close<flo',(cl[mm]<flo[mm]-1).sum(),'at ceil',(np.abs(cl[mm]-ceil[mm])<1).sum(),'at flo',(np.abs(cl[mm]-flo[mm])<1).sum())
# tolerant rule
r=tr.close.values/tr.prev_close.values-1
tick_rel=tk(tr.close_v.values,ex)/ref
tol_c = r>= b-tick_rel-1e-6
tol_f = r<= -b+tick_rel+1e-6
strict_c=np.abs(cl-ceil)<1; strict_f=np.abs(cl-flo)<1
print('on grid rows: tolerant vs strict ceil: tol&~strict',(tol_c&~strict_c)[g].sum(),'strict&~tol',(~tol_c&strict_c)[g].sum(),'strict',strict_c[g].sum())
print('on grid rows: tolerant vs strict floor: tol&~strict',(tol_f&~strict_f)[g].sum(),'strict&~tol',(~tol_f&strict_f)[g].sum(),'strict',strict_f[g].sum())
tr['tol_c']=tol_c; tr['tol_f']=tol_f; tr['strict_c']=strict_c; tr['strict_f']=strict_f
# which rule for flagged: grid -> strict, nongrid -> tolerant
tr['lock_c']=np.where(tr.grid&(tr.gap_sess==1),strict_c,tol_c)
tr['lock_f']=np.where(tr.grid&(tr.gap_sess==1),strict_f,tol_f)
tr['r']=r
tr['lh']=(tr.high==tr.low)
tr['liq']=pd.cut(tr.med20,[-1,1e9,1e10,1e18],labels=['<1bn','1-10bn','>=10bn'])
tr['liq']=tr.liq.astype(object).where(tr.med20.notna(),'na')
tr['beyond']=(np.abs(r)>b*1.02)
tr.to_pickle('tr3.pkl')
def summ(by):
    o=tr.groupby(by).agg(n=('r','size'),ceil=('lock_c','mean'),floor=('lock_f','mean'),lh=('lh','mean'),
        ceil_lh=('lock_c',lambda s: np.nan),)
    return o
def tab(by):
    rows=[]
    for k,gp in tr.groupby(by,observed=True):
        rows.append(dict(key=k,n=len(gp),ceil_pct=100*gp.lock_c.mean(),floor_pct=100*gp.lock_f.mean(),
          lh_pct=100*gp.lh.mean(),lh_given_ceil=100*gp.lh[gp.lock_c].mean(),lh_given_floor=100*gp.lh[gp.lock_f].mean(),
          open_at_ceil_given_ceil=100*((np.abs(gp.open_v-gp.ceil)<1)|(gp.open/gp.prev_close-1>=gp.b-tk(gp.open_v.values,gp.exchange.values)/gp.prev_close_v-1e-6))[gp.lock_c].mean()))
    return pd.DataFrame(rows).round(3)
print(tab('exchange')); print(tab(['exchange','liq'])); print(tab('year'))
print(tab(['exchange','year']))
