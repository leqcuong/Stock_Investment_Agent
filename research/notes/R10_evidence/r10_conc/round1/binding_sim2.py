import json, binding_sim as b
out = {}
for hot in (0, 9):
    for label, kw in {"add": dict(joint="add"), "quad": dict(joint="quad"), "quad_calm12": dict(joint="quad", s=0.12), "add_calm12": dict(joint="add", s=0.12)}.items():
        r = b.run(0.12, hot=hot, **kw); out[f"hot{hot}|{label}"] = r
        print("hot", hot, label, r["mean_names"], r["mean_gross"], "theme-ever-binds", r["p_theme_ever_binds"], r["binder_share"])
for nm in (0.05, 0.25, 0.5):
    for label, kw in {"add": dict(joint="add"), "add_calm12": dict(joint="add", s=0.12)}.items():
        r = b.run(0.12, hot=9, nm_frac=nm, **kw); out[f"unmapped{nm}|{label}"] = r
        print("unmapped", nm, label, r["mean_names"], r["mean_gross"], "theme-ever-binds", r["p_theme_ever_binds"], r["binder_share"])
json.dump(out, open("binding_sim2_out.json", "w"), indent=1, default=str)
