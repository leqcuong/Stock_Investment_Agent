import pandas as pd, numpy as np
df=pd.read_pickle("daily.pkl").sort_values(["symbol","d"]); sy=pd.read_pickle("sym.pkl").set_index("symbol")
dl=[s for s in sy[sy.exchange=="DELISTED"].index if s in set(df.symbol)]
df["tv"]=df.close*df.volume*1000
out=[]
for s in dl:
    g=df[df.symbol==s]; t=g[g.volume>0]
    if len(t)<20: out.append((s,len(t),False,np.nan,np.nan,t.d.max() if len(t) else None)); continue
    tv20=g.tv.rolling(20,min_periods=15).median()
    ever=(tv20>=1e10).any()
    mx=t.close.iloc[-250:].max(); out.append((s,len(t),ever,t.close.iloc[-1]/mx,t.close.iloc[-1],t.d.max()))
o=pd.DataFrame(out,columns=["s","ntr","ever_gate","term_ratio","lastc","lasttrade"])
print("priced delisted",len(o),"; ever pass adjusted 20-session gate (>=10bn):",int(o.ever_gate.sum()),f"({o.ever_gate.mean():.1%})")
print("terminal ratio (last traded close / trailing-250 high): all n=%d median %.2f; <0.10: %.2f; <0.25: %.2f"%(o.term_ratio.notna().sum(),o.term_ratio.median(),(o.term_ratio<0.10).mean(),(o.term_ratio<0.25).mean()))
gt=o[o.ever_gate]
print("gate-passing delisted: n=%d terminal ratio median %.2f, p25 %.2f, <0.5: %.2f; last-trade years %s"%(len(gt),gt.term_ratio.median(),gt.term_ratio.quantile(.25),(gt.term_ratio<0.5).mean(),gt.lasttrade.str[:4].value_counts().sort_index().to_dict()))
print("scaling: 34 no-price delisted x %.1f%% ever-gate = %.1f expected gate-passers missing (Inferred upper-ish bound, same rate as priced)"%(100*o.ever_gate.mean(),34*o.ever_gate.mean()))
nop=[s for s in sy[sy.exchange=="DELISTED"].index if s not in set(df.symbol)]
print("no-price delisted by organ/ICB sample:",sy.loc[nop,["organ_name","icb_code_lv2"]].head(6).values.tolist())
