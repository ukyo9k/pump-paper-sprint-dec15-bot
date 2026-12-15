#!/usr/bin/env python3
"""My own approximate replay simulator for tuning (not the grader).

Model, from kit manifest/yaml: capital 10 SOL, max 5 open positions,
buy cap 1% of real SOL reserve at decision, latency 2 slots, curve fee
125 bps each side (95 protocol + 30 creator), tx fee 0.000105 SOL/order,
2% failed tx (seeded RNG). Orders decided on slot s fill against reserves
as of the end of slot s+2. End: flatten at last reserves minus fees.
"""
import collections, random
from explore import load

FEE = 0.0125
TX = 0.000105
CAPITAL = 10.0

class Coin:
    __slots__ = ("mint","created_slot","created_ts","vs","vt","real","complete",
                 "trades","hist","peak_price","peak_real","buyers")
    def __init__(self, mint, slot, ts):
        self.mint, self.created_slot, self.created_ts = mint, slot, ts
        self.vs = self.vt = self.real = 0.0
        self.complete = False
        self.trades = 0
        self.hist = []          # (ts, price, real, buy_sol, sell_sol, user)
        self.peak_price = 0.0
        self.peak_real = 0.0
        self.buyers = set()
    @property
    def price(self):
        return self.vs / self.vt if self.vt else 0.0

