#!/usr/bin/env python3
"""Family 4: second-wind coins.

Coins that survived their first half hour, still hold real SOL reserve,
and show renewed buy-flow dominance over a 10-minute window (several
distinct buyers, buys >= 1.5x sells) had strongly positive forward
returns in the dev window. Enter once per coin, accumulate to target,
exit on take-profit / trailing / stop / reserve collapse / time.
"""
from sim import Sim, window_stats, FEE
from explore import load

DEFAULTS = dict(
    min_age_min=25,
    max_age_min=240,
    min_real=4.0,
    max_real=35.0,
    flow_win=600,
    flow_ratio=1.5,
    min_buy_flow=0.5,
    min_buyers=3,
    max_rise=0.8,        # price rise over flow window cap
    target_size=0.20,
    tp=1.0,
    sl=-0.35,
    trail_arm=0.4,
    trail_give=0.3,
    time_stop_min=90,
    real_drop=0.5,
    slippage=0.35,
)

def make_strategy4(**over):
    P = {**DEFAULTS, **over}
    entered = set()
    pending = {}
    peak_real = {}

    def value(c, p):
        if not c.vt or not p["tokens"]:
            return 0.0
        return (c.vs - (c.vs*c.vt)/(c.vt + p["tokens"]))*(1-FEE)

    def strategy(sim, slot, ts, touched):
        for mint in touched:
            c = sim.coins[mint]
            if c.real > peak_real.get(mint, 0):
                peak_real[mint] = c.real
        orders = []
        for mint, p in list(sim.pos.items()):
            c = sim.coins[mint]
            if slot - pending.get(mint, -999) < 6:
                continue
            ratio = value(c, p)/p["cost"] if p["cost"] else 0
            p["peak_ratio"] = max(p["peak_ratio"], ratio)
            held_min = (ts - p["entry_ts"])/60
            exit_ = (
                c.complete
                or ratio >= 1 + P["tp"]
                or ratio <= 1 + P["sl"]
                or (p["peak_ratio"] >= 1 + P["trail_arm"]
                    and ratio <= p["peak_ratio"]*(1-P["trail_give"]))
                or (peak_real.get(mint, 0) > 0
                    and c.real < peak_real[mint]*(1-P["real_drop"]))
                or held_min >= P["time_stop_min"]
            )
            if exit_:
                orders.append({"mint": mint, "side": "sell", "ts": ts})
                pending[mint] = slot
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
        committed = len(sim.pos) + sum(1 for m, sl in pending.items()
                                        if slot-sl < 6 and m not in sim.pos and m in entered)
        cands = []
        for mint in touched:
            if mint in entered or mint in sim.pos:
                continue
            c = sim.coins[mint]
            if c.complete or not (P["min_real"] <= c.real <= P["max_real"]):
                continue
            age_min = (ts - c.created_ts)/60 if c.created_ts else 999
            if not (P["min_age_min"] <= age_min <= P["max_age_min"]):
                continue
            buy = sell = 0.0
            buyers = set()
            first_price = None
            for (t, price, real, b, s, user) in c.hist:
                if t < ts - P["flow_win"]:
                    continue
                if first_price is None:
                    first_price = price
                buy += b; sell += s
                if b > 0:
                    buyers.add(user)
            if buy < P["min_buy_flow"] or buy < P["flow_ratio"]*max(sell, 0.01):
                continue
            if len(buyers) < P["min_buyers"] or not first_price:
                continue
            if c.price/first_price - 1 > P["max_rise"]:
                continue
            cands.append((buy/(sell+0.1), mint))
        cands.sort(reverse=True)
        for score, mint in cands:
            if committed >= 5:
                break
            c = sim.coins[mint]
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
    window_stats(evs, lambda: make_strategy4(), "second-wind default")
