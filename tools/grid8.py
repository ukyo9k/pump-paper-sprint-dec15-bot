from explore import load
from sim import Sim
from strategy5 import make_strategy5
evs = load()
slots = [e["slot"] for e in evs]; lo, hi = min(slots), max(slots); span = hi-lo
def quarters(label, **kw):
    print(label)
    r = Sim(evs, make_strategy5(**kw)).run()
    print("  full pnl %+7.3f coins %d dd %.1f%%" % (r["pnl"], r["coins_001"], 100*r["max_dd"]))
    for i in range(4):
        r = Sim(evs, make_strategy5(**kw), t0=lo+span*i//4, t1=lo+span*(i+1)//4).run()
        print("  q%d pnl %+7.3f coins %d win %.2f dd %.1f%%" % (i+1, r["pnl"], r["coins_001"], r["win_rate"], 100*r["max_dd"]))
quarters("default")
quarters("young filler", filler_min_age_min=0, filler_min_real=1.5, filler_time_min=12,
         filler_tp=0.06, filler_sl=-0.08, filler_flow_ratio=0.5, filler_min_buy=0.1)
quarters("young filler x3", filler_min_age_min=0, filler_min_real=1.5, filler_time_min=12,
         filler_tp=0.06, filler_sl=-0.08, filler_flow_ratio=0.5, filler_min_buy=0.1, filler_max=3)
quarters("young filler, main target .25", filler_min_age_min=0, filler_min_real=1.5,
         filler_time_min=12, filler_tp=0.06, filler_sl=-0.08, filler_flow_ratio=0.5,
         filler_min_buy=0.1, target_size=0.25)
