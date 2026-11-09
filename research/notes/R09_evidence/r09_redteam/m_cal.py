import numpy as np, pandas as pd
cal,syms,P=pd.read_pickle('../r09_exec/panel.pkl')
V=P['volume'].values
cnt=pd.Series((V>0).sum(axis=1),index=cal)
print("sessions",len(cal),"min count",cnt.min(),"low days (<300):",cnt[cnt<300].to_dict())
allw=pd.bdate_range(cal[0],cal[-1])
miss=allw.difference(cal)
print("weekdays missing from derived calendar:",len(miss))
for y,g in pd.Series(miss).groupby(miss.year): print(y,len(g),[d.strftime('%m-%d') for d in g])
print("weekend days in cal:",[d for d in cal if d.weekday()>=5])
# max gap between sessions
d=pd.Series(cal).diff().dt.days; print("gaps>4 days:",[(str(cal[i-1].date()),str(cal[i].date())) for i in np.where(d>4)[0]])
# 2022-08-25..2022-08-29 sessions and Tet 2026 etc.
print([str(x.date()) for x in cal if pd.Timestamp('2022-08-22')<=x<=pd.Timestamp('2022-09-05')])
print([str(x.date()) for x in cal if pd.Timestamp('2026-02-09')<=x<=pd.Timestamp('2026-02-27')])
print([str(x.date()) for x in cal if pd.Timestamp('2020-01-20')<=x<=pd.Timestamp('2020-02-06')])
