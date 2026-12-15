#!/usr/bin/env python3
"""Exploratory stats on the kit dev dataset (24h, 1/16 mint sample)."""
import gzip, json, glob, collections, statistics as st

KIT = "/home/hatch/workspace/makefun/entries-2026-12-15/kit-pumpdec15/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815-kit"

def load():
    evs = []
    for f in sorted(glob.glob(KIT + "/dataset/events/*.ndjson.gz")):
        with gzip.open(f, "rt") as fh:
            for line in fh:
                evs.append(json.loads(line))
    evs.sort(key=lambda e: (e["slot"], e.get("chain_seq", 0)))
    return evs

if __name__ == "__main__":
    evs = load()
    print("events", len(evs), collections.Counter(e["event"] for e in evs))
    print("slot span", evs[0]["slot"], evs[-1]["slot"], "hours~", (evs[-1]["slot"]-evs[0]["slot"])*0.4/3600)
    by = collections.defaultdict(list)
    for e in evs:
        by[e["mint"]].append(e)
    print("mints", len(by))
    maxreal, ntrades, life_min, completes = [], [], [], 0
    for mint, es in by.items():
        trades = [e for e in es if e["event"] == "TradeEvent"]
        ntrades.append(len(trades))
        if trades:
            maxreal.append(max(int(t["real_sol_reserves"]) for t in trades)/1e9)
            life_min.append((trades[-1]["slot"]-es[0]["slot"])*0.4/60)
        if any(e["event"] == "CompleteEvent" for e in es):
            completes += 1
    for name, xs in [("max real SOL", maxreal), ("trades/mint", ntrades), ("life min", life_min)]:
        xs = sorted(xs)
        q = lambda p: xs[min(len(xs)-1, int(p*len(xs)))]
        print(name, "p10 %.3g p25 %.3g med %.3g p75 %.3g p90 %.3g p99 %.3g max %.3g" %
              (q(.1), q(.25), q(.5), q(.75), q(.9), q(.99), xs[-1]))
    print("completes", completes)
    print("mints maxreal>=5 SOL:", sum(1 for x in maxreal if x >= 5),
          ">=20:", sum(1 for x in maxreal if x >= 20),
          ">=50:", sum(1 for x in maxreal if x >= 50),
          ">=85:", sum(1 for x in maxreal if x >= 85))
    # trade sizes
    buys = [int(e["sol_amount"])/1e9 for e in evs if e["event"] == "TradeEvent" and e["is_buy"]]
    sells = [int(e["sol_amount"])/1e9 for e in evs if e["event"] == "TradeEvent" and not e["is_buy"]]
    for name, xs in [("buy SOL", buys), ("sell SOL", sells)]:
        xs = sorted(xs); q = lambda p: xs[min(len(xs)-1, int(p*len(xs)))]
        print(name, len(xs), "med %.3g p90 %.3g p99 %.3g" % (q(.5), q(.9), q(.99)))
