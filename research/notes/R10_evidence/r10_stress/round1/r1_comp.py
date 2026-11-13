import sys; sys.path.insert(0,'..')
from common import *
out=[]
def log(*a):
    s=' '.join(str(x) for x in a); print(s); out.append(s)
h=10
SEC=pd.read_pickle('../sector_liq.pkl')['EW']
icb=sy.icb_code_lv2.reindex(syms)
cum=(1+SEC).cumprod(); sec10=cum.shift(-h)/cum-1
stk10=(Cf.shift(-h)/Cf-1).where(sample)
ti,si=np.where(stk10.notna().values)
S10=stk10.values[ti,si]
SEC10=np.array([sec10[icb[syms[s]]].values[t] if icb[syms[s]] in sec10.columns else np.nan for t,s in zip(ti,si)])
M10=sec10['MKT'].values[ti]
ok=~np.isnan(S10)&~np.isnan(SEC10)&~np.isnan(M10)
ti,si,S10,SEC10,M10=ti[ok],si[ok],S10[ok],SEC10[ok],M10[ok]
G=SEC10-M10; E=S10-SEC10; dates=cal[ti]
log('terminal 10-session stock return vs composed stress built from component quantiles at level p (EW liquid market M, sector minus market G, stock minus sector E; beta=1)')
log('exceedance = share of stock-dates whose 10-session terminal loss exceeds the composed shock')
def comp(mask,label):
    log(f'\n--- {label} n={mask.sum()} (stock own q1={np.quantile(S10[mask],.01)*100:.1f}%)')
    for p in (.05,.10,.15,.20):
        qM,qG,qE=[-np.quantile(x[mask],p) for x in (M10,G,E)]
        qM,qG,qE=-qM,-qG,-qE   # negative quantiles back to positive loss magnitudes
        # losses as positive magnitudes
        M_,G_,E_=abs(np.quantile(M10[mask],p)),abs(np.quantile(G[mask],p)),abs(np.quantile(E[mask],p))
        cands={'additive M+G+E':M_+G_+E_,'multiplicative':1-(1-M_)*(1-G_)*(1-E_),'M+sqrt(G2+E2)':M_+np.sqrt(G_**2+E_**2),'sqrt(M2+G2+E2)':np.sqrt(M_**2+G_**2+E_**2),'max(M, M+G)  [conc: max]':max(M_,M_+G_),'max(M+G, chain)':max(M_+G_,.1956)}
        loss=-S10[mask]
        log(f' p={p:.2f}: '+' | '.join(f'{k}: {v*100:5.1f}% exc {np.mean(loss>v)*100:5.2f}%' for k,v in cands.items()))
comp(np.ones(len(S10),bool),'all')
for pn in ['2022 Q2-Q4','2023-2026 calm','covid(2020-01..06)']:
    a,b=periods[pn]; comp((dates>=a)&(dates<=b),pn)
open('r1_comp_out.txt','w',encoding='utf-8').write('\n'.join(out))
