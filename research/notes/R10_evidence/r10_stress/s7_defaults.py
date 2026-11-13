import numpy as np
def joint(ns,ng,rs,rx):
    n=ns*ng; g=np.repeat(np.arange(ng),ns); M=np.where(g[:,None]==g[None,:],rs,rx); np.fill_diagonal(M,1); L=np.ones(n); return float(np.sqrt(L@M@L))
for nm,ns,ng in [('3/3sec',1,3),('3/1sec',3,1),('6/6sec',1,6),('6/2x3',3,2),('9/3x3',3,3)]:
    print(nm,round(joint(ns,ng,1.0,0.5),2),'rho_same=.5,x=.5:',round(joint(ns,ng,.5,.5),2))
for n in range(1,10): print(n,round(joint(1,n,1,.5),2),round(joint(n,1,1,.5),2))
