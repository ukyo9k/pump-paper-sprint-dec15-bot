from explore import load
from sim import Sim
from strategy2 import make_strategy2
evs = load()
def run(label, **kw):
    r = Sim(evs, make_strategy2(**kw)).run()
    print("%-58s pnl %+7.3f sells %3d win %.2f dd %.1f%%" % (label, r["pnl"], r["sells"], r["win_rate"], 100*r["max_dd"]))
for cross in [2,5,10,15,25,40]:
    run(f"cross={cross} hold-to-end", cross_real=cross, max_entry_real=84, max_age_min=9999,
        tp=99, sl=-0.99, trail_arm=99, real_drop=0.99, time_stop_min=100000)
for cross in [2,5,10,15,25]:
    for t in [15,60,180]:
        run(f"cross={cross} time={t}m only", cross_real=cross, max_entry_real=84, max_age_min=9999,
            tp=99, sl=-0.99, trail_arm=99, real_drop=0.99, time_stop_min=t)
for cross in [5,15]:
    for tp in [0.5,1,2]:
        run(f"cross={cross} tp={tp} time=180", cross_real=cross, max_entry_real=84, max_age_min=9999,
            tp=tp, sl=-0.99, trail_arm=99, real_drop=0.99, time_stop_min=180)
