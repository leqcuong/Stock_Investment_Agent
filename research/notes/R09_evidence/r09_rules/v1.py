import pandas as pd, numpy as np
pd.set_option('display.width',220); pd.set_option('display.max_columns',60)
r=pd.read_pickle('m1res.pkl')
print(r.shape, r.nbar.notna().mean())
r=r[r.nbar.notna()].copy()   # sessions with 1m bars
r['end']=np.where(r.exchange=='UPCOM',270,255)
tr4=pd.read_pickle('tr4.pkl')[['symbol','d','open_c','open_f','lh','high_c','low_f','sidx']]
tr4['dkey']=tr4.d.dt.strftime('%Y-%m-%d')
r=r.merge(tr4[['symbol','dkey','open_c','open_f','lh','high_c','low_f']],on=['symbol','dkey'],how='left')
def cls(ft):
    return pd.cut(ft,[-1,15,150,240,300],labels=['ATO','AM','PM','ATC'])
out=[]
for k,lock,ft,dep,volfull,voltouch,nfull,openk in [('c','lock_c','ft_c','dep_c','volfull_c','voltouch_c','nfull_c','open_c'),('f','lock_f','ft_f','dep_f','volfull_f','voltouch_f','nfull_f','open_f')]:
    d=r.copy()
    d['touched']=d[ft].notna()
    d['pinned']=d.touched&d[dep].isna()
    endp=d[dep].fillna(d.end)
    d['pin_frac']=((endp-d[ft])/d.end).where(d.touched)
    d['ftc']=cls(d[ft])
    d['hard']=d.touched&d.pinned&(d[ft]<=150)&(d.pin_frac>=0.5)
    d['volshare_pure']=d[volfull]/d.vol1m
    d['volshare_touch']=d[voltouch]/d.vol1m
    d['val_at_lim_over_01pct']=(d[volfull].fillna(0)*np.where(k=='c',d.c_thr,d.f_thr)*1000)/(0.001*d.med20)
    d['P1']=d[lock]; d['P2']=d[lock]&d.lh; d['P3']=d[lock]&d[openk]; d['P4']=d[lock]&d.lh&d[openk]
    d['side']=k
    out.append(d)
    for sel,name in [(d.liq=='>=10bn','LIQ>=10bn'),(d.liq!='zzz','ALL')]:
      for e in ['HOSE','HNX','UPCOM']:
        x=d[sel&(d.exchange==e)]
        P1=x[x.P1]
        print(f"\n== side={k} {name} {e}: sessions with 1m={len(x)}, daily-flag close-at-limit={len(P1)} ==")
        if len(P1)==0: continue
        print(' touched in 1m | P1:',round(100*P1.touched.mean(),1),'% ; first-touch class dist (of P1 touched):',(P1.ftc.value_counts(normalize=True)*100).round(1).to_dict())
        print(' P1 pinned-to-close after touch:',round(100*P1.pinned.mean(),1),'%  HARD(touch<=11:30,never left,>=50% session):',round(100*P1.hard.mean(),1),'%  => precision(P1->HARD)')
        print(' P1 median pin_frac %.2f; median vol share traded AT limit (pure bars) %.2f; touching bars %.2f; median value-at-limit / (0.1%% of med20) = %.1f'%(P1.pin_frac.median(),P1.volshare_pure.median(),P1.volshare_touch.median(),P1.val_at_lim_over_01pct.median() if P1.val_at_lim_over_01pct.notna().any() else np.nan))
        H=x[x.hard]
        print(' HARD n=%d; recall P1=%.1f%% P2=%.1f%% P3=%.1f%% P4=%.1f%%'%(len(H),100*H.P1.mean(),100*H.P2.mean(),100*H.P3.mean(),100*H.P4.mean()))
        for p in ['P2','P3','P4']:
            Pp=x[x[p]]
            if len(Pp): print('   %s n=%d precision->HARD %.1f%%, pinned %.1f%%, median vol share at limit %.2f'%(p,len(Pp),100*Pp.hard.mean(),100*Pp.pinned.mean(),Pp.volshare_pure.median()))
        # false negatives: touch&pinned but not P1
        fn=x[x.touched&x.pinned&~x.P1]
        print(' touched&pinned-to-close but daily close NOT at limit (rule FN):',len(fn),'of',int((x.touched&x.pinned).sum()))
        # P1 where touched False (rule FP w/ tolerance)
        print(' P1 with NO 1m bar touching threshold (tolerance FP):',int((~P1.touched).sum()),'of',len(P1))
        # strict vs tolerant (grid) subset
        gg=P1[P1.grid&(P1.gap_sess==1)]
        print(' grid-verified P1 n=%d: touched %.1f%%, pinned %.1f%%, HARD %.1f%%; non-grid P1 n=%d: touched %.1f%%, pinned %.1f%%, HARD %.1f%%'%(len(gg),100*gg.touched.mean(),100*gg.pinned.mean(),100*gg.hard.mean(),len(P1)-len(gg),100*P1[~(P1.grid&(P1.gap_sess==1))].touched.mean(),100*P1[~(P1.grid&(P1.gap_sess==1))].pinned.mean(),100*P1[~(P1.grid&(P1.gap_sess==1))].hard.mean()))
pd.concat(out).to_pickle('v1out.pkl')
