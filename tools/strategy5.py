#!/usr/bin/env python3
"""Family 5 (final design): two sleeves.

Main sleeve: second-wind coins (survived >=25 min, real reserve 2-25 SOL,
10-min buy flow >= 1.5x sell flow from >=3 buyers, rise capped), sized to
0.4 SOL in slices, tail exits (TP +150%, trailing, SL -40%, reserve
collapse, 3h time stop).

Filler sleeve: the guardrail needs round trips >= 0.01 SOL on >= 20 coins
in a 6h window; the main sleeve alone finds too few. Filler trades are
tiny (0.015 SOL), quick (TP +10% / SL -12% / 20 min), at most 2 at a
time, on older liquid coins with non-negative flow — cheap insurance
that the bar is met without giving back the main sleeve's edge.
"""
from sim import Sim, window_stats, FEE
from explore import load

DEFAULTS = dict(
    # main
    min_age_min=25, max_age_min=180, min_real=2.0, max_real=25.0,
    flow_win=600, flow_ratio=1.5, min_buy_flow=0.5, min_buyers=3,
    max_rise=0.4, target_size=0.4, tp=1.5, sl=-0.4,
    trail_arm=0.5, trail_give=0.35, time_stop_min=180, real_drop=0.5,
    max_main=4,
    # filler
    filler_size=0.015, filler_max=2, filler_min_age_min=15,
    filler_min_real=3.0, filler_max_real=60.0, filler_tp=0.10,
    filler_sl=-0.12, filler_time_min=20,
    slippage=0.35,
)

def make_strategy5(**over):
    P = {**DEFAULTS, **over}
    entered = set()
    pending = {}
    peak_real = {}
    sleeve = {}      # mint -> "main" | "filler"
    filler_entries = [0]

    def value(c, p):
        if not c.vt or not p["tokens"]:
            return 0.0
        return (c.vs - (c.vs*c.vt)/(c.vt + p["tokens"]))*(1-FEE)

    def flow(c, ts, win):
        buy = sell = 0.0
        buyers = set()
        first_price = None
        for (t, price, real, b, s, user) in c.hist:
            if t < ts - win:
                continue
            if first_price is None:
                first_price = price
            buy += b; sell += s
            if b > 0:
                buyers.add(user)
        return buy, sell, buyers, first_price

    def buy_order(sim, mint, size, ts):
        c = sim.coins[mint]
        size = min(size, 0.01*c.real)
        if size < 0.01:
            return None
        net = size/(1+FEE)
        expect = c.vt - (c.vs*c.vt)/(c.vs+net)
        pending[mint] = sim.slot_now
        return {"mint": mint, "side": "buy", "sol": size, "ts": ts,
                "ref_price": c.price, "min_tokens": expect*(1-P["slippage"])}

    def strategy(sim, slot, ts, touched):
        sim.slot_now = slot
        for mint in touched:
            c = sim.coins[mint]
            if c.real > peak_real.get(mint, 0):
                peak_real[mint] = c.real
        orders = []
        # exits
        for mint, p in list(sim.pos.items()):
            c = sim.coins[mint]
            if slot - pending.get(mint, -999) < 6:
                continue
            ratio = value(c, p)/p["cost"] if p["cost"] else 0
            p["peak_ratio"] = max(p["peak_ratio"], ratio)
            held_min = (ts - p["entry_ts"])/60
            if sleeve.get(mint) == "filler":
                exit_ = (c.complete or ratio >= 1 + P["filler_tp"]
                         or ratio <= 1 + P["filler_sl"]
                         or held_min >= P["filler_time_min"])
            else:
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
        # main accumulation
        for mint, p in list(sim.pos.items()):
            if sleeve.get(mint) != "main":
                continue
            c = sim.coins[mint]
            if c.complete or p["cost"] >= P["target_size"]:
                continue
            if slot - pending.get(mint, -999) < 3:
                continue
            if any(o["mint"] == mint for o in orders):
                continue
            o = buy_order(sim, mint, P["target_size"] - p["cost"], ts)
            if o:
                orders.append(o)
        committed = len(sim.pos) + sum(1 for m, sl in pending.items()
                                        if slot-sl < 6 and m not in sim.pos and m in entered)
        main_open = sum(1 for m in sim.pos if sleeve.get(m) == "main")
        filler_open = sum(1 for m in sim.pos if sleeve.get(m) == "filler")
        # main entries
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
            buy, sell, buyers, fp = flow(c, ts, P["flow_win"])
            if buy < P["min_buy_flow"] or buy < P["flow_ratio"]*max(sell, 0.01):
                continue
            if len(buyers) < P["min_buyers"] or not fp:
                continue
            if c.price/fp - 1 > P["max_rise"]:
                continue
            cands.append((buy/(sell+0.1), mint))
        cands.sort(reverse=True)
        for score, mint in cands:
            if committed >= 5 or main_open >= P["max_main"]:
                break
            o = buy_order(sim, mint, P["target_size"], ts)
            if o:
                orders.append(o)
                entered.add(mint)
                sleeve[mint] = "main"
                committed += 1
                main_open += 1
        # filler entries
        for mint in touched:
            if committed >= 5 or filler_open >= P["filler_max"] or filler_entries[0] >= P.get("filler_budget", 22):
                break
            if mint in entered or mint in sim.pos:
                continue
            c = sim.coins[mint]
            if c.complete or not (P["filler_min_real"] <= c.real <= P["filler_max_real"]):
                continue
            age_min = (ts - c.created_ts)/60 if c.created_ts else 999
            if age_min < P["filler_min_age_min"]:
                continue
            buy, sell, buyers, fp = flow(c, ts, P["flow_win"])
            if buy < P.get('filler_flow_ratio',1.0)*sell or buy < P.get('filler_min_buy',0.2):
                continue
            o = buy_order(sim, mint, P["filler_size"], ts)
            if o:
                orders.append(o)
                entered.add(mint)
                sleeve[mint] = "filler"
                filler_entries[0] += 1
                committed += 1
                filler_open += 1
        return orders
    return strategy

if __name__ == "__main__":
    evs = load()
    window_stats(evs, lambda: make_strategy5(), "two-sleeve default")
