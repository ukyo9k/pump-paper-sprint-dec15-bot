#!/usr/bin/env python3
"""Event study: at each trade, bucket by features; look at forward price
return (mid) over horizons. A tradeable edge must beat ~2.5% fees + impact.
Sampling: at most one observation per coin per 30s to limit overlap."""
import collections, statistics as st
from explore import load

HORIZONS = [60, 180, 600, 1800]

def main():
    evs = load()
    by = collections.defaultdict(list)
    created = {}
    for e in evs:
        if e["event"] == "CreateEvent":
            created[e["mint"]] = int(e["timestamp"])
        elif e["event"] == "TradeEvent":
            by[e["mint"]].append(e)
    obs = []   # (features dict, {horizon: fwd return or None})
    for mint, trades in by.items():
        rows = []
        for e in trades:
            vs, vt = int(e["virtual_sol_reserves"]), int(e["virtual_token_reserves"])
            rows.append((int(e["timestamp"]), vs/vt, int(e["real_sol_reserves"])/1e9,
                         int(e["sol_amount"])/1e9 if e["is_buy"] else 0.0,
                         0.0 if e["is_buy"] else int(e["sol_amount"])/1e9, e["user"]))
        peak = 0.0
        last_obs = -10**9
        j = {h: 0 for h in HORIZONS}
        for i, (ts, price, real, b, s, user) in enumerate(rows):
            peak = max(peak, price)
            if ts - last_obs < 30 or real < 0.5:
                continue
            # trailing windows via scan back (rows are short on median)
            def trail(win):
                buy = sell = 0.0; buyers = set(); fp = None; n = 0
                for (t2, p2, r2, b2, s2, u2) in reversed(rows[:i+1]):
                    if t2 < ts - win:
                        break
                    buy += b2; sell += s2; n += 1; fp = p2
                    if b2 > 0:
                        buyers.add(u2)
                return buy, sell, len(buyers), fp, n
            b60, s60, ub60, fp60, n60 = trail(60)
            b300, s300, ub300, fp300, n300 = trail(300)
            age = (ts - created.get(mint, ts))/60
            feat = dict(age=age, real=real, price=price,
                        rise60=(price/fp60-1 if fp60 else 0),
                        rise300=(price/fp300-1 if fp300 else 0),
                        flow60=b60-s60, ratio60=b60/max(s60, 0.01),
                        ub60=ub60, n60=n60, dd_peak=price/peak-1 if peak else 0,
                        buy60=b60, sell60=s60)
            fwd = {}
            for h in HORIZONS:
                while j[h] < len(rows) and rows[j[h]][0] <= ts + h:
                    j[h] += 1
                # price at last trade <= ts+h, only if a trade exists after ts
                k = j[h]-1
                fwd[h] = (rows[k][1]/price - 1) if k > i else None
            obs.append((feat, fwd))
            last_obs = ts
    print("observations", len(obs))

    def report(name, pred):
        sel = [(f, w) for f, w in obs if pred(f)]
        line = f"{name:52s} n={len(sel):6d}"
        for h in HORIZONS:
            rs = [w[h] for f, w in sel if w[h] is not None]
            if rs:
                line += " | %ds mean %+6.1f%% med %+6.1f%% hit>3%% %.2f" % (
                    h, 100*st.mean(rs), 100*st.median(rs),
                    sum(1 for r in rs if r > 0.03)/len(rs))
        print(line)

    report("ALL real>=0.5", lambda f: True)
    for lo, hi in [(0.5,2),(2,5),(5,10),(10,20),(20,40),(40,85)]:
        report(f"real {lo}-{hi}", lambda f, lo=lo, hi=hi: lo <= f["real"] < hi)
    for lo, hi in [(0,1),(1,3),(3,10),(10,30),(30,120),(120,9999)]:
        report(f"age {lo}-{hi}min real>=2", lambda f, lo=lo, hi=hi: lo <= f["age"] < hi and f["real"] >= 2)
    for lo, hi in [(-1,-0.3),(-0.3,-0.1),(-0.1,0),(0,0.1),(0.1,0.3),(0.3,1),(1,99)]:
        report(f"rise60 {lo}..{hi} real>=2", lambda f, lo=lo, hi=hi: lo <= f["rise60"] < hi and f["real"] >= 2)
    for lo, hi in [(-1,-0.5),(-0.5,-0.2),(-0.2,0),(0,0.5),(0.5,2),(2,99)]:
        report(f"rise300 {lo}..{hi} real>=2", lambda f, lo=lo, hi=hi: lo <= f["rise300"] < hi and f["real"] >= 2)
    for lo, hi in [(-1,-0.7),(-0.7,-0.4),(-0.4,-0.2),(-0.2,-0.05),(-0.05,0.01)]:
        report(f"dd_from_peak {lo}..{hi} real>=5", lambda f, lo=lo, hi=hi: lo <= f["dd_peak"] < hi and f["real"] >= 5)
    report("flow60 ratio>=3 buy>=1 real2-30 age<30",
           lambda f: f["ratio60"] >= 3 and f["buy60"] >= 1 and 2 <= f["real"] <= 30 and f["age"] < 30)
    report("flow60 ratio>=3 buy>=1 real2-30 age<30 rise60<0.1",
           lambda f: f["ratio60"] >= 3 and f["buy60"] >= 1 and 2 <= f["real"] <= 30 and f["age"] < 30 and f["rise60"] < 0.1)
    report("dip: dd -0.4..-0.2, ratio60>=2, real>=5",
           lambda f: -0.4 <= f["dd_peak"] < -0.2 and f["ratio60"] >= 2 and f["real"] >= 5)
    report("near graduation real 50-84", lambda f: 50 <= f["real"] < 84)
    report("near graduation real 30-50 rise300>0", lambda f: 30 <= f["real"] < 50 and f["rise300"] > 0)
    report("ub60>=8 real2-30 age<30", lambda f: f["ub60"] >= 8 and 2 <= f["real"] <= 30 and f["age"] < 30)
    report("ub60>=8 rise60 0..0.2 real2-30", lambda f: f["ub60"] >= 8 and 0 <= f["rise60"] < 0.2 and 2 <= f["real"] <= 30)
    report("selloff bounce: rise60<-0.2 real>=5 ratio60>=1",
           lambda f: f["rise60"] < -0.2 and f["real"] >= 5 and f["ratio60"] >= 1)

if __name__ == "__main__":
    main()
