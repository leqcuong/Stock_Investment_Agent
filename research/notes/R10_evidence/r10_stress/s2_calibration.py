from common import *
out=[]
def log(*a):
    s=' '.join(str(x) for x in a); print(s); out.append(s)
N=len(cal); h=10
Lf=L.where(L.notna(),Cf)
lr=np.log(C/C.shift(1)).where(consec)
sig=lr.rolling(20,min_periods=15).std()
cmin=pd.DataFrame(np.nan,index=cal,columns=syms); lmin=cmin.copy()
fwdC=[Cf.shift(-j) for j in range(1,h+1)]; fwdL=[Lf.shift(-j) for j in range(1,h+1)]
cm=np.minimum.reduce([x.values for x in fwdC]); lm=np.minimum.reduce([x.values for x in fwdL])
base=Cf.values
cmin=pd.DataFrame(cm/base-1,index=cal,columns=syms); lmin=pd.DataFrame(lm/base-1,index=cal,columns=syms)
term=pd.DataFrame(fwdC[-1].values/base-1,index=cal,columns=syms)
ok=(sample&term.notna()&sig.notna()).values&(np.arange(N)<N-h)[:,None]
levels={'-7% (k=1 HOSE)':-.07,'-13.5% (0.93^2)':1-.93**2,'-19.6% (0.93^3)':1-.93**3,'-20% (handoff flat)':-.20,'-30.4% (0.93^5)':1-.93**5}
levels={k:(-abs(v)) for k,v in levels.items()}
def exc(m,x): return float((m<=x).mean())
log(f'Entry sample: liquid HOSE (adj-turnover med20>=10bn proxy, venue by band-fit), entry at close t, horizon {h} sessions; entries per period below')
hdr=['period','n_entries','n_names']
for pn in periods:
    m=ok&pmask(pn)[:,None]
    n=int(m.sum());
    if n==0: continue
    nn=int(m.any(axis=0).sum())
    log(f'\n--- {pn}: n={n}, names={nn}')
    for meas,df in (('close-path min',cmin),('intraday-low min',lmin),('terminal close',term)):
        v=df.values[m]
        row=' | '.join(f'P(loss>={abs(x)*100:.1f}%)={exc(v,x)*100:.2f}%' for x in levels.values())
        log(f'  {meas:17s}: {row} | q1={np.quantile(v,.01)*100:.1f}% q5={np.quantile(v,.05)*100:.1f}% min={v.min()*100:.1f}%')
# regime: exceedance for fixed -13.5/-19.6 by sigma tercile (calm vs all)
log('\n--- exceedance by trailing sigma20 bucket (close-path min, all periods) and the standardised z=cmin/(sigma*sqrt(10))')
m=ok; sv=sig.values[m]; cv=cmin.values[m]
qs=np.quantile(sv,[1/3,2/3])
for nm,mm in (('low',sv<=qs[0]),('mid',(sv>qs[0])&(sv<=qs[1])),('high',sv>qs[1])):
    v=cv[mm]; log(f'  sigma {nm}: n={mm.sum()} med sigma={np.median(sv[mm])*100:.2f}%  P(>=13.5%)={exc(v,-.1351)*100:.2f}% P(>=19.6%)={exc(v,-.1956)*100:.2f}%  q1={np.quantile(v,.01)*100:.1f}% q5={np.quantile(v,.05)*100:.1f}%')
z=cv/(sv*np.sqrt(h))
for pn in periods:
    mp=pmask(pn)[:,None]&ok
    zz=(cmin.values[mp]/(sig.values[mp]*np.sqrt(h)))
    if len(zz): log(f'  z-multiple [{pn}]: q5={np.quantile(zz,.05):.2f} q1={np.quantile(zz,.01):.2f} q0.5={np.quantile(zz,.005):.2f}  (multiples of sigma20*sqrt(10) to cover)')
# vol-scaled stress s = m*sigma*sqrt(10): coverage when m in (2.33, 3, 4, 5)
log('\n--- coverage of a vol-scaled stress  s = m*sigma20*sqrt(10)  (P(loss path exceeds s)), by period')
for pn in ['all','2022 Q2-Q4','covid(2020-01..06)','2023-2026 calm']:
    mp=pmask(pn)[:,None]&ok; sv_=sig.values[mp]; cv_=cmin.values[mp]
    log('  '+pn+': '+' | '.join(f'm={mm_}: exc={float((cv_<=-mm_*sv_*np.sqrt(h)).mean())*100:.2f}% (mean s={np.mean(mm_*sv_*np.sqrt(h))*100:.1f}%)' for mm_ in (2.33,3,4,5)))
