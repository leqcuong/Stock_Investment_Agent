import sys; sys.path.insert(0,'../r10_sizing')
from sizing_ref import *
from fractions import Fraction as F
E=500_000_000
M=Market(10**12,"MATCHED",10**9)
plans=[Plan(f"S{i}","HOSE",50_000,46_500,"RAW",0,(f"T{i}",),0,None,F(2,100),f"G{i}") for i in range(10)]
mkts={p.sym:M for p in plans}
for agg in ("ADDITIVE","CORR"):
  for mult in (F(1),F(1,2),F(1,4)):
    cfg=Config(vol_m=F(3),gap_allowance=F(25,1000),joint_agg=agg,sector_cap=None)
    a=Account(E,0,E,(),0,(),(),mult)
    out=reserve_all(plans,a,mkts,cfg)
    qs=[r.q_allowed for r in out]
    inv=sum(q*50_100 for q in qs if q)
    print(agg,"dd mult",mult,"names funded",sum(1 for q in qs if q),"qs",qs,"invested %E",round(100*inv/E,2))
# equity reconciliation: unreported holding worth 5% of E
M2=Market(10**12,"MATCHED",10**9)
held=(Position("A",1000,25_000,stop=23_000,themes=("X",),group="GA"),)   # 25m = 5% E reported
a=Account(E,0,E-25_000_000-25_000_000,(),0,held,(),F(1))                  # cash lower by 25m for an UNREPORTED 25m holding too
r=size_position(Plan("N","HOSE",50_000,46_500,"RAW",0,("T",),0,None,None),a,M2,Config())
print("unreported 5% holding:",r.status,r.q_allowed,r.completeness,r.reasons)
a=Account(E,0,E-25_000_000-2_000_000,(),0,held,(),F(1))                    # 0.4% E unreported
r=size_position(Plan("N","HOSE",50_000,46_500,"RAW",0,("T",),0,None,None),a,M2,Config())
print("unreported 0.4% holding:",r.status,r.q_allowed,r.completeness,r.reasons)
