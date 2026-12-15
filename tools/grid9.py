from explore import load
from sim import Sim
from strategy5 import make_strategy5
evs = load()
slots = [e["slot"] for e in evs]; lo, hi = min(slots), max(slots); span = hi-lo
def quarters(label, **kw):
    r = Sim(evs, make_strategy5(**kw)).run()
    line = "%-34s full %+7.3f coins %3d |" % (label, r["pnl"], r["coins_001"])
    for i in range(4):
        r = Sim(evs, make_strategy5(**kw), t0=lo+span*i//4, t1=lo+span*(i+1)//4).run()
        line += " q%d %+6.3f/%d" % (i+1, r["pnl"], r["coins_001"])
    print(line)
young = dict(filler_min_age_min=0, filler_min_real=1.5, filler_time_min=12,
             filler_tp=0.06, filler_sl=-0.08, filler_flow_ratio=0.5, filler_min_buy=0.1)
quarters("young filler budget22", **young)
quarters("young filler budget22 age3 real2", **{**young, "filler_min_age_min":3, "filler_min_real":2.0, "filler_flow_ratio":1.0})
quarters("budget22 target0.25", **{**young, "target_size":0.25})
quarters("budget22 target0.6", **{**young, "target_size":0.6})
quarters("budget30", **{**young, "filler_budget":30})
quarters("no filler (budget0)", **{**young, "filler_budget":0})
quarters("main looser age15 ratio1.3", **{**young, "min_age_min":15, "flow_ratio":1.3})
quarters("main max_age 360", **{**young, "max_age_min":360})
