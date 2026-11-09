import numpy as np, pandas as pd, math, random
from decimal import Decimal, getcontext
cal,syms,P=pd.read_pickle('../r09_exec/panel.pkl')
sy=pd.read_pickle('../r09_exec/sy.pkl').set_index('symbol'); exg=sy.exchange.reindex(syms).values
C=P['close'].values
# float vs exact tick-grid test on 2026 HOSE prices >=10000 (tick 50) 
jj=np.where(exg=='HOSE')[0]; i0=np.searchsorted(cal,pd.Timestamp('2026-01-01'))
x=C[i0:,jj].ravel(); x=x[np.isfinite(x)]; x=x[(x>=10)&(x<50)]
naive=((x*1000)%50==0)
exact=(np.round(x*1000,6)%50==0)
print("2026 HOSE closes in 10-50k:",len(x),"naive float %% test says on-grid:",naive.mean().round(4)," tolerant:",exact.mean().round(4))
# floor_to_lot disagreement: q=0.005*E/loss ; float vs Decimal exact
random.seed(1); bad=0; N=200000; bad2=0
for _ in range(N):
    E=random.choice([5e8,1e9,2e9,5e9])
    P_=random.choice(range(10000,100000,50)); S=P_*(1-random.choice([0.03,0.05,0.07]))
    S=round(S/50)*50 # tick-rounded stop
    c=P_*0.0013
    loss=P_-S+c
    qf=math.floor(0.005*E/loss/100)*100
    qd=int((Decimal('0.005')*Decimal(E)/(Decimal(P_)-Decimal(S)+Decimal(c))//100)*100)
    if qf!=qd: bad+=1
    # with 1e-12 epsilon hack
    qe=int(math.floor(0.005*E/loss/100+1e-12))*100
    if qe!=qd: bad2+=1
print("float floor_to_lot vs Decimal disagreement:",bad,"of",N, "; eps-hack version:",bad2)
# cumulative adjustment float: product of factors order
fs=[0.9731,0.9899,0.8333,0.9805,0.9915,0.9643]
a=1.0
for f in fs: a*=f
b=1.0
for f in reversed(fs): b*=f
print("factor product order dependence", a==b, a-b)
