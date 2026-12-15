from explore import load
from sim import Sim
from strategy import make_strategy
evs = load()
def run(label, **kw):
    r = Sim(evs, make_strategy(**kw)).run()
    print("%-70s pnl %+7.3f buys %3d win %.2f dd %.1f%%" % (label, r["pnl"], r["buys"], r["win_rate"], 100*r["max_dd"]))
base = dict(flow_win=60, min_real=1.0, max_real=8.0, max_age_min=10,
            min_buy_flow=0.8, flow_ratio=2.5, min_buyers=3,
            min_rise=0.10, max_rise=1.0, size_cap=0.30,
            tp=2.0, sl=-0.8, trail_arm=0.5, trail_give=0.35,
            time_stop_min=90, use_reversal=0, slippage=0.30)
run("small+long+nostop", **base)
for k, vals in [("time_stop_min",[30,180,600]),("sl",[-0.5,-0.95]),("tp",[0.6,1.0,5.0]),
                ("trail_give",[0.2,0.6]),("trail_arm",[0.25,1.0]),("max_real",[4,12]),
                ("max_age_min",[2,5,30]),("min_rise",[0.0,0.3]),("min_buyers",[6,10]),
                ("flow_ratio",[4.0]),("size_cap",[0.05,0.1])]:
    for v in vals:
        run(f"{k}={v}", **{**base, k: v})
