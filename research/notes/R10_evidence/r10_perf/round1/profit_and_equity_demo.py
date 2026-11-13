from perf_ref import *
M=1_000_000
# Item 4: profit vs TWR vs IRR. 100m, +10% (to 110m), deposit 900m at close of day 10, then -5% by day 20 (958.5? compute)
v0=100*M; day10=110*M; dep=900*M; end=(day10+dep)*95//100
t=Tracker(); t.day("d0",v0,0,0); t.day("d10",day10,0,0,flows=[Flow("D",dep)]); r=t.day("d20",end,0,0)
profit=end-v0-dep
print("end",end/M,"profit",profit/M,"TWR",float(t.period_return(0,2)),"IRR",irr_period(v0,end,[(10,dep)],20),"MD",float(modified_dietz(v0,end,[(10,dep)],20)))
# Item 2: sizing percentages on E incl. receivable, cash binding
E=1000*M; pos=800*M; settled=20*M; recv=180*M
assert pos+settled+recv==E
stress_value=0.01*E/(0.1956+0.005)
planned_value=0.005*E/(0.06+0.005)
print("stress value cap",stress_value/M,"planned value cap",planned_value/M,"name cap",0.10*E/M,"cash",settled/M)
print("E excluding receivable",(pos+settled)/M,"-> stress cap",0.01*(pos+settled)/(0.1956+0.005)/M)
print("after receivable settles at T+3 open: cash",(settled+recv)/M)
