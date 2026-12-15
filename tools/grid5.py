from explore import load
from sim import Sim
from strategy2 import make_strategy2
evs = load()
def run(label, **kw):
    r = Sim(evs, make_strategy2(**kw)).run()
    print("%-58s pnl %+7.3f sells %3d win %.2f dd %.1f%%" % (label, r["pnl"], r["sells"], r["win_rate"], 100*r["max_dd"]))
base = dict(mode="snipe", snipe_min_real=0.3, snipe_max_age_sec=90, snipe_min_buyers=2,
            target_size=0.10, tp=1.0, sl=-0.4, trail_arm=0.5, trail_give=0.35,
            time_stop_min=15, real_drop=0.5)
run("snipe base", **base)
for k, vals in [("time_stop_min",[3,5,30,60]),("tp",[0.3,0.5,2.0,99]),("sl",[-0.2,-0.7,-0.99]),
                ("target_size",[0.03,0.25]),("snipe_min_real",[1.0,2.0]),("snipe_min_buyers",[1,4,7]),
                ("snipe_max_age_sec",[30,300]),("real_drop",[0.3,0.99]),("trail_give",[0.2,0.6])]:
    for v in vals:
        run(f"{k}={v}", **{**base, k: v})
