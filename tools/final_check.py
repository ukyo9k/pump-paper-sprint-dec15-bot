from explore import load
from sim import Sim
from strategy5 import make_strategy5
evs = load()
slots = [e["slot"] for e in evs]; lo, hi = min(slots), max(slots); span = hi-lo
FINAL = dict(target_size=0.5, filler_min_age_min=0, filler_min_real=1.5,
             filler_time_min=12, filler_tp=0.06, filler_sl=-0.08,
             filler_flow_ratio=0.5, filler_min_buy=0.1, filler_budget=24)
r = Sim(evs, make_strategy5(**FINAL)).run()
print("full24h pnl %+.3f sells %d win %.2f coins %d dd %.1f%%" %
      (r["pnl"], r["sells"], r["win_rate"], r["coins_001"], 100*r["max_dd"]))
for i in range(4):
    r = Sim(evs, make_strategy5(**FINAL), t0=lo+span*i//4, t1=lo+span*(i+1)//4).run()
    print("q%d (6h) pnl %+.3f sells %d win %.2f coins %d dd %.1f%%" %
          (i+1, r["pnl"], r["sells"], r["win_rate"], r["coins_001"], 100*r["max_dd"]))
for seed in [1,2,3,42,99]:
    r = Sim(evs, make_strategy5(**FINAL), seed=seed).run()
    print("seed", seed, "full pnl %+.3f coins %d" % (r["pnl"], r["coins_001"]))
