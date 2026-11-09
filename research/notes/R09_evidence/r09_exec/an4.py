import pickle, numpy as np, pandas as pd
recs=pickle.load(open("om_out3.pkl","rb"))['recs']
f=pd.DataFrame([r[1:] for r in recs if r[0]=='first'],columns=['s','t','typ','truth','H3','H4','k','smo','ex','date','sig','rng'])
b=f[(f.typ=='both')&f.truth.isin(['S_first','T_first'])].copy()
b['yr']=pd.to_datetime(b.date).dt.year
ev=pd.read_pickle("ev.pkl"); 
# tercile thresholds from the ambiguous set's sigma are self-selected; use event-sample terciles from vol.py def (1.6%,2.5%?) compute from ambiguous+ref
cal,syms,P=pd.read_pickle("panel.pkl")
V=P['volume'].values; C=np.where(V>0,P['close'].values,np.nan)
rr=np.log(pd.DataFrame(C).ffill(limit=5)).diff(); SIG=rr.rolling(20,min_periods=15).std().values
e1=ev[ev.p1m]; sg=SIG[e1.i.values,e1.j.values]; sg=sg[~np.isnan(sg)]
t1,t2=np.percentile(sg,[33.3,66.7]); print("event-sample sigma20 terciles",round(t1*100,2),round(t2*100,2))
b['vt']=pd.cut(b.sig,[-1,t1,t2,9],labels=['low','mid','high'])
def wil(k,n,z=1.96):
    p=k/n; den=1+z*z/n; c=p+z*z/(2*n); r=z*np.sqrt(p*(1-p)/n+z*z/(4*n*n)); return round((c-r)/den,2),round((c+r)/den,2)
def summ(g):
    n=len(g); s=(g.truth=='S_first').sum(); h4=(g.H4==g.truth.str[0]).sum(); h3=(g.H3==g.truth.str[0]).sum()
    return pd.Series({'n':n,'stopfirst':round(s/n,3),'sf_ci':wil(s,n),'H4':round(h4/n,3),'H4_ci':wil(h4,n),'H3':round(h3/n,3)})
print("POOLED");print(summ(b).to_string())
print("by year");print(b.groupby('yr').apply(summ).to_string())
print("by vol tercile");print(b.groupby('vt',observed=True).apply(summ).to_string())
print("by venue");print(b.groupby('ex').apply(summ).to_string())
print("tight combo 3/5 only, by year:");print(b[(b.s==.03)&(b.t==.05)].groupby('yr').apply(summ).to_string())
print("tight combo 3/5 by vol");print(b[(b.s==.03)&(b.t==.05)].groupby('vt',observed=True).apply(summ).to_string())
# H4 when close==open (tie) -> S assumed ; fraction of ambiguous bars where close ~ open? 
print("H4 miss: truth T_first but H4=S share:",((b.truth=='T_first')&(b.H4=='S')).mean().round(3),"; truth S_first but H4=T:",((b.truth=='S_first')&(b.H4=='T')).mean().round(3))
