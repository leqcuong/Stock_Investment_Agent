import numpy as np, pandas as pd
cal,syms,P=pd.read_pickle('../r09_exec/panel.pkl')
sy=pd.read_pickle('../r09_exec/sy.pkl').set_index('symbol'); exg=sy.exchange.reindex(syms).values
O,H,L,C,V,M=[P[k].values for k in['open','high','low','close','volume','med20']]
n,m=C.shape; tr=(V>0)&np.isfinite(C)
dl=np.where(exg=='DELISTED')[0]
res=[]
for j in dl:
    t=np.where(tr[:,j])[0]
    if len(t)<15: continue
    last10=t[-10:]
    pc=C[t[-11:-1],j]; c=C[last10,j]
    ret=c/pc-1
    # band unknown venue: use 7% HOSE/ 10% for any: count <=-6.75% and <= -9.75
    res.append(((ret<=-0.0675).sum(),(ret<=-0.0975).sum(),(H[last10,j]==L[last10,j]).sum(), ret[-1], M[t[-1],j]))
r=pd.DataFrame(res,columns=['fl7','fl10','flat','lastret','med'])
print("delisted symbols with >=15 trades:",len(r))
print("share with >=1 close<=-6.75%% in last 10 traded sessions: %.3f ; >=3: %.3f ; with a one-price (H==L) session in last 10: %.3f"%((r.fl7>=1).mean(),(r.fl7>=3).mean(),(r.flat>=1).mean()))
print("last traded session return median %.3f, share <=-6.75%%: %.3f"%(r.lastret.median(),(r.lastret<=-0.0675).mean()))
