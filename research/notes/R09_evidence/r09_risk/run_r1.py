import sys; sys.path.insert(0,'.')
from datetime import date
from risk_sim import *
PH={OPEN:"open",CLOSE:"close"}
px=lambda b,ph:b["o"] if ph==OPEN else b["c"]
cal=Cal(date(2026,6,1),date(2026,7,31))
def new(t2="CLOSE"):
    L=Ledger(cal,t2); L.buy("S",300,cal.d(0)); return L
def show(tag,ex): print(tag,[(i,PH[p],s) for i,p,s in ex.log],"fills",[(i,PH[p],q,x) for i,p,q,x in ex.fills])
print("1) TIME exit: trigger at close d9 (scheduled), order at OPEN d10")
L=new(); ex=Exit("S",300,9); exit_session(ex,L,10,{OPEN:dict(o=100,c=101)},{}, px); show(" ",ex)
print("2) TIME exit, d10 open at floor (T2 lock): no CLOSE fallback; filled next open")
L=new(); ex=Exit("S",300,9); exit_session(ex,L,10,{OPEN:dict(o=93,c=93)},{OPEN:"FLOOR"},px,True); exit_session(ex,L,11,{OPEN:dict(o=92,c=95)},{},px,True); show(" ",ex)
print("3) after-close invalidation at close d1: primary (T3 open) vs allow_close_phase (T2 close, needs a close fill model)")
for ac in (False,True):
    L=new(); ex=Exit("S",300,1,stop=95)
    for d in (2,3): exit_session(ex,L,d,{OPEN:dict(o=90,c=89),CLOSE:dict(o=90,c=89)},{},px,ac)
    print(" allow_close_phase=",ac,[(i,PH[p],s) for i,p,s in ex.log],"fill",[(i,PH[p],q,x) for i,p,q,x in ex.fills])
print("4) lot first sellable d2 CLOSE; trigger at close d0 (buy open d0): open d1, open d2 blocked; close d2 only if allowed")
L=new(); ex=Exit("S",300,0)
for d in (1,2,3): exit_session(ex,L,d,{OPEN:dict(o=90,c=89),CLOSE:dict(o=90,c=89)},{},px,False)
show(" default",ex)
print("5) missing row on exit day (no trade / suspension / unknown): carry, mark ages")
L=new(); ex=Exit("S",300,9); cfg=dict(part=0.001,z=1.8,lock_extra=2,stale_flag=5,fee=0.0003,tax=0.001,half_spread=0.002)
for age,d in enumerate(range(10,16),1):
    exit_session(ex,L,d,{OPEN:None},{},px)
    mid,low,fl=mark(300,100.0,age,0.025,"OPEN",0.07,1e10,cfg); print(f"  d{d} state={ex.state:15} age={age} mid={mid:.0f} low={low:.0f} {fl}")
print("6) sub-lot cap: liquidity cap below one lot; and risk cap below one lot")
cfg_r=dict(fee=0.0003,tax=0.001,slip=0.001,r_trade=0.005,r_pos=0.01,shock=0.07,name=0.10,sector=0.20,part=0.001,heat=0.015,joint=0.03)
mk=lambda sym,px,stop,t:dict(sym=sym,sec="S",score=1,res_px=px,stop=stop,turnover=t,risk_per_vnd=(px-stop)/px)
st=lambda:dict(cash=1e9,E=1e9,heat_used=0,joint_used=0,name={},sector={})
print("  price 200,000, med turnover 10bn -> cap 10m/200k=50 sh:",reserve([mk("HI",200_000,190_000,1e10)],st(),cfg_r,"d"))
print("  price 30,000, med turnover 10bn -> cap 333 sh -> 300:",reserve([mk("OK",30_000,28_500,1e10)],st(),cfg_r,"d"))
print("  A18 risk-bound: E=50m",reserve([mk("TNY",100_000,97_830,1e13)],dict(cash=50e6,E=50e6,heat_used=0,joint_used=0,name={},sector={}),dict(cfg_r,name=1,sector=1,r_pos=1,joint=1,heat=1),"d"))
print("7) steady-state max invested fraction H/(H+L): L=3 ->",round(10/13,3)," L=1 ->",round(10/11,3)," (H=10 sessions held)")
