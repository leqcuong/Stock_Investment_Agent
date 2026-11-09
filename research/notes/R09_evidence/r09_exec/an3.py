import pickle, numpy as np, pandas as pd
d=pickle.load(open("om_out2.pkl","rb")); recs=d['recs']
def wil(k,n,z=1.96):
    if n==0: return (np.nan,np.nan)
    p=k/n; den=1+z*z/n; c=p+z*z/(2*n); r=z*np.sqrt(p*(1-p)/n+z*z/(4*n*n)); return ((c-r)/den,(c+r)/den)
f=pd.DataFrame([r[1:] for r in recs if r[0]=='first'],columns=['s','t','typ','truth','H3','H4','k','samemin_open','ex'])
b=f[f.typ=='both']
print("both with 1m-day available vs not:",b.truth.value_counts().to_dict())
b1=b[b.truth!='no_1m_day']
print("--- per combo (1m-available only)")
for (s,t),g in b1.groupby(['s','t']):
    r=g[g.truth.isin(['S_first','T_first'])]; nS=(r.truth=='S_first').sum()
    print(f"s={s} t={t} ambiguous-by-daily={len(g)} S_first={nS} T_first={len(r)-nS} same_min={(g.truth=='same_min').sum()} level_not_in_1m={(g.truth=='1m_missing').sum()} | stop-first agrees {nS/len(r):.3f} CI{tuple(round(x,3) for x in wil(nS,len(r)))} | H4 closedir agrees {(r.H4==r.truth.str[0]).mean():.3f} | H3 open-prox {(r.H3==r.truth.str[0]).mean():.3f}")
r=b1[b1.truth.isin(['S_first','T_first'])]
print("POOLED resolved n",len(r),"S_first",(r.truth=='S_first').mean().round(3),"CI",tuple(round(x,3) for x in wil((r.truth=='S_first').sum(),len(r))),"H4",(r.H4==r.truth.str[0]).mean().round(3),"H3",(r.H3==r.truth.str[0]).mean().round(3))
print("pooled shares among b1 (n=%d):"%len(b1),(b1.truth.value_counts(normalize=True)).round(3).to_dict())
# H4 refined: by ambiguity combos with s<=t (symmetric-ish tight)
s=pd.DataFrame(d['stp'])
print("\nSTOP exit overshoot (first stop-event day; stop-only view)")
for (ss,k),g in s.groupby(['s','kind']):
    print(f"s={ss} {k}: n={len(g)} share={len(g)/len(s[s.s==ss]):.3f} median {g.over.median()*100:.2f}% p75 {g.over.quantile(.75)*100:.2f}% p90 {g.over.quantile(.9)*100:.2f}% p99 {g.over.quantile(.99)*100:.2f}% | close-based shortfall median {g.close_over.median()*100:.2f}% ")
# event totals / first-event shares
nn=pd.DataFrame([r[1:] for r in recs if r[0]=='first_none'],columns=['s','t','none']).groupby(['s','t']).none.sum()
print(nn)
