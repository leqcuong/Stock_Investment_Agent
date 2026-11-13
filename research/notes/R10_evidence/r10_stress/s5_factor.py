from common import *
out=[]
def log(*a):
    s=' '.join(str(x) for x in a); print(s); out.append(s)
h=10
SEC=pd.read_pickle('sector_liq.pkl')['EW']
icb=sy.icb_code_lv2.reindex(syms)
vn=P['idx_close']['VNINDEX']
cum=(1+SEC).cumprod()
sec10=(cum/cum.shift(-h)**-1-1) if False else (cum.shift(-h)/cum-1)
idx10=vn.shift(-h)/vn-1
stk10=(Cf.shift(-h)/Cf-1).where(sample)
mk=sec10['MKT']
# build arrays
ti,si=np.where(stk10.notna().values)
S10=stk10.values[ti,si]
I10=idx10.values[ti]
SEC10=np.array([sec10[icb[syms[s]]].values[t] if icb[syms[s]] in sec10.columns else np.nan for t,s in zip(ti,si)])
M10=mk.values[ti]
ok=~np.isnan(S10)&~np.isnan(I10)&~np.isnan(SEC10)
ti,si,S10,I10,SEC10,M10=ti[ok],si[ok],S10[ok],I10[ok],SEC10[ok],M10[ok]
G=SEC10-M10          # sector relative to EW liquid market
E_=S10-SEC10         # idio vs own sector EW (includes own weight in sector -> slight understatement for small sectors)
Mk=M10-I10           # EW market vs cap-weighted VNINDEX (basis)
dates=cal[ti]
def qs(a,ps=(.01,.05)): return ' '.join(f'q{int(p*100)}={np.quantile(a,p)*100:6.1f}%' for p in ps)
def block(mask,label):
    log(f'\n--- {label}: n={mask.sum()}')
    log("  stock 10d:     ",qs(S10[mask])); log("  VNINDEX 10d (cap-wtd):",qs(I10[mask])); log("  EW liquid mkt 10d:",qs(M10[mask]))
    log('  sector - EWmkt:',qs(G[mask])); log('  stock - sector:',qs(E_[mask]))
    for p in (.05,.01):
        qM=np.quantile(M10[mask],p); qB=0.0; qG=np.quantile(G[mask],p); qE=np.quantile(E_[mask],p)
        add=qM+qB+qG+qE; quad=qM+qB+ -np.sqrt(qG**2+qE**2)
        qS=np.quantile(S10[mask],p)
        # empirical coverage of additive stress built from component quantiles at level p
        cov=(S10[mask]>=add).mean(); covq=(S10[mask]>=quad).mean()
        log(f'  p={p:.2f}: components M={qM*100:.1f} basis={qB*100:.1f} G={qG*100:.1f} E={qE*100:.1f} | additive sum={add*100:.1f}% -> realised exceedance {(1-cov)*100:.2f}% | M + sqrt(G^2+E^2) ={quad*100:.1f}% -> exceedance {(1-covq)*100:.2f}% | stock own q{int(p*100)}={qS*100:.1f}%')
block(np.ones(len(S10),bool),'all')
for pn in ['2022 Q2-Q4','covid(2020-01..06)','2023-2026 calm']:
    a,b=periods[pn]; block((dates>=a)&(dates<=b),pn)
open('s5_out.txt','w',encoding='utf-8').write('\n'.join(out))
