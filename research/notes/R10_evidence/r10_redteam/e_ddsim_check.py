import sys; sys.path.insert(0,r'../r10_perf'); sys.path.insert(0,r'../r10_perf/round1')
import sim_sized as SS, dd_gate_sim as S, numpy as np, pandas as pd
px,dates,idx=S.build()
df,g,bind,n=SS.run(px,dates,"none","review")
print(df.expo.describe())
pk=df.e_mid.cummax(); dd=1-df.e_mid/pk
print('maxDD',dd.max(),'at',dd.idxmax(),'peak date',df.e_mid[:dd.idxmax()].idxmax())
print('max expo',df.expo.max(),'date',df.expo.idxmax())
print('share sessions expo>0.15',(df.expo>0.15).mean(),'>0.20',(df.expo>0.20).mean())
r=df.e_mid.pct_change()
print('worst 5 daily',r.nsmallest(5))
print('DD >=4% sessions share',(dd>=.04).mean(),' >=6%',(dd>=.06).mean())
# number of distinct times dd crosses 4% from below
x=(dd>=.04); print('crossings of 4%:',int((x&~x.shift(1,fill_value=False)).sum()))
df.to_pickle('e_df_none.pkl')
# by year dd
print(df.e_mid.resample('YE').last().pct_change())
