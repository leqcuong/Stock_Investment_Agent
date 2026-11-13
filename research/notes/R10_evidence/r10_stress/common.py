import pandas as pd, numpy as np
P=pd.read_pickle(r'C:/Users/admin/AppData/Local/Temp/claude/31a536ebb6530439/aaee311c-70ee-465d-80cf-c95d3cf3e118/scratchpad/r10_stress/panel.pkl')
O,H,L,C,V=[P[k] for k in ['open','high','low','close','volume']]
sy=P['sym'].drop_duplicates('symbol').set_index('symbol')
cal=C.index
syms=C.columns
Cf=C.ffill()                      # carried mark on no-trade days
traded=(V>0)&C.notna()
# adjusted turnover (VND). NOTE adjusted close x unadjusted volume understates raw turnover (factor ~0.3 in early 2020, ->1 by 2026)
tv=(V.fillna(0)*C.ffill().fillna(0))*1000.0
med20=tv.rolling(20,min_periods=20).median().shift(1)
ret=C/C.shift(1)-1                 # NaN if no row either day (ratio only where both rows exist)
# consecutive-session return: need rows on t and t-1 (calendar index)
consec=C.notna()&C.shift(1).notna()
# --- HOSE venue by date (R09 R-VEN-1 band-fit): HOSE from the session after the last |ret| in (7.25%,10.25%] day
exch=sy.exchange.reindex(syms)
cont=((ret.abs()>0.0725)&(ret.abs()<=0.1025)&consec)
last_cont=cont.apply(lambda s: s[s].index.max() if s.any() else pd.NaT)
hose=pd.DataFrame(False,index=cal,columns=syms)
for s in syms:
    if exch[s]!='HOSE': continue
    lc=last_cont[s]
    hose[s]=True if pd.isna(lc) else (cal>lc)
liq=(med20>=1e10)
sample=hose&liq&traded            # liquid HOSE entry-eligible (proxy gate, adjusted turnover)
periods={
 'all':(cal[0],cal[-1]),
 'covid(2020-01..06)':(pd.Timestamp('2020-01-02'),pd.Timestamp('2020-06-30')),
 '2020-03 only':(pd.Timestamp('2020-03-01'),pd.Timestamp('2020-03-31')),
 '2021':(pd.Timestamp('2021-01-01'),pd.Timestamp('2021-12-31')),
 '2022 Q2-Q4':(pd.Timestamp('2022-04-01'),pd.Timestamp('2022-12-31')),
 '2023-2026 calm':(pd.Timestamp('2023-01-01'),pd.Timestamp('2026-12-31')),
}
def pmask(name):
    a,b=periods[name]; return (cal>=a)&(cal<=b)
