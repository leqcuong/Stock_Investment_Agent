import pickle, numpy as np, pandas as pd
d=pickle.load(open("om_out.pkl","rb")); recs=d['recs']
# entry-day & allbars
rows=[]
for r in recs:
    if r[0] in('entryday','allbars'): rows.append(r)
x=pd.DataFrame(rows,columns=['kind','s','t','n','hitS','hitT','both'])
x=x.groupby(['kind','s','t'])[['n','hitS','hitT','both']].sum().reset_index()
x['pS']=x.hitS/x.n; x['pT']=x.hitT/x.n; x['p_both']=x['both']/x.n
print(x.round(5).to_string())
# first-event distribution
f=pd.DataFrame([r[1:] for r in recs if r[0]=='first'],columns=['s','t','typ','truth','H3','H4','k','samemin_open','ex'])
nn=pd.DataFrame([r[1:] for r in recs if r[0]=='first_none'],columns=['s','t','none']).groupby(['s','t']).none.sum()
N_ev=x[(x.kind=='entryday')].n.iloc[0]
print("N events",N_ev)
out=[]
for (s,t),g in f.groupby(['s','t']):
    vc=g.typ.value_counts()
    b=g[g.typ=='both']; tr=b.truth.value_counts()
    res=b[b.truth.isin(['S_first','T_first'])]
    row=dict(s=s,t=t,none=int(nn[(s,t)]),S=vc.get('S',0),T=vc.get('T',0),gapS=vc.get('gapS',0),gapT=vc.get('gapT',0),both=len(b),
      S_first=tr.get('S_first',0),T_first=tr.get('T_first',0),same_min=tr.get('same_min',0),miss1m=tr.get('1m_missing',0)+tr.get('no_1m_day',0))
    row['stopfirst_agree_of_resolved']=(res.truth=='S_first').mean() if len(res) else np.nan
    row['H3_agree']=((res.H3+'_first').str.replace('_first','')==res.truth.str[0]).mean() if len(res) else np.nan
    row['H4_agree']=((res.H4)==res.truth.str[0]).mean() if len(res) else np.nan
    row['both_share_of_events']=len(b)/N_ev
    out.append(row)
o=pd.DataFrame(out); print(o.round(4).to_string())
print("samemin where first bar (09:15):",f[(f.typ=='both')&(f.truth=='same_min')].samemin_open.mean())
# by exchange pooled
b=f[f.typ=='both']
print(b.groupby('ex').truth.value_counts().unstack().fillna(0))
print("which day k of ambiguous (pooled) q:", b.k.value_counts().sort_index().to_dict())
# pooled over all 9 combos
res=b[b.truth.isin(['S_first','T_first'])]
print("pooled resolved",len(res),"S first share",(res.truth=='S_first').mean(),"H3",(res.H3==res.truth.str[0]).mean(),"H4",(res.H4==res.truth.str[0]).mean(), "T-first rule agreement",(res.truth=='T_first').mean())
print(b.truth.value_counts(normalize=True))
