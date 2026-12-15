#!/usr/bin/env python3
"""Parameterized strategy family for tuning; final params get baked into main.ts.

Idea: buy young coins only after real buy-flow has already lifted the curve
(flow breakout), size at the 1%-of-real-reserve cap (bounded), and leave
fast: take-profit, stop-loss, trailing giveback, flow reversal, time stop.
One entry per coin, ever (re-entering a pumped coin is how paper bots die).
"""
from sim import Sim, window_stats, FEE
from explore import load

DEFAULTS = dict(
    min_real=3.0,        # SOL of real reserve before we touch a coin
    max_real=60.0,       # above this the easy multiple is gone
    max_age_min=45,      # only young coins
    flow_win=120,        # seconds of flow history for the entry signal
    min_buy_flow=1.5,    # SOL bought inside flow_win
    flow_ratio=2.0,      # buy flow >= ratio * sell flow
    min_buyers=4,        # distinct buyers inside flow_win
    min_rise=0.15,       # price rise inside flow_win
    max_rise=1.20,       # do not chase a vertical candle
    size_cap=0.30,       # SOL per position (also capped at 1% of real)
    tp=0.60,             # take profit at +60% vs cost
    sl=-0.25,            # stop loss at -25%
    trail_arm=0.25,      # trailing stop arms after +25%
    trail_give=0.18,     # exit if value falls 18% from its peak
    time_stop_min=25,    # max hold
    reversal_ratio=2.5,  # sell flow >= ratio * buy flow (60s) -> exit
    min_hold_sec=20,     # ignore reversal exits this long after entry
    use_reversal=1,
    slippage=0.08,       # min-tokens guard vs decision price
)

def make_strategy(**over):
    P = {**DEFAULTS, **over}
    entered = set()
    pending_buy = {}    # mint -> slot sent (expires: fill/reject known within slots)
    pending_sell = {}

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
        return buy, sell, len(buyers), first_price

    def position_value(c, p):
        if not c.vt or not p["tokens"]:
            return 0.0
        gross = c.vs - (c.vs*c.vt)/(c.vt + p["tokens"])
        return gross*(1-FEE)

    def strategy(sim, slot, ts, touched):
        orders = []
        # exits first, for every held coin touched or not (time stop needs checks)
        for mint, p in list(sim.pos.items()):
            c = sim.coins[mint]
            if slot - pending_sell.get(mint, -999) < 10:
                continue
            val = position_value(c, p)
            ratio = val/p["cost"] if p["cost"] else 0
            p["peak_ratio"] = max(p["peak_ratio"], ratio)
            held = ts - p["entry_ts"]
            reason = None
            if c.complete:
                reason = "complete"
            elif ratio >= 1 + P["tp"]:
                reason = "tp"
            elif ratio <= 1 + P["sl"]:
                reason = "sl"
            elif p["peak_ratio"] >= 1 + P["trail_arm"] and ratio <= p["peak_ratio"]*(1-P["trail_give"]):
                reason = "trail"
            elif held >= P["time_stop_min"]*60:
                reason = "time"
            elif P["use_reversal"] and held >= P["min_hold_sec"] and mint in touched:
                b, s, _, _ = flow(c, ts, 60)
                if s >= P["reversal_ratio"]*max(b, 0.05) and s >= 0.5:
                    reason = "reversal"
            if reason:
                orders.append({"mint": mint, "side": "sell", "ts": ts})
                pending_sell[mint] = slot
        # entries
        live_pending = {m for m, sl in pending_buy.items() if slot-sl < 10 and m not in sim.pos}
        slots_free = 5 - len(sim.pos) - len(live_pending)
        if slots_free > 0:
            cands = []
            for mint in touched:
                if mint in entered or mint in sim.pos or mint in pending_buy:
                    continue
                c = sim.coins[mint]
                if c.complete or not (P["min_real"] <= c.real <= P["max_real"]):
                    continue
                age_min = (ts - c.created_ts)/60 if c.created_ts else 999
                if age_min > P["max_age_min"]:
                    continue
                buy, sell, buyers, fp = flow(c, ts, P["flow_win"])
                if buy < P["min_buy_flow"] or buy < P["flow_ratio"]*max(sell, 0.01):
                    continue
                if buyers < P["min_buyers"] or not fp:
                    continue
                rise = c.price/fp - 1
                if not (P["min_rise"] <= rise <= P["max_rise"]):
                    continue
                score = buy/(sell+0.1) * min(buy, 5)
                cands.append((score, mint))
            cands.sort(reverse=True)
            for score, mint in cands[:slots_free]:
                c = sim.coins[mint]
                size = min(0.01*c.real, P["size_cap"], sim.cash*0.5)
                if size < 0.01:
                    continue
                # slippage guard: accept at most 8% fewer tokens than decision price implies
                net = size/(1+FEE)
                expect = c.vt - (c.vs*c.vt)/(c.vs+net)
                orders.append({"mint": mint, "side": "buy", "sol": size, "ts": ts,
                               "ref_price": c.price, "min_tokens": expect*(1-P["slippage"])})
                entered.add(mint)
                pending_buy[mint] = slot
        return orders
    return strategy

if __name__ == "__main__":
    evs = load()
    window_stats(evs, lambda: make_strategy(), "defaults")
