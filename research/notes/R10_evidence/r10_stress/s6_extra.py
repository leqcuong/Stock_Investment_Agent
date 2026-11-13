from common import *
out=[]
def log(*a):
    s=' '.join(str(x) for x in a); print(s); out.append(s)
N=len(cal); h=10
Lf=L.where(L.notna(),Cf)
lr=np.log(C/C.shift(1)).where(consec); sig=lr.rolling(20,min_periods=15).std()
cm=np.minimum.reduce([Cf.shift(-j).values for j in range(1,h+1)]); cmin=pd.DataFrame(cm/Cf.values-1,index=cal,columns=syms)
log('=== chain table'); 
for ex,b in (('HOSE',.07),('HNX',.10),('UPCoM',.15)):
    log(ex,' '.join(f'k={k}: {1-(1-b)**k:.4f}' for k in (1,2,3,5)))
# candidate formulas coverage by regime on liquid HOSE
okb=(sample&cmin.notna()&sig.notna()).values&(np.arange(N)<N-h)[:,None]
log('\n=== candidate per-position stress ratio s; exceedance = P(10-session close-path loss > s) for liquid HOSE')
cands={'flat 20% (handoff)':lambda sg:np.full_like(sg,.20),'chain k=3 19.56%':lambda sg:np.full_like(sg,.1956),
 'max(19.56%,3sig*sqrt10)':lambda sg:np.maximum(.1956,3*sg*np.sqrt(h)),'max(19.56%,4sig*sqrt10)':lambda sg:np.maximum(.1956,4*sg*np.sqrt(h)),'max(19.56%,5sig*sqrt10)':lambda sg:np.maximum(.1956,5*sg*np.sqrt(h)),
 '4sig*sqrt10 only':lambda sg:4*sg*np.sqrt(h)}
pn_list=['all','2020-03 only','covid(2020-01..06)','2021','2022 Q2-Q4','2023-2026 calm']
log(' formula | '+' | '.join(pn_list)+' | mean s (all)')
for nm,f in cands.items():
    row=[]
    for pn in pn_list:
        m=okb&pmask(pn)[:,None]; sg=sig.values[m]; c=cmin.values[m]
        row.append(f'{(c<=-f(sg)).mean()*100:5.2f}%')
    m=okb; sg=sig.values[m]
    log(f' {nm:26s} | '+' | '.join(row)+f' | {f(sg).mean()*100:.1f}%')
# who is worst-hit when formula fails? sigma distribution
# HNX proxy
log('\n=== HNX proxy (current-exchange HNX, band-fit clean from last contradiction... venue risk) adj-turnover gates')
for gate in (3e9,1e9):
    hn=((exch=='HNX')).reindex(syms).values
    hn_s=(traded&(med20>=gate)).values&hn[None,:]
    okh=hn_s&cmin.notna().values&sig.notna().values&(np.arange(N)<N-h)[:,None]
    for pn in ['all','2022 Q2-Q4','2023-2026 calm']:
        m=okh&pmask(pn)[:,None]
        if m.sum()<100: continue
        c=cmin.values[m]
        log(f' HNX gate {gate/1e9:.0f}bn {pn}: n={m.sum()} names={int(m.any(axis=0).sum())} P(loss>=19.0% k=2)={(c<=-.19).mean()*100:.2f}% P(>=27.1% k=3)={(c<=-.271).mean()*100:.2f}% P(>=13.5%)={(c<=-.135).mean()*100:.2f}% q1={np.quantile(c,.01)*100:.1f}%')
open('s6_out.txt','w',encoding='utf-8').write('\n'.join(out))
