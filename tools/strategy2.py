#!/usr/bin/env python3
"""Family 2: first-crossing / graduation-race entries with accumulation.

Buy when a coin's real reserve first crosses a threshold (proof of demand),
optionally keep adding 1%-of-real slices each batch up to a target size,
and exit on completion (harness), reserve collapse, trailing giveback,
take-profit, or time stop. Also a sniper mode: enter in the first minute.
"""
from sim import Sim, window_stats, FEE
from explore import load

DEFAULTS = dict(
    mode="cross",          # cross | snipe
    cross_real=15.0,       # enter when real first >= this
    max_entry_real=45.0,   # skip if it jumped past this in one trade
    max_age_min=60,
    min_age_min=0,
    target_size=0.25,      # SOL total per coin via repeated slices
    add_above_real=0.0,    # only add while real >= this (0 = always)
    tp=3.0,
    sl=-0.45,
    trail_arm=0.6,
    trail_give=0.4,
    time_stop_min=120,
    real_drop=0.45,        # exit if real < peak_real*(1-this)
    stall_min=0,           # exit if no new peak_real for this long (0=off)
    slippage=0.35,
    snipe_min_real=0.3,
    snipe_max_age_sec=90,
    snipe_min_buyers=2,
)

def make_strategy2(**over):
    P = {**DEFAULTS, **over}
    entered = set()
    pending = {}           # mint -> slot of last order sent
    peak_real_seen = {}
    peak_real_ts = {}

    def value(c, p):
        if not c.vt or not p["tokens"]:
            return 0.0
        return (c.vs - (c.vs*c.vt)/(c.vt + p["tokens"]))*(1-FEE)

    def strategy(sim, slot, ts, touched):
        orders = []
        for mint in touched:
            c = sim.coins[mint]
            if c.real > peak_real_seen.get(mint, 0):
                peak_real_seen[mint] = c.real
                peak_real_ts[mint] = ts
        # exits
        for mint, p in list(sim.pos.items()):
            c = sim.coins[mint]
            if slot - pending.get(mint, -999) < 6:
                continue
            val = value(c, p)
            ratio = val/p["cost"] if p["cost"] else 0
            p["peak_ratio"] = max(p["peak_ratio"], ratio)
            held_min = (ts - p["entry_ts"])/60
            reason = None
            if c.complete:
                reason = "complete"
            elif ratio >= 1 + P["tp"]:
                reason = "tp"
            elif ratio <= 1 + P["sl"]:
                reason = "sl"
            elif p["peak_ratio"] >= 1 + P["trail_arm"] and ratio <= p["peak_ratio"]*(1-P["trail_give"]):
                reason = "trail"
            elif peak_real_seen.get(mint, 0) > 0 and c.real < peak_real_seen[mint]*(1-P["real_drop"]):
                reason = "real_drop"
            elif held_min >= P["time_stop_min"]:
                reason = "time"
            elif P["stall_min"] and ts - peak_real_ts.get(mint, ts) > P["stall_min"]*60 and held_min > 5:
                reason = "stall"
            if reason:
                orders.append({"mint": mint, "side": "sell", "ts": ts})
                pending[mint] = slot
        # accumulation adds for held coins below target
        for mint, p in list(sim.pos.items()):
            c = sim.coins[mint]
            if c.complete or p["cost"] >= P["target_size"]:
                continue
            if slot - pending.get(mint, -999) < 3:
                continue
            if c.real < P["add_above_real"]:
                continue
            size = min(0.01*c.real, P["target_size"] - p["cost"])
            if size < 0.005:
                continue
            net = size/(1+FEE)
            expect = c.vt - (c.vs*c.vt)/(c.vs+net)
            orders.append({"mint": mint, "side": "buy", "sol": size, "ts": ts,
                           "ref_price": c.price, "min_tokens": expect*(1-P["slippage"])})
            pending[mint] = slot
            # sim replaces position on buy; merge cost/tokens there is not supported,
            # so accumulation is handled by sim patch below (see Sim.exec_order merge)
        # entries
        committed = len(sim.pos) + sum(1 for m, sl in pending.items()
                                        if slot-sl < 6 and m not in sim.pos and m in entered)
        if committed < 5:
            for mint in touched:
                if committed >= 5:
                    break
                if mint in entered or mint in sim.pos:
                    continue
                c = sim.coins[mint]
                if c.complete:
                    continue
                age_min = (ts - c.created_ts)/60 if c.created_ts else 999
                ok = False
                if P["mode"] == "cross":
                    ok = (P["cross_real"] <= c.real <= P["max_entry_real"]
                          and P["min_age_min"] <= age_min <= P["max_age_min"])
                else:  # snipe
                    buyers = len({u for (t, pr, r, b, s, u) in c.hist if b > 0})
                    ok = (c.real >= P["snipe_min_real"]
                          and age_min*60 <= P["snipe_max_age_sec"]
                          and buyers >= P["snipe_min_buyers"])
                if not ok:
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
    window_stats(evs, lambda: make_strategy2(), "cross15 default")
