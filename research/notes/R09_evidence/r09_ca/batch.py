import sys; sys.path.insert(0, r"C:/Users/admin/AppData/Local/Temp/claude/31a536ebb6530439/aaee311c-70ee-465d-80cf-c95d3cf3e118/scratchpad/r09_ca")
import json, numpy as np
from fest3 import chain
syms=sys.argv[2:]
res={}
for s in syms:
    try:
        g,out=chain(s, every=12, W=5)
        res[s]=[dict(d0=o["d0"],d1=o["d1"],score=o["score"],f=None if np.isnan(o["f"]) else float(o["f"]),close=float(o["close"])) for o in reversed(out)]
    except Exception as e:
        res[s]=str(e)
    json.dump(res,open(f"chain_{sys.argv[1]}.json","w"))
