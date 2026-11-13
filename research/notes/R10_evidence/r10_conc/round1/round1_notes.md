# R10 conc round 1 notes
Scripts: binding_sim.py, binding_sim2.py (outputs binding_sim_out.json, binding_sim2_out.json), heat_states.py (state table tests pass).
Sim (O): 98 liquid HOSE names, tags theta 0.12 / 0.08 (2.2 / 2.8 themes per stock), 3,000 books of 12 sequential candidates, stop = 2xATR20 (p10/50/90 = 4.5/6.4/9.0%), exit cost 0.4%, name 10%, planned 0.5%, stress 1% / s, heat 1.5%, joint 3%, theme 20% full counting.
Default s = 19.56%: additive joint -> 3.05 names, gross 15.3%; quadrature (rho_same 1 if any shared tag, rho_cross 0.5) -> 3.8 names, gross 17.4% (hot flow) / 4.0 names, 18.3% (diversified flow). Theme cap binds in 0 of 3,000 books in every run (both theta). Binder shares additive: JOINT 82%, STRESS 17%.
Theme cap binds only if the joint limit allows > 20% in one theme: calm s = 12%: 13-16% of books (2.6-3.6% of adds); joint cap 6%: 10-12% of books. With gap 2.5% in planned loss, HEAT becomes the most frequent binder (53-56%).
Unmapped pooled bucket: HOSE symbols without ICB lv2 = 0 of 408 (0 of 98 liquid); 19 of 238 DELISTED rows blank. Simulated 5/25/50% unmapped: bucket binds 0% of books at s=19.56%, 12/16/33% at calm s=12%.