# max(band chain k=3 ,m*sigma) combos
log('\n--- coverage of combined s = max(19.6%, m*sigma*sqrt10) and of s=max(13.5%, ...)')
for base_s in (.1351,.1956):
    for pn in ['all','2022 Q2-Q4','2023-2026 calm']:
        mp=pmask(pn)[:,None]&ok; sv_=sig.values[mp]; cv_=cmin.values[mp]
        log(f'  base {base_s*100:.1f}% [{pn}]: '+' | '.join(f'm={mm_}: exc={float((cv_<=-np.maximum(base_s,mm_*sv_*np.sqrt(h))).mean())*100:.3f}%' for mm_ in (3,4,5)))
# ---------------- floor-chain events
log('\n\n===== First floor-close events (liquid HOSE) -> first unlocked open')
tol=.003; band=.07
fc=((ret<=-band+tol)&consec)
prevfc=fc.shift(1,fill_value=False)
first=fc&(~prevfc)&sample
Ov=O.values; Cv=C.values; Hv=H.values; Lv=L.values
rows=[]
ti,si=np.where(first.values)
for t,s in zip(ti,si):
    Ppre=Cv[t-1,s]   # consec guarantees row at t-1
    Pfc=Cv[t,s]; rigid=(Ov[t,s]==Hv[t,s]==Lv[t,s]==Cv[t,s])
    ref=Cv[t,s]; k=0; j=t+1; res=None
    while j<N and k<40:
        if np.isnan(Cv[j,s]) or not (V.values[j,s]>0):
            k+=1; j+=1; continue            # no-trade session counts as blocked (reference unchanged)
        flo=ref*(1-band)
        if Ov[j,s]>flo*(1+tol):
            res=(Ov[j,s]/Ppre-1,Ov[j,s]/Pfc-1,k,Lv[j,s]/Ppre-1); break
        k+=1; ref=Cv[j,s]; j+=1
    rows.append((cal[t],syms[s],rigid,)+(res if res else (np.nan,)*4))
ev=pd.DataFrame(rows,columns=['d','sym','rigid','dd_pre','dd_fc','k','low_pre'])
ev['yr']=ev.d.dt.year
def summ(e,name):
    e=e.dropna(subset=['dd_pre']); d=e.dd_pre
    if len(d)==0: log(name,'n=0'); return
    log(f' {name}: n={len(e)} (of {0}) mean dd_pre(open_exit vs pre-floor close)={d.mean()*100:.1f}% med={d.median()*100:.1f}% p5={d.quantile(.05)*100:.1f}% p1={d.quantile(.01)*100:.1f}% min={d.min()*100:.1f}% | worse than -13.5%: {(d<-.1351).mean()*100:.1f}% worse than -19.6%: {(d<-.1956).mean()*100:.1f}% | k extra blocked: P(k>=1)={(e.k>=1).mean()*100:.1f}% P(>=2)={(e.k>=2).mean()*100:.1f}% P(>=3)={(e.k>=3).mean()*100:.1f}% max={e.k.max():.0f} | vs floor close: mean {e.dd_fc.mean()*100:.1f}% p5 {e.dd_fc.quantile(.05)*100:.1f}%')
log(f'n first-floor-close events total={len(ev)}, unresolved(no unlock within 40 / data end)={ev.dd_pre.isna().sum()}')
summ(ev,'ALL liquid HOSE first floor closes')
summ(ev[ev.rigid],'one-price (O=H=L=C) first floor closes')
summ(ev[~ev.rigid],'non one-price')
for pn in ['covid(2020-01..06)','2021','2022 Q2-Q4','2023-2026 calm']:
    a,b=periods[pn]; summ(ev[(ev.d>=a)&(ev.d<=b)],pn)
log(' by year n:',ev.groupby('yr').size().to_dict())
ev.to_pickle('floor_events.pkl')
open('s2_out.txt','w',encoding='utf-8').write('\n'.join(out))
