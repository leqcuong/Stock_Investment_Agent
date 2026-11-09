import numpy as np
rng=np.random.default_rng(1)
k=3-2*np.sqrt(2)
def sim(S,sig_d,days=4000,m=225,tradeprob=0.5):
    mid=np.cumsum(rng.normal(0,sig_d/np.sqrt(m),days*m)); mid=mid.reshape(days,m)+np.arange(days)[:,None]*0  # random walk per day
    full=np.cumsum(rng.normal(0,sig_d/np.sqrt(m),days*m)).reshape(days,m)
    # continuous walk across days
    walk=np.cumsum(rng.normal(0,sig_d/np.sqrt(m),days*m)).reshape(days,m)
    side=rng.choice([-1,1],size=(days,m)); tr=rng.random((days,m))<tradeprob
    px=np.exp(walk)*(1+side*S/2)
    px=np.where(tr,px,np.nan)
    H=np.nanmax(px,1); L=np.nanmin(px,1); C=np.array([px[i][~np.isnan(px[i])][-1] for i in range(days)])
    return H,L,C
for S in (0.001,0.002,0.004):
  for sig in (0.015,0.025):
    H,L,C=sim(S,sig,3000)
    beta=np.log(H[:-1]/L[:-1])**2+np.log(H[1:]/L[1:])**2
    gam=np.log(np.maximum(H[:-1],H[1:])/np.minimum(L[:-1],L[1:]))**2
    al=(np.sqrt(2*beta)-np.sqrt(beta))/k-np.sqrt(gam/k); cs=2*(np.exp(al)-1)/(1+np.exp(al))
    eta=(np.log(H)+np.log(L))/2; ar=4*(np.log(C[:-1])-eta[:-1])*(np.log(C[:-1])-eta[1:])
    # 20-pair month noise
    mm=cs[:2980].reshape(-1,20).mean(1); mar=ar[:2980].reshape(-1,20).mean(1)
    print(f"true S={S*1e4:.0f}bps sig={sig:.3f}: CS mean {cs.mean()*1e4:.1f} bps, monthly-20 IQR {np.percentile(mm,25)*1e4:.0f}..{np.percentile(mm,75)*1e4:.0f}, neg share {np.mean(mm<0):.2f} | AR sqrt(mean) {np.sqrt(max(ar.mean(),0))*1e4:.1f} bps; AR monthly neg share {np.mean(mar<0):.2f}")
