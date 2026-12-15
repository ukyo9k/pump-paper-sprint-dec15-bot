from explore import load
from sim import Sim, window_stats
from strategy4 import make_strategy4
evs = load()
combo = dict(min_age_min=25, max_age_min=180, min_real=2.0, max_real=25.0,
             flow_ratio=1.5, min_buyers=3, max_rise=0.4, target_size=0.5,
             tp=1.5, sl=-0.4, trail_arm=0.5, trail_give=0.35,
             time_stop_min=180, real_drop=0.5)
window_stats(evs, lambda: make_strategy4(**combo), "combo")
for seed in [1,2,3,42]:
    r = Sim(evs, make_strategy4(**combo), seed=seed).run()
    print("seed", seed, "pnl %+.3f sells %d dd %.1f%%" % (r["pnl"], r["sells"], 100*r["max_dd"]))
