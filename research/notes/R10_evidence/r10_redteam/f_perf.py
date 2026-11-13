import sys; sys.path.insert(0,r'../r10_perf/round1')
from perf_ref import Tracker, Flow, gate_state
from stale_rules import Occasional
M=1_000_000
# F1: statement equity (post-flow) used as input with same-day deposit declared
t=Tracker("record"); t.day("d0",100*M,0,0)
r=t.day("d1",0,200*M,0,flows=[Flow("D",100*M)])     # market flat; user deposited 100m that day; statement cash = 200m
print("F1 statement-equity+declared deposit (market flat): r=",r.r,"u=",r.u,"flags",r.flags)
t=Tracker("record"); t.day("d0",100*M,0,0)
r=t.day("d1",0,100*M,0,flows=[Flow("D",100*M)])     # caller pre-subtracts the deposit (what the convention needs)
print("F1b pre-flow equity entered: r=",r.r,"u=",r.u)
# F2: inception day with a declared flow, equity entered pre-flow
t=Tracker("record"); r0=t.day("d0",0,100*M,0,flows=[Flow("D",50*M)]); r1=t.day("d1",0,150*M,0,0)
print("F2 inception flow ignored:",r0.flags,"next-day flat r=",r1.r)
# F3: negative equity then recapitalised
t=Tracker("record"); t.day("d0",100*M,0,0)
a=t.day("d1",60*M,0,0,debt=70*M); print("F3 negative equity day:",a.r,a.u,a.dd,a.gate,a.flags)
try:
    b=t.day("d2",60*M,0,0,debt=10*M); print("F3 recovered:",b.r,b.u)
except Exception as e: print("F3 recovery day raises",type(e).__name__)
# F4: weekly updates, default flows UNKNOWN, equity +1%/week
o=Occasional(); eq=100*M; out=[]
for s in range(1,51):
    if s%5==1:
        v=o.session(f"s{s}",equity=int(eq)); eq*=1.01
    else: v=o.session(f"s{s}")
    out.append(v)
print("F4 weekly update default UNKNOWN flows: final u=",out[-1]['u'],"last entry flags",[v['flags'] for v in out if v['flags']][:3])
st=[v['status'].split('(')[0] for v in out]; import collections; print(collections.Counter(st))
o=Occasional(); eq=100*M; out=[]
for s in range(1,51):
    if s%5==1:
        v=o.session(f"s{s}",equity=int(eq),flows_declared="NONE"); eq*=1.01
    else: v=o.session(f"s{s}")
    out.append(v)
print("F4b weekly update flows=NONE: final u=",out[-1]['u'],collections.Counter(v['status'].split('(')[0] for v in out), "sessions sizing CANNOT_ASSESS:",sum(1 for v in out if v.get('sizing')=='CANNOT_ASSESS'))
# biweekly
o=Occasional(); eq=100*M; out=[]
for s in range(1,101):
    if s%10==1: v=o.session(f"s{s}",equity=int(eq),flows_declared="NONE"); eq*=1.01
    else: v=o.session(f"s{s}")
    out.append(v)
print("F4c every-10-sessions:",collections.Counter(v['status'].split('(')[0] for v in out))
