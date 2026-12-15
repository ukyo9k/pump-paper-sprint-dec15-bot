from explore import load
from sim import Sim
from strategy import make_strategy
evs = load()
def run(label, **kw):
    r = Sim(evs, make_strategy(**kw)).run()
    print("%-70s pnl %+7.3f buys %3d win %.2f dd %.1f%%" % (label, r["pnl"], r["buys"], r["win_rate"], 100*r["max_dd"]))
    return r
base = dict(flow_win=60, min_real=1.0, max_real=20.0, max_age_min=10,
            min_buy_flow=0.8, flow_ratio=2.5, min_buyers=3,
            min_rise=0.10, max_rise=1.0, size_cap=0.30,
            tp=2.0, sl=-0.35, trail_arm=0.5, trail_give=0.35,
            time_stop_min=30, use_reversal=0, slippage=0.30)
run("base young-flow wide-exit", **base)
for k, vals in [("max_age_min",[2,5,30]),("min_real",[0.5,2,3]),("max_real",[8,40]),
                ("min_rise",[0.0,0.25,0.5]),("flow_ratio",[1.5,4.0]),("min_buy_flow",[0.3,2.0]),
                ("tp",[0.6,1.0,5.0]),("sl",[-0.2,-0.5,-0.8]),("time_stop_min",[5,10,90]),
                ("trail_give",[0.2,0.5]),("size_cap",[0.1,1.0]),("use_reversal",[1]),
                ("slippage",[0.08]),("min_buyers",[1,6])]:
    for v in vals:
        run(f"{k}={v}", **{**base, k: v})
