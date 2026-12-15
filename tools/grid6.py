from explore import load
from sim import Sim
from strategy4 import make_strategy4
evs = load()
def run(label, **kw):
    r = Sim(evs, make_strategy4(**kw)).run()
    print("%-52s pnl %+7.3f sells %3d win %.2f dd %.1f%%" % (label, r["pnl"], r["sells"], r["win_rate"], 100*r["max_dd"]))
run("default")
for k, vals in [("min_age_min",[10,15,40]),("max_age_min",[120,480,9999]),("min_real",[2,6]),
                ("max_real",[20,60]),("flow_ratio",[1.2,2.0,3.0]),("min_buyers",[2,5]),
                ("min_buy_flow",[0.2,1.5]),("max_rise",[0.3,2.0]),("target_size",[0.1,0.5,1.0]),
                ("tp",[0.4,2.0]),("sl",[-0.2,-0.6]),("time_stop_min",[30,180]),
                ("trail_give",[0.2,0.5]),("flow_win",[300,900])]:
    for v in vals:
        run(f"{k}={v}", **{k: v})
