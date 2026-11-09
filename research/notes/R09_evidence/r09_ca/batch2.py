import sys; sys.path.insert(0, r"C:/Users/admin/AppData/Local/Temp/claude/31a536ebb6530439/aaee311c-70ee-465d-80cf-c95d3cf3e118/scratchpad/r09_ca")
import json, numpy as np
from fest3 import chain
part=int(sys.argv[1]); n=int(sys.argv[2])
syms=[l.strip() for l in open("gateset.csv")][part::n]
res={}
for s in syms:
    try:
        g,out=chain(s, every=40, W=5)
        res[s]=[dict(d0=o["d0"],score=o["score"],f=None if np.isnan(o["f"]) else float(o["f"])) for o in reversed(out)]
    except Exception as e: res[s]=str(e)
    json.dump(res,open(f"gate_{part}.json","w"))
open(f"gate_{part}.done","w").write("ok")
