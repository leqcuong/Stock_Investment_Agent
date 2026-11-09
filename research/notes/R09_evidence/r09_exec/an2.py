import pickle, numpy as np, pandas as pd
d=pickle.load(open("om_out.pkl","rb"))
c=pd.DataFrame(d['cons']); print("consistency rows",len(c),"by ex",c.ex.value_counts().to_dict())
c['has1m']=True
def rel(a,b): return (a/b-1)
tol=1e-6
c['open_eq']=np.isclose(c.d_open,c.m_open,rtol=tol); c['high_eq']=np.isclose(c.d_high,c.m_high,rtol=tol); c['low_eq']=np.isclose(c.d_low,c.m_low,rtol=tol); c['close_eq']=np.isclose(c.d_close,c.m_close,rtol=tol)
c['volratio']=c.m_vol/c.d_vol
print(c.groupby('ex')[['open_eq','high_eq','low_eq','close_eq']].mean().round(4))
print("ALL",c[['open_eq','high_eq','low_eq','close_eq']].mean().round(4).to_dict())
print("volratio q",c.volratio.quantile([.05,.25,.5,.75,.95]).round(3).to_dict())
# daily high > 1m high by >0.5%?
print("daily high exceeds 1m max high by >0.2%:",np.mean(c.d_high/c.m_high-1>.002),"daily low below 1m min low by >0.2%:",np.mean(c.d_low/c.m_low-1<-.002))
print("1m open differs from daily open >0.2%:",np.mean(np.abs(c.d_open/c.m_open-1)>.002))
cc=c[c.volratio.between(0.95,1.05)]
print("restrict to volratio in [.95,1.05] n",len(cc),"open_eq",cc.open_eq.mean(),"high_eq",cc.high_eq.mean(),"low_eq",cc.low_eq.mean())
# ATO / first bar
for ex,g in c.groupby('ex'):
    print(ex,"n",len(g),"first-bar hm mode",g.first_hm.value_counts().head(2).to_dict(),"first bar single-price share",round(g.first_single.mean(),3),"first bar vol share med",round((g.first_vol/g.m_vol).median(),4),"last bar hm",g.last_hm.value_counts().head(2).to_dict(),"last vol share med",round((g.last_vol/g.m_vol).median(),4),"last single",round(g.last_single.mean(),3))
h=c[(c.ex=='HOSE')]
hs=h[h.first_single]
print("HOSE single-price 09:15 bar: n",len(hs),"order cap / first-bar turnover q:",np.percentile(hs.cap/hs.first_turn,[50,75,90,95,99]).round(4))
print("HOSE all: order cap / day turnover q",np.percentile(h.cap/(h.m_vol*h.vwap*1000),[50,90,99]).round(5))
# VWAP
c['o_v']=(c.d_open/c.vwap-1)*1e4
c['hlc3']=((c.d_high+c.d_low+c.d_close)/3/c.vwap-1)*1e4
c['ohlc4']=((c.d_open+c.d_high+c.d_low+c.d_close)/4/c.vwap-1)*1e4
c['cl']=(c.d_close/c.vwap-1)*1e4
c['hl2']=((c.d_high+c.d_low)/2/c.vwap-1)*1e4
for col in ['o_v','cl','hlc3','ohlc4','hl2']:
    print(col,"mean bps %.1f median %.1f MAE %.1f p90abs %.1f"%(c[col].mean(),c[col].median(),c[col].abs().mean(),c[col].abs().quantile(.9)))
print("open vs vwap by ex mean/median MAE:"); print(c.groupby('ex').o_v.agg(['mean','median',lambda x:x.abs().mean()]).round(1))
# touch / trade-through
t=pd.DataFrame(d['tch'])
print("\nTARGET touch days (first touch within window, non-gap): n",len(t))
t['ub_vs_cap']=t.ub_val/t.cap; t['ub_share']=t.ub_val/t.day_val
for tt,g in t.groupby('t'):
    print(f"t={tt}: n={len(g)} touch-only(high<target+1tick) share={g.touch_only.mean():.3f}; UB value at>=target / order cap q10/25/50: {g.ub_vs_cap.quantile([.1,.25,.5]).round(2).to_dict()}; share of touch days with UB<1x cap {np.mean(g.ub_vs_cap<1):.3f}, <3x cap {np.mean(g.ub_vs_cap<3):.3f}; UB/day value median {g.ub_share.median():.4f}")
    for to,gg in g.groupby('touch_only'):
        print("    touch_only=",to,"n",len(gg),"UB/cap median",round(gg.ub_vs_cap.median(),2),"share <3x",round(np.mean(gg.ub_vs_cap<3),3),"share <1x",round(np.mean(gg.ub_vs_cap<1),3))
s=pd.DataFrame(d['stp'])
print("\nSTOP overshoot")
for (ss,k),g in s.groupby(['s','kind']):
    print(f"s={ss} {k}: n={len(g)} median {g.over.median()*100:.2f}% p75 {g.over.quantile(.75)*100:.2f}% p90 {g.over.quantile(.9)*100:.2f}% p99 {g.over.quantile(.99)*100:.2f}%")
