import sys, pandas as pd, numpy as np
from fractions import Fraction as F
sys.path.insert(0, r'../r10_sizing')
from sizing_ref import *
D=pd.read_pickle('a_names.pkl'); sidx=0.0106
cfg=Config(vol_m=F(3),gap_allowance=F(25,1000))
def q_for(r,E,cfg=cfg):
    px=int(round(r.px)); t=tick(px); entry=int(round(px/t)*t); stop=int(entry*(1-r.stopd))
    sg=F(max(r.sig,2*sidx)).limit_denominator(100000)
    res=size_position(Plan(r.sym,"HOSE",entry,stop,"RAW",0,("X",),0,None,sg),Account(E,0,E,(),0,(),(),F(1)),Market(int(r.tv),"MATCHED",int(r.vol)),cfg)
    return res.q_allowed, entry, res
bins=[0,10000,20000,30000,50000,100000,1e9]
D['bin']=pd.cut(D.px,bins)
for E in (100_000_000,500_000_000,2_000_000_000):
    out=[]
    for r in D.itertuples():
        q,e,res=q_for(r,E); out.append((q,e,res.q_allowed==0, res.constraints['STRESS'].q_shares, res.constraints['LIQUIDITY'].q_shares))
    D['q']=[o[0] for o in out]; D['zero']=D.q==0; D['lt3']=D.q<300
    print('E=%dm'%(E/1e6)); print(D.groupby('bin',observed=True).agg(n=('sym','count'),zero=('zero','mean'),lt3=('lt3','mean')).round(2).to_string())
# how many names could the scanner ever size with 3+ lots at each equity, price needed: lot value
D['lotval']=D.px*100
print('median lot value VND', D.lotval.median(), 'p90', D.lotval.quantile(.9))
# invested capacity: joint cap 3%/s vs the stress sizing
sg=np.maximum(D.sig,2*sidx); s=np.maximum(1-0.93**3,3*sg*np.sqrt(10)); print('s median',s.median(),'1%/s median pos%E',(0.01/s).median()*100,' joint 3%/s invested max %E median',(0.03/s).median()*100)
# the E at which median name gets >=3 lots
for tgt in (1,3):
    need=[]
    for r in D.itertuples():
        lo,hi=1e7,1e11
        for _ in range(40):
            mid=(lo+hi)/2; q,_,_=q_for(r,int(mid))
            if q>=100*tgt: hi=mid
            else: lo=mid
        need.append(hi)
    print('equity needed for >=%d lot: median %.0fm, p25 %.0fm p75 %.0fm p90 %.0fm'%(tgt,np.median(need)/1e6,np.quantile(need,.25)/1e6,np.quantile(need,.75)/1e6,np.quantile(need,.9)/1e6))
