#!/usr/bin/env python3
"""Family 3: organic-launch filter.

Dev-window study: coins whose first trade / creator buy is a big bundled
buy almost never complete and dump on followers; coins that grow from
small buys with several distinct first-minute buyers complete far more
often. Enter those after the first minute, accumulate to a target size,
exit on take-profit / trailing / reserve collapse / stop / time.
"""
from sim import Sim, window_stats, FEE
from explore import load

DEFAULTS = dict(
    max_first_buy=0.5,     # SOL; first trade bigger than this = bundled launch
    max_dev_buy60=0.5,     # creator buys in first 60s
    min_buyers60=5,        # distinct buyers in first 60s
    min_buy60=3.0,         # SOL bought in first 60s
    entry_min_age_sec=60,
    entry_max_age_min=15,
    min_real=3.0,
    max_real=40.0,
    target_size=0.30,
    tp=2.0,
    sl=-0.40,
    trail_arm=0.6,
    trail_give=0.4,
    time_stop_min=90,
    real_drop=0.5,
    slippage=0.35,
    dev_sell_exit=1,
)

def make_strategy3(**over):
    P = {**DEFAULTS, **over}
    entered = set()
    pending = {}
    track = {}   # mint -> dict(created, creator, first_buy, dev_buy60, buyers60, buy60, dev_sold, peak_real)

    def value(c, p):
        if not c.vt or not p["tokens"]:
            return 0.0
        return (c.vs - (c.vs*c.vt)/(c.vt + p["tokens"]))*(1-FEE)

    def strategy(sim, slot, ts, touched):
        for e in sim.last_events:
            mint = e["mint"]
            t = track.get(mint)
            if t is None:
                t = track[mint] = dict(created=None, creator=None, first_buy=None,
                                       dev_buy60=0.0, buyers60=set(), buy60=0.0,
                                       dev_sold=False, peak_real=0.0)
            if e["event"] == "CreateEvent":
                t["created"] = int(e["timestamp"])
                t["creator"] = e["creator"]
            elif e["event"] == "TradeEvent":
                sol = int(e["sol_amount"])/1e9
                ets = int(e["timestamp"])
                if t["created"] is None:
                    t["created"] = ets
                if t["first_buy"] is None:
                    t["first_buy"] = sol if e["is_buy"] else 0.0
                if ets <= t["created"] + 60 and e["is_buy"]:
                    t["buy60"] += sol
                    t["buyers60"].add(e["user"])
                    if e["user"] == t["creator"]:
                        t["dev_buy60"] += sol
                if e["user"] == t["creator"] and not e["is_buy"]:
                    t["dev_sold"] = True
        for mint in touched:
            c = sim.coins[mint]
            if c.real > track[mint]["peak_real"]:
                track[mint]["peak_real"] = c.real

        orders = []
        for mint, p in list(sim.pos.items()):
            c = sim.coins[mint]
            if slot - pending.get(mint, -999) < 6:
                continue
            ratio = value(c, p)/p["cost"] if p["cost"] else 0
            p["peak_ratio"] = max(p["peak_ratio"], ratio)
            held_min = (ts - p["entry_ts"])/60
            t = track[mint]
            exit_ = (
                c.complete
                or ratio >= 1 + P["tp"]
                or ratio <= 1 + P["sl"]
                or (p["peak_ratio"] >= 1 + P["trail_arm"]
                    and ratio <= p["peak_ratio"]*(1-P["trail_give"]))
                or (t["peak_real"] > 0 and c.real < t["peak_real"]*(1-P["real_drop"]))
                or held_min >= P["time_stop_min"]
                or (P["dev_sell_exit"] and t["dev_sold"] and held_min > 2)
            )
            if exit_:
                orders.append({"mint": mint, "side": "sell", "ts": ts})
                pending[mint] = slot
        # accumulation
        for mint, p in list(sim.pos.items()):
            c = sim.coins[mint]
            if c.complete or p["cost"] >= P["target_size"]:
                continue
            if slot - pending.get(mint, -999) < 3:
                continue
            if any(o["mint"] == mint for o in orders):
                continue
            size = min(0.01*c.real, P["target_size"] - p["cost"])
            if size < 0.005:
                continue
            net = size/(1+FEE)
            expect = c.vt - (c.vs*c.vt)/(c.vs+net)
            orders.append({"mint": mint, "side": "buy", "sol": size, "ts": ts,
                           "ref_price": c.price, "min_tokens": expect*(1-P["slippage"])})
            pending[mint] = slot
        # entries
        committed = len(sim.pos) + sum(1 for m, sl in pending.items()
                                        if slot-sl < 6 and m not in sim.pos and m in entered)
        for mint in touched:
            if committed >= 5:
                break
            if mint in entered or mint in sim.pos:
                continue
            c, t = sim.coins[mint], track[mint]
            if c.complete or t["created"] is None or t["first_buy"] is None:
                continue
            age_sec = ts - t["created"]
            if not (P["entry_min_age_sec"] <= age_sec <= P["entry_max_age_min"]*60):
                continue
            if t["first_buy"] > P["max_first_buy"] or t["dev_buy60"] > P["max_dev_buy60"]:
                continue
            if len(t["buyers60"]) < P["min_buyers60"] or t["buy60"] < P["min_buy60"]:
                continue
            if t["dev_sold"]:
                continue
            if not (P["min_real"] <= c.real <= P["max_real"]):
                continue
            size = min(0.01*c.real, P["target_size"])
            if size < 0.01:
                continue
            net = size/(1+FEE)
            expect = c.vt - (c.vs*c.vt)/(c.vs+net)
            orders.append({"mint": mint, "side": "buy", "sol": size, "ts": ts,
                           "ref_price": c.price, "min_tokens": expect*(1-P["slippage"])})
            entered.add(mint)
            pending[mint] = slot
            committed += 1
        return orders
    return strategy

if __name__ == "__main__":
    evs = load()
    window_stats(evs, lambda: make_strategy3(), "organic default")
