import pandas as pd, numpy as np
pd.set_option('display.width',200)
tr=pd.read_pickle('tr4.pkl')
tr=tr[tr.exchange.isin(['HOSE','HNX','UPCOM','DELISTED'])&(tr.gap_sess==1)].copy()
tr['r']=tr.close/tr.prev_close-1; ar=tr.r.abs()
tr['q']=tr.d.dt.year.astype(str)+'Q'+tr.d.dt.quarter.astype(str)
# band-fit classes per symbol-quarter, tolerance 0.25pp above band (rounding / CA noise)
tr['o7']=(ar>0.0725)&(ar<=0.1025); tr['o10']=(ar>0.1025)&(ar<=0.1525)
g=tr.groupby(['symbol','q']).agg(n=('r','size'),n7=('o7','sum'),n10=('o10','sum'),maxar=('r',lambda s:s.abs().max()),
     at7=('r',lambda s:((s.abs()>0.0640)&(s.abs()<=0.0705)).sum()),cur=('exchange','first')).reset_index()
def cls(r):
    if r.n10>=1: return 'UPCOM'
    if r.n7>=1: return 'HNX_or_UPCOM'
    if r.at7>=2: return 'HOSE'        # clusters at the 7% band edge, nothing beyond
    return 'UNKNOWN'
g['band']=g.apply(cls,axis=1)
# truth from 1m era
x=pd.read_pickle('x_v3.pkl')
t=x.groupby(['symbol','q']).nonhose_evid.max().reset_index().rename(columns={'nonhose_evid':'nonhose'})
tq=x.groupby(['symbol','q']).exchange.first().reset_index()
gg=g.merge(t,on=['symbol','q'])
gg=gg[gg.cur.isin(['HOSE','HNX','UPCOM'])]
# truth label: nonhose evidence => non-HOSE; no evidence and current=HOSE => HOSE; else unknown truth
gg['truth']=np.where(gg.nonhose,'NONHOSE',np.where(gg.cur=='HOSE','HOSE','?'))
k=gg[gg.truth!='?']
print('symbol-quarters with truth',len(k))
print(pd.crosstab(k.truth,k.band))
cov=(k.band!='UNKNOWN').mean(); 
ok=((k.band=='HOSE')&(k.truth=='HOSE'))|((k.band.isin(['HNX_or_UPCOM','UPCOM']))&(k.truth=='NONHOSE'))
print('coverage (non-UNKNOWN) %.1f%%, accuracy among covered %.2f%%'%(100*cov,100*ok.sum()/(k.band!='UNKNOWN').sum()))
for e in ['HOSE','HNX','UPCOM']:
    kk=k[k.cur==e]; print(e,'n',len(kk),'coverage %.1f%%'%(100*(kk.band!='UNKNOWN').mean()))
# movers: HOSE-current symbols with nonHOSE evidence: print first/last quarter
mv=gg[(gg.cur=='HOSE')&gg.nonhose].groupby('symbol').q.agg(['min','max','size'])
print('HOSE-current symbols with nonHOSE 1m evidence:',len(mv)); print(mv.head(30).to_string())
# what share of liquid-gate name-sessions by current exchange label vs 'band-ambiguous' in full history
full=g.copy()
print('FULL-history symbol-quarters by band class and current exchange'); print(pd.crosstab(full.cur,full.band))
# liquid name-session counts by exchange and year
L=pd.read_pickle('tr4.pkl'); L=L[L.liq=='>=10bn']; L['yr']=L.d.dt.year
print(pd.crosstab(L.yr,L.exchange,normalize='index').round(3)); print(pd.crosstab(L.yr,L.exchange))
