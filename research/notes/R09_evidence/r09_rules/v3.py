import pandas as pd, numpy as np
pd.set_option('display.width',200)
m2=pd.read_pickle('m2res.pkl')
m1=pd.read_pickle('m1res.pkl')[['symbol','dkey','exchange','liq','lock_c','lock_f','c_thr','f_thr','prev_close','open','high','low','close','volume','grid','gap_sess']]
x=m2.merge(m1,on=['symbol','dkey'],how='inner')
print('merged',len(x))
# ---- A: close-phase
for exn in ['HOSE','HNX']:
  for lname,sel in [('LIQ',x.liq=='>=10bn'),('ALL',x.liq!='zzz')]:
    d=x[sel&(x.exchange==exn)]
    print(f'\n##### {exn} {lname}: sessions {len(d)}; ATC bar (14:45) present {100*(d.atc_vol>0).mean():.1f}%; median ATC share of day vol {100*(d.atc_vol/d.vol).median():.1f}% ; mean {100*(d.atc_vol/d.vol).mean():.1f}%; post-14:45 vol present {100*(d.post_vol>0).mean():.2f}%')
    for side,lock,thr in [('ceil','lock_c','c_thr'),('floor','lock_f','f_thr')]:
        s=d[d[lock]]
        if len(s)==0: continue
        atc_at=(s.atc_close>=s.c_thr-1e-9) if side=='ceil' else (s.atc_close<=s.f_thr+1e-9)
        pre_at=(s.pre_close>=s.c_thr-1e-9) if side=='ceil' else (s.pre_close<=s.f_thr+1e-9)
        has_atc=s.atc_vol>0
        created=has_atc&atc_at&~pre_at     # close at limit only because of ATC
        print(f' {side}: close-at-limit n={len(s)}; ATC print exists {100*has_atc.mean():.1f}%; ATC print at limit {100*atc_at[has_atc].mean():.1f}% of those; pre-ATC last price (<14:30) at limit {100*pre_at.mean():.1f}%; ATC-CREATED (close at limit but last continuous price not) {100*created.mean():.1f}%; no ATC bar {100*(~has_atc).mean():.1f}%; median ATC vol share {100*(s.atc_vol/s.vol).median():.1f}%')
        # detector at CLOSE using daily only vs truth pre_at: given close at limit, P(pre_at)
        pa=s[pre_at]
        print(f'   P(pre-ATC at limit | close at limit)={100*pre_at.mean():.1f}%;  P(ATC print volume > 0 | pre-ATC at limit)={100*(pa.atc_vol>0).mean():.1f}%')
# ---- close at limit & low==high etc not needed. 
# ---- B: venue inference from first bar time
x['pre0915']=x.n_pre0915>0
x['yr']=x.dkey.str[:4]
print('\n== share of sessions with a bar before 09:15 by CURRENT exchange (1m era) ==')
print(x.groupby('exchange').pre0915.mean().round(3))
print(x.groupby('exchange').apply(lambda g: (g.last_m>885).mean()).round(4).rename('bar after 14:45'))
# symbol-quarter classification: nonHOSE if any session in the quarter has bar<09:15 or bar>14:45 (outside HOSE continuous)
x['q']=x.dkey.str[:4]+'Q'+((x.dkey.str[5:7].astype(int)-1)//3+1).astype(str)
x['nonhose_evid']=(x.n_pre0915>0)|(x.last_m>885)
g=x.groupby(['symbol','q']).agg(ex=('exchange','first'),ev=('nonhose_evid','mean'),n=('dkey','size'),maxev=('nonhose_evid','max'))
print(g.groupby('ex').maxev.mean().round(3).rename('share of symbol-quarters with any non-HOSE evidence'))
# movers: symbols whose evidence flips over time
sq=g.reset_index()
sq['nh']=sq.maxev
fl=sq.groupby('symbol').agg(ex=('ex','first'),nq=('q','size'),nh_mean=('nh','mean'))
mixed=fl[(fl.nh_mean>0.05)&(fl.nh_mean<0.95)]
print('symbols with mixed evidence across quarters (possible venue change or noisy evidence):',len(mixed)); print(mixed.groupby('ex').size())
# HOSE-current symbols with nonHOSE evidence in early quarters
hs=sq[(sq.ex=='HOSE')].groupby('symbol').nh.agg(['mean','sum','size'])
print('HOSE-current symbols with >=1 nonHOSE-evidence quarter:',(hs['sum']>0).sum(),'of',len(hs))
ns=sq[(sq.ex.isin(['HNX','UPCOM']))].groupby('symbol').nh.agg(['mean','sum','size'])
print('HNX/UPCOM-current symbols with zero nonHOSE evidence in all quarters:',(ns['sum']==0).sum(),'of',len(ns), ' (thin symbols whose venue is unidentifiable by time)')
x.to_pickle('x_v3.pkl')
