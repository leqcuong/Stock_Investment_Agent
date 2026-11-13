"""Sector EW indices restricted to liquid names (adj turnover med20>=10bn VND, any venue) + turnover-weighted variant. Worst h-session windows by period."""
from common import *
names={'0500':'Oil&gas','1300':'Chemicals','1700':'Basic resources','2300':'Constr&mat','2700':'Industrial','3300':'Autos','3500':'Food&bev','3700':'Pers&household','4500':'Health','5300':'Retail','5500':'Media','5700':'Travel&leis','7500':'Utilities','8300':'Banks','8500':'Insurance','8600':'Real estate','8700':'Fin.services/securities','9500':'Technology'}
out=[]
def log(*a):
    s=' '.join(str(x) for x in a); print(s); out.append(s)
icb=sy.icb_code_lv2.reindex(syms)
R=ret.where(consec&traded&(med20>=1e10)).clip(-0.2,0.2)
Wt=med20.where(R.notna())
res={}
for tag,mode in (('EW',0),('TW(adj-turnover wt)',1)):
    SEC={}
    for g in names:
        cols=[s for s in syms if icb[s]==g]
        r=R[cols]
        if mode==0: SEC[g]=r.mean(axis=1)
        else:
            w=Wt[cols]; SEC[g]=(r*w).sum(axis=1)/w.where(r.notna()).sum(axis=1)
    SEC=pd.DataFrame(SEC); n=R.notna().groupby(icb,axis=1).sum() if False else None
    SEC['MKT']=R.mean(axis=1) if mode==0 else (R*Wt).sum(axis=1)/Wt.where(R.notna()).sum(axis=1)
    SEC=SEC.fillna(0); cum=(1+SEC).cumprod(); res[tag]=SEC
    log(f'\n##### {tag}: liquid names only (med20 adj turnover>=10bn). Worst h-session return per sector; (date), over ALL / 2022Q2-Q4 / 2023-26')
    rows=[]
    for g in list(names)+['MKT']:
        row={'code':g,'name':names.get(g,'MKT'),'nmed':int(R[[s for s in syms if icb[s]==g]].notna().sum(axis=1).median()) if g!='MKT' else int(R.notna().sum(axis=1).median())}
        for h in (5,10,20):
            r=(cum[g]/cum[g].shift(h)-1).dropna()
            row[f'min{h}']=round(r.min(),3)
            row[f'q1_{h}']=round(r.quantile(.01),3)
            row[f'22_{h}']=round(r[pmask('2022 Q2-Q4')[cal.get_indexer(r.index)]].min(),3)
            row[f'23_{h}']=round(r[pmask('2023-2026 calm')[cal.get_indexer(r.index)]].min(),3)
        rows.append(row)
    log(pd.DataFrame(rows).set_index('code').to_string())
    if mode==0:
        for g in ['8600','8700','8300','MKT']:
            c2=cum[g]['2022-01-01':'2022-12-31']; pk=c2.idxmax(); tr=c2[pk:].idxmin()
            log(f' {g}: 2022 peak {pk.date()} -> trough {tr.date()} = {c2[tr]/c2[pk]-1:.3f}')
open('s1b_out.txt','w',encoding='utf-8').write('\n'.join(out))
pd.to_pickle(res,'sector_liq.pkl')
