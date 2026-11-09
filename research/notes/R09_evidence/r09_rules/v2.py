import pandas as pd, numpy as np
pd.set_option('display.width',220)
o=pd.read_pickle('v1out.pkl')
tr4=pd.read_pickle('tr4.pkl')[['symbol','d','sidx']]
tr4['dkey']=tr4.d.dt.strftime('%Y-%m-%d')
print('== open-at-limit days: what happens afterwards (1m truth) ==')
for k,openk,lock in [('c','open_c','lock_c'),('f','open_f','lock_f')]:
    d=o[(o.side==k)]
    for sel,name in [(d.liq=='>=10bn','LIQ'),(d.liq!='zzz','ALL')]:
        for e in ['HOSE','HNX']:
            x=d[sel&(d.exchange==e)&d[openk]]
            if len(x)<5: print(k,name,e,'n',len(x)); continue
            lh=x[x.lh]; nlh=x[~x.lh]
            ft_cls=x.ftc.value_counts(normalize=True).round(3).to_dict()
            print(f"{k} {name} {e}: open-at-limit n={len(x)}; touched {100*x.touched.mean():.0f}%; pinned-to-close {100*x.pinned.mean():.1f}%; left limit before 10:00-ish(dep<=60min after open) ?; close at limit {100*x[lock].mean():.1f}%; low==high {100*x.lh.mean():.1f}%; pinned|~lh {100*nlh.pinned.mean():.1f}% (n={len(nlh)}); median pin_frac {x.pin_frac.median():.2f}; med volshare at limit {x.volshare_pure.median():.2f}")
# value traded at limit relative to participation order for rigid locks vs day
print('== rigid (P4) locks, liquid, HOSE+HNX: day volume vs normal, value at limit vs 0.1% order ==')
for k in ['c','f']:
    d=o[(o.side==k)&(o.liq=='>=10bn')&o.P4]
    d=d.copy(); d['dayval_over_med20']=d.volume*d.close*1000/d.med20
    print(k,len(d),'median day value / med20 turnover %.2f  p25 %.2f p75 %.2f; median value at limit/(0.1%% med20) %.0f; p10 %.0f'%(d.dayval_over_med20.median(),d.dayval_over_med20.quantile(.25),d.dayval_over_med20.quantile(.75),d.val_at_lim_over_01pct.median(),d.val_at_lim_over_01pct.quantile(.1)))
# UPCoM reference test
r=pd.read_pickle('m1res.pkl'); r=r[r.nbar.notna()&(r.exchange=='UPCOM')].copy()
r=r.merge(tr4,left_on=['symbol','dkey'],right_on=['symbol','dkey'],how='left')
r=r.sort_values(['symbol','dkey']); 
r['vwap']=r.pv/r.vol1m
r['pv_prev']=r.groupby('symbol').vwap.shift(1); r['ps_prev']=r.groupby('symbol').sidx.shift(1)
x=r[(r.sidx==r.ps_prev+1)&r.pv_prev.notna()]
for name,sel in [('ALL',x.liq!='zzz'),('LIQ>=10bn',x.liq=='>=10bn'),('1-10bn',x.liq=='1-10bn')]:
    y=x[sel]
    up_c=(y.hi1m>y.prev_close*1.15+1e-6).mean(); up_v=(y.hi1m>y.pv_prev*1.15+1e-6).mean()
    dn_c=(y.lo1m<y.prev_close*0.85-1e-6).mean(); dn_v=(y.lo1m<y.pv_prev*0.85-1e-6).mean()
    print(f'UPCOM {name} n={len(y)}: high>1.15*prev_close {100*up_c:.2f}%  high>1.15*prevVWAP(1m) {100*up_v:.2f}%  | low<0.85*prev_close {100*dn_c:.2f}% low<0.85*prevVWAP {100*dn_v:.2f}%; median |prev_close/prevVWAP-1| {100*np.median(np.abs(y.prev_close/y.pv_prev-1)):.2f}%  p90 {100*np.quantile(np.abs(y.prev_close/y.pv_prev-1),.9):.2f}%')
# check HNX/UPCOM duplicate-stat suspicion in (d)
tr=pd.read_pickle('tr4.pkl')
D=tr[(tr.liq=='>=10bn')&(tr.close_v<10000)&tr.grid]
for e,gp in D.groupby('exchange'):
    print(e,len(gp),gp.close_v.median(),gp.symbol.nunique())
