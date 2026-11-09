import json,glob
for fn in sorted(glob.glob("chain_*.json")):
    r=json.load(open(fn))
    for s,v in r.items():
        if isinstance(v,str): print(s,v); continue
        fs=[x for x in v if x["f"]]
        bad=sum(1 for x in v if not x["f"])
        steps=[(a["d0"],round(a["f"],4),round(b["f"],4)) for a,b in zip(fs,fs[1:]) if abs(b["f"]/a["f"]-1)>0.0005]
        print(s,"n",len(v),"unres",bad,"f_first",round(fs[0]["f"],4),"raw_first",round(fs[0]["close"]/fs[0]["f"],2),"adj_first",fs[0]["close"],"steps",len(steps))
