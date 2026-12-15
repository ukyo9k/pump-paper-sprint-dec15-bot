from explore import load
from sim import Sim
from strategy import make_strategy
evs = load()
def run(label, **kw):
    r = Sim(evs, make_strategy(**kw)).run()
    print("%-64s pnl %+7.3f buys %3d win %.2f dd %.1f%%" % (label, r["pnl"], r["buys"], r["win_rate"], 100*r["max_dd"]))
# fixed-horizon holds, no TP/SL/trail: raw entry expectancy
for age, mr, rise in [(10,8,0.1),(2,8,0.1),(10,20,0.1),(30,8,0.0)]:
    for t in [3,10,30,120]:
        run(f"fixed age<={age} real<={mr} rise>={rise} hold={t}m",
            flow_win=60, min_real=1.0, max_real=mr, max_age_min=age, min_buy_flow=0.8,
            flow_ratio=2.5, min_buyers=3, min_rise=rise, max_rise=1.0, size_cap=0.3,
            tp=99, sl=-0.99, trail_arm=99, trail_give=0.5, time_stop_min=t,
            use_reversal=0, slippage=0.30)