class Sim:
    def __init__(self, events, strategy, seed=7, t0=None, t1=None):
        self.events = [e for e in events
                       if (t0 is None or e["slot"] >= t0) and (t1 is None or e["slot"] < t1)]
        self.strategy = strategy
        self.rng = random.Random(seed)
        self.coins = {}
        self.cash = CAPITAL
        self.pos = {}           # mint -> dict(tokens, cost, entry_slot, entry_ts, peak_ratio)
        self.pending = []       # (exec_slot, order)
        self.trades_log = []
        self.equity_peak = CAPITAL
        self.max_dd = 0.0
        self.round_trips = collections.Counter()   # mint -> max buy size completed
        self.open_buy_size = {}

    def apply_event(self, e):
        mint = e["mint"]
        c = self.coins.get(mint)
        if c is None:
            c = self.coins[mint] = Coin(mint, e["slot"], int(e.get("timestamp", 0)))
        if e["event"] == "CreateEvent":
            c.vs = int(e["virtual_sol_reserves"])/1e9
            c.vt = int(e["virtual_token_reserves"])/1e6
            c.real = 0.0
            c.created_slot, c.created_ts = e["slot"], int(e["timestamp"])
        elif e["event"] == "TradeEvent":
            c.vs = int(e["virtual_sol_reserves"])/1e9
            c.vt = int(e["virtual_token_reserves"])/1e6
            c.real = int(e["real_sol_reserves"])/1e9
            c.trades += 1
            sol = int(e["sol_amount"])/1e9
            ts = int(e["timestamp"])
            c.hist.append((ts, c.price, c.real,
                           sol if e["is_buy"] else 0.0,
                           0.0 if e["is_buy"] else sol, e["user"]))
            if e["is_buy"]:
                c.buyers.add(e["user"])
            # keep ~20 min of history
            while c.hist and c.hist[0][0] < ts - 1800:
                c.hist.pop(0)
        else:
            c.complete = True
        c.peak_price = max(c.peak_price, c.price)
        c.peak_real = max(c.peak_real, c.real)

    def equity(self):
        eq = self.cash
        for mint, p in self.pos.items():
            c = self.coins[mint]
            if c.vt and p["tokens"]:
                gross = c.vs - (c.vs*c.vt)/(c.vt + p["tokens"])
                eq += gross*(1-FEE)
        return eq

    def exec_order(self, order, slot):
        mint, side = order["mint"], order["side"]
        c = self.coins.get(mint)
        self.cash -= TX
        if c is None or c.complete or not c.vt:
            return
        if self.rng.random() < 0.02:      # failed tx: fee paid, nothing traded
            return
        if side == "buy":
            q = order["sol"]
            if q > self.cash or (mint not in self.pos and len(self.pos) >= 5):
                return
            net = q/(1+FEE)
            tokens = c.vt - (c.vs*c.vt)/(c.vs+net)
            # slippage guard vs decision price
            if order.get("ref_price") and tokens < order["min_tokens"]:
                return
            self.cash -= q
            if mint in self.pos:
                self.pos[mint]["tokens"] += tokens
                self.pos[mint]["cost"] += q
            else:
                self.pos[mint] = dict(tokens=tokens, cost=q, entry_slot=slot,
                                      entry_ts=order["ts"], peak_ratio=1.0)
            self.open_buy_size[mint] = self.open_buy_size.get(mint, 0.0) + q
            self.trades_log.append((slot, "buy", mint, q))
        else:
            p = self.pos.get(mint)
            if not p:
                return
            gross = c.vs - (c.vs*c.vt)/(c.vt + p["tokens"])
            got = gross*(1-FEE)
            self.cash += got
            self.round_trips[mint] = max(self.round_trips[mint],
                                         self.open_buy_size.get(mint, 0.0))
            self.trades_log.append((slot, "sell", mint, got, got-p["cost"]))
            del self.pos[mint]

    def run(self):
        by_slot = collections.defaultdict(list)
        for e in self.events:
            by_slot[e["slot"]].append(e)
        slots = sorted(by_slot)
        if not slots:
            return self.report()
        last = slots[-1]
        for slot in slots:
            for e in by_slot[slot]:
                self.apply_event(e)
            due = [p for p in self.pending if p[0] <= slot]
            self.pending = [p for p in self.pending if p[0] > slot]
            for _, order in due:
                self.exec_order(order, slot)
            ts = int(by_slot[slot][-1].get("timestamp", 0))
            touched = {e["mint"] for e in by_slot[slot]}
            self.last_events = by_slot[slot]
            orders = self.strategy(self, slot, ts, touched)
            for o in orders[:16]:
                self.pending.append((slot+2, o))
            eq = self.equity()
            self.equity_peak = max(self.equity_peak, eq)
            if self.equity_peak > 0:
                self.max_dd = max(self.max_dd, 1-eq/self.equity_peak)
        # flatten
        for mint in list(self.pos):
            self.exec_order({"mint": mint, "side": "sell", "ts": 0}, last)
            # exec_order may skip on failed-tx roll; force-close remaining at mark
            if mint in self.pos:
                c, p = self.coins[mint], self.pos[mint]
                gross = c.vs - (c.vs*c.vt)/(c.vt+p["tokens"]) if c.vt else 0.0
                self.cash += gross*(1-FEE)
                self.round_trips[mint] = max(self.round_trips[mint],
                                             self.open_buy_size.get(mint, 0.0))
                del self.pos[mint]
        return self.report()

    def report(self):
        sells = [t for t in self.trades_log if t[1] == "sell"]
        wins = sum(1 for t in sells if t[4] > 0)
        return dict(pnl=self.cash-CAPITAL, cash=self.cash,
                    buys=sum(1 for t in self.trades_log if t[1] == "buy"),
                    sells=len(sells), win_rate=(wins/len(sells) if sells else 0),
                    coins_001=sum(1 for v in self.round_trips.values() if v >= 0.01),
                    max_dd=self.max_dd,
                    per_coin=collections.Counter())

def window_stats(events, strategy_factory, label=""):
    """Run on full dev window and on each 6h quarter (by slot quarters)."""
    slots = [e["slot"] for e in events]
    lo, hi = min(slots), max(slots)
    span = hi-lo
    out = []
    full = Sim(events, strategy_factory()).run()
    out.append(("full24h", full))
    for i in range(4):
        t0, t1 = lo+span*i//4, lo+span*(i+1)//4
        # warm coins created before window are unknown to a fresh bot: same as final
        out.append((f"q{i+1}", Sim(events, strategy_factory(), t0=t0, t1=t1).run()))
    print(label)
    for name, r in out:
        print("  %-8s pnl %+8.3f SOL  buys %3d sells %3d win %.2f coins>=0.01 %3d maxDD %.1f%%"
              % (name, r["pnl"], r["buys"], r["sells"], r["win_rate"],
                 r["coins_001"], 100*r["max_dd"]))
    return out

if __name__ == "__main__":
    evs = load()
    print("hold cash:", Sim(evs, lambda s, slot, ts, touched: []).run())
